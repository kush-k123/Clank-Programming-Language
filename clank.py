import re
import sys
from pathlib import Path
from lark import Lark, UnexpectedInput
from lark.indenter import Indenter, DedentError

grammar = r"""
start: _NL? "subsystem" NAME ":" _NL _INDENT item+ _DEDENT
?item: const | motor | servo | crservo | on_init | func | track | limit
limit: "limit" "power" "together" _NL
track: "track" "maxVelocity" "of" "all" "motors" _NL

const: "const" NAME ":" expr _NL
servo: "servo" NAME ":" STRING _NL
crservo: "crservo" NAME ":" STRING _NL
motor: "motor" NAME ":" STRING [OPTION ("," OPTION)*] _NL
on_init: "on" "init" ":" block
func: "func" NAME "(" [param ("," param)*] ")" ":" block
param: NAME ["->" NAME]

block: _NL _INDENT statement+ _DEDENT
?statement: declare | assign | call | if_stmt
if_stmt: "if" condition ":" block ["else" ":" block]
?condition: and_test | condition "or" and_test -> either
?and_test: not_test | and_test "and" not_test -> both
?not_test: comparison | "not" not_test -> opposite
?comparison: expr | expr COMPARE expr -> math
declare: NAME ":" expr _NL
assign: NAME "=" expr _NL
call: NAME "(" [expr ("," expr)*] ")" _NL

?expr: term | expr PLUS_MINUS term -> math
?term: value | term TIMES_DIVIDE value -> math
?value: NUMBER | NAME
      | "-" value -> negative
      | "(" condition ")" -> group

COMPARE: "<=" | ">=" | "==" | "!=" | "<" | ">"
OPTION: "brake" | "reversed" | "forward"
PLUS_MINUS: "+" | "-"
TIMES_DIVIDE: "*" | "/"
_NL: /(\r?\n[\t ]*)+/
%import common.CNAME -> NAME
%import common.ESCAPED_STRING -> STRING
%import common.NUMBER
%ignore /[\t ]+/
%declare _INDENT _DEDENT
"""

class ClankIndenter(Indenter):
    NL_type = "_NL"
    OPEN_PAREN_types = []
    CLOSE_PAREN_types = []
    INDENT_type = "_INDENT"
    DEDENT_type = "_DEDENT"
    tab_len = 4

kinds = {}   # what each name in the subsystem is

def error(token, message):
    raise SystemExit(f"Line {token.line}: {message}")

def expr(node, local):
    if isinstance(node, str):   # a single number or name
        if node.type == "NAME" and node not in local and node not in kinds:
            error(node, f'"{node}" doesn\'t exist')
        return str(node)
    if node.data == "negative":
        return f"-{expr(node.children[0], local)}"
    if node.data == "group":
        return f"({expr(node.children[0], local)})"
    if node.data == "opposite":
        return f"!({expr(node.children[0], local)})"
    if node.data in ("either", "both"):
        left, right = node.children
        symbol = "||" if node.data == "either" else "&&"
        return f"{expr(left, local)} {symbol} {expr(right, local)}"
    left, operator, right = node.children
    return f"{expr(left, local)} {operator} {expr(right, local)}"

def block(node, local):
    lines = ""
    for line in node.children:
        if line.data == "if_stmt":
            condition, body, otherwise = line.children
            lines += f"        if ({expr(condition, local)}) {{\n"
            lines += block(body, set(local)) + "        }\n"
            if otherwise:
                lines += "        else {\n" + block(otherwise, set(local)) + "        }\n"
            continue

        if line.data == "call":
            name, *args = line.children
            values = ", ".join(expr(a, local) for a in args if a is not None)
            lines += f"        {name}({values});\n"
            continue

        name, value = line.children
        java_value = expr(value, local)
        if line.data == "declare":
            local.add(name)
            lines += f"        double {name} = {java_value};\n"
        elif kinds.get(name) == "motor" and "limit" in kinds.values():
            lines += f"        {name}Target = {java_value};\n"
        elif kinds.get(name) in ("motor", "crservo"):
            lines += f"        {name}.setPower({java_value});\n"
        elif kinds.get(name) == "servo":
            lines += f"        {name}.setPosition({java_value});\n"
        elif name in local:
            lines += f"        {name} = {java_value};\n"
        else:
            error(name, f'"{name}" doesn\'t exist. Use : to create it')
    return lines

def apply_limit(lines):
    # after new targets are set, send the scaled powers to the motors once
    if "limit" in kinds.values() and "Target = " in lines:
        lines += "        applyPowers();\n"
    return lines

def explain(problem, source):
    lines = source.rstrip().split("\n")
    number = problem.line if 0 < problem.line <= len(lines) else len(lines)
    line = lines[number - 1]
    words = line.split()
    hint = "Check the spelling and punctuation on this line."
    if words and words[0] in ("func", "if", "else:", "on", "subsystem") and not line.rstrip().endswith(":"):
        hint = "This line needs a : at the end."
    elif line.count("(") != line.count(")"):
        hint = "A parenthesis is missing."
    elif line.count('"') % 2:
        hint = "A quotation mark is missing."
    elif "button " in line or "Button " in line:
        hint = "Write button inputs as name -> Button."
    return f"Syntax error on line {number}:\n    {line.strip()}\n{hint}"

def translate(source):
    source = re.sub(r"#[^\n]*", "", source) + "\n"   # remove comments
    parser = Lark(grammar, parser="lalr", postlex=ClankIndenter())
    try:
        class_name, *items = parser.parse(source).children
    except UnexpectedInput as problem:
        raise SystemExit(explain(problem, source))
    except DedentError:
        raise SystemExit("Indentation error: check that each line starts with 0, 4 or 8 spaces")

    kinds.clear()
    for item in items:
        if item.data in ("const", "motor", "servo", "crservo"):
            kinds[item.children[0]] = item.data
        elif item.data == "limit":
            kinds["limit power"] = "limit"   # has a space, so it can't clash with a real name

    fields = setup = methods = ""
    for item in items:
        if item.data == "const":
            name, value = item.children
            fields += f"    private static final double {name} = {expr(value, set())};\n"
        elif item.data == "servo":
            name, config = item.children
            fields += f"    private Servo {name};\n"
            setup += f"        {name} = hardwareMap.get(Servo.class, {config});\n"
        elif item.data == "crservo":
            name, config = item.children
            fields += f"    private CRServo {name};\n"
            setup += f"        {name} = hardwareMap.get(CRServo.class, {config});\n"
        elif item.data == "motor":
            name, config, *options = item.children
            fields += f"    private DcMotorEx {name};\n"
            setup += f"        {name} = hardwareMap.get(DcMotorEx.class, {config});\n"
            if "reversed" in options:
                setup += f"        {name}.setDirection(DcMotorEx.Direction.REVERSE);\n"
            if "brake" in options:
                setup += f"        {name}.setZeroPowerBehavior(DcMotorEx.ZeroPowerBehavior.BRAKE);\n"
        elif item.data == "track":
            motors = [n for n, kind in kinds.items() if kind == "motor"]
            if not motors:
                raise SystemExit("track needs at least one motor")
            fields += "    private double maxVelocity = 0;\n"
            methods += "\n    public double getCurrentVelocity() {\n"
            methods += "        double fastest = 0;\n"
            for motor in motors:
                methods += f"        fastest = Math.max(fastest, Math.abs({motor}.getVelocity()));\n"
            methods += "        return fastest;\n    }\n"
            methods += """
    public void updateMaxVelocity() {
        maxVelocity = Math.max(maxVelocity, getCurrentVelocity());
    }

    public double getMaxVelocity() {
        return maxVelocity;
    }
"""
        elif item.data == "limit":
            motors = [n for n, kind in kinds.items() if kind == "motor"]
            if not motors:
                raise SystemExit("limit power together needs at least one motor")
            methods += "\n    private void applyPowers() {\n        double largest = 1.0;\n"
            for motor in motors:
                fields += f"    private double {motor}Target = 0;\n"
                methods += f"        largest = Math.max(largest, Math.abs({motor}Target));\n"
            for motor in motors:
                methods += f"        {motor}.setPower({motor}Target / largest);\n"
            methods += "    }\n"
        elif item.data == "on_init":
            setup += apply_limit(block(item.children[0], set()))
        else:
            name, *params, body = item.children
            local = set()
            inputs = []
            for param in params:
                if param is None:
                    continue
                param_name, kind = param.children
                if kind not in (None, "Button", "Number"):
                    error(kind, f'Unknown type "{kind}". Use Button or Number')
                java_type = "boolean" if kind == "Button" else "double"
                local.add(param_name)
                inputs.append(f"{java_type} {param_name}")
            methods += f"\n    public void {name}({', '.join(inputs)}) {{\n"
            methods += apply_limit(block(body, local)) + "    }\n"

    java = f"""package org.firstinspires.ftc.teamcode.subsystems;

import com.qualcomm.robotcore.hardware.HardwareMap;
import com.qualcomm.robotcore.hardware.DcMotorEx;
import com.qualcomm.robotcore.hardware.Servo;
import com.qualcomm.robotcore.hardware.CRServo;

public class {class_name} {{
{fields}
    public {class_name}(HardwareMap hardwareMap) {{
{setup}    }}
{methods}}}
"""
    return class_name, java

def main():
    if len(sys.argv) != 3 or sys.argv[1] != "run":
        raise SystemExit("Usage: clank run File.clank")
    filename = sys.argv[2]
    try:
        with open(filename) as file:
            class_name, java = translate(file.read())
    except FileNotFoundError:
        raise SystemExit(f"File not found: {filename}")
    output = Path(filename).with_name(f"{class_name}.java")
    with open(output, "w") as f:
        f.write(java)
    print(f"Made {output}")

if __name__ == "__main__":
    main()
