import argparse
import re
import sys
import textwrap
from pathlib import Path
from lark import Lark, Tree, UnexpectedInput
from lark.indenter import Indenter, DedentError
import javalang
from remake import remake

grammar = r"""
start: _NL? "subsystem" NAME ":" _NL _INDENT item+ _DEDENT
?item: const | motor | servo | crservo | on_init | func | track | limit | raw | variable
variable: NAME ":" expr _NL
raw: RAW _NL
RAW.2: /__java[0-9]+/
limit: "limit" "power" "together" _NL
track: "track" "maxVelocity" "of" "all" "motors" _NL

const: "const" NAME ":" expr _NL
servo: "servo" NAME ":" STRING _NL
crservo: "crservo" NAME ":" STRING _NL
motor: "motor" NAME ":" STRING [OPTION ("," OPTION)*] _NL
on_init: "on" "init" ":" block
func: "func" NAME "(" [param ("," param)*] ")" ["->" NAME] ":" block
param: NAME ["->" NAME]

block: _NL _INDENT statement+ _DEDENT
?statement: declare | assign | call | if_stmt | set_field | give_back | inline_java | change
change: NAME CHANGE expr _NL
CHANGE: "+=" | "-=" | "*=" | "/="
inline_java: RAW _NL -> raw
set_field: NAME "." NAME "=" expr _NL
give_back: "return" condition _NL
if_stmt: "if" condition ":" block ["else" otherwise]
?otherwise: ":" block | if_stmt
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
      | NAME "." NAME -> field
      | NAME "(" [expr ("," expr)*] ")" -> result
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
gamepads = set()   # Gamepad inputs of the function being translated

GAMEPAD_FIELDS = """a b x y dpad_up dpad_down dpad_left dpad_right
left_bumper right_bumper left_trigger right_trigger left_stick_x left_stick_y
right_stick_x right_stick_y left_stick_button right_stick_button
start back guide""".split()

functions = {}   # function name -> what it returns (None if nothing)

MODES = {"using_encoder": "RUN_USING_ENCODER", "without_encoder": "RUN_WITHOUT_ENCODER",
         "to_position": "RUN_TO_POSITION", "reset_encoder": "STOP_AND_RESET_ENCODER"}

def error(token, message):
    raise SystemExit(f"Line {token.line}: {message}")

def expr(node, local):
    if isinstance(node, str):   # a single number or name
        if node.type == "NAME" and node not in local and node not in kinds:
            error(node, f'"{node}" doesn\'t exist')
        return str(node)
    if node.data == "field":
        pad, button = node.children
        if kinds.get(pad) == "motor" and button == "position":
            return f"{pad}.getCurrentPosition()"
        if kinds.get(pad) in ("motor", "crservo") and button == "power":
            return f"{pad}.getPower()"
        if pad not in gamepads:
            error(pad, f'"{pad}" is not a Gamepad input')
        if button not in GAMEPAD_FIELDS:
            error(button, f'A gamepad has no "{button}"')
        return f"{pad}.{button}"
    if node.data == "result":
        name, *args = node.children
        if name not in functions:
            error(name, f'There is no function called "{name}"')
        if functions[name] is None:
            error(name, f'"{name}" doesn\'t return anything')
        values = ", ".join(expr(a, local) for a in args if a is not None)
        return f"{name}({values})"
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

java_blocks = []   # raw Java from each java: block
java_imports = []

def take_java(source):
    """Swap every java: block for a placeholder, so Clank never reads the Java."""
    java_blocks.clear()
    java_imports.clear()
    lines, result, i = source.split("\n"), [], 0
    while i < len(lines):
        start = re.match(r"^([ \t]*)java:[ \t]*(#.*)?$", lines[i])
        if not start:
            result.append(lines[i])
            i += 1
            continue
        indent, end = start.group(1), i + 1
        while end < len(lines) and (not lines[end].strip() or
                len(lines[end]) - len(lines[end].lstrip()) > len(indent)):
            end += 1
        code = []
        for line in textwrap.dedent("\n".join(lines[i + 1:end])).strip("\n").split("\n"):
            if line.startswith("import "):
                java_imports.append(line.strip())
            else:
                code.append(line)
        if end == i + 1 or not "".join(lines[i + 1:end]).strip():
            raise SystemExit(f"Line {i + 1}: the java: block is empty")
        result.append(f"{indent}__java{len(java_blocks)}")
        result += [""] * (end - i - 1)   # keep line numbers the same
        java_blocks.append("\n".join(code).strip("\n"))
        i = end
    return "\n".join(result)

def java_code(node):
    return java_blocks[int(node.children[0][len("__java"):])]

def put_java_back(java):
    def replace(match):
        code = java_blocks[int(match.group(2))]
        return textwrap.indent(code, match.group(1))
    return re.sub(r"(?m)^([ \t]*)__java([0-9]+)$", replace, java)

def always_returns(node):
    last = node.children[-1]
    if last.data == "raw":
        code = java_code(last).strip().split("\n")
        return bool(code) and code[-1].startswith("return ")
    if last.data == "give_back":
        return True
    if last.data == "if_stmt":
        _, body, otherwise = last.children
        if not otherwise:
            return False
        if otherwise.data == "if_stmt":   # else if
            otherwise = Tree("block", [otherwise])
        return always_returns(body) and always_returns(otherwise)
    return False

def block(node, local, returns=None):
    lines = ""
    for index, line in enumerate(node.children):
        if line.data == "give_back":
            if returns is None:
                raise SystemExit("return only works in a function with -> Number or -> Button")
            if index != len(node.children) - 1:
                raise SystemExit("Nothing can come after return in the same block")
            lines += f"        return {expr(line.children[0], local)};\n"
            continue

        if line.data == "change":
            name, operator, value = line.children
            if name not in local and kinds.get(name) != "variable":
                error(name, f'{operator} only works on a variable, and "{name}" isn\'t one')
            lines += f"        {name} {operator} {expr(value, local)};\n"
            continue

        if line.data == "raw":
            lines += f"        {line.children[0]}\n"
            continue

        if line.data == "set_field":
            motor, setting, value = line.children
            if kinds.get(motor) != "motor":
                error(motor, f'"{motor}" is not a motor')
            if setting == "target":
                lines += f"        {motor}.setTargetPosition((int) ({expr(value, local)}));\n"
            elif setting == "mode":
                if not isinstance(value, str) or value not in MODES:
                    error(motor, f'The mode must be one of: {", ".join(MODES)}')
                lines += f"        {motor}.setMode(DcMotor.RunMode.{MODES[value]});\n"
            else:
                error(setting, f'You can set mode or target, not "{setting}"')
            continue

        if line.data == "if_stmt":
            condition, body, otherwise = line.children
            lines += f"        if ({expr(condition, local)}) {{\n"
            lines += block(body, set(local), returns) + "        }\n"
            if otherwise and otherwise.data == "if_stmt":   # else if
                chain = block(Tree("block", [otherwise]), set(local), returns)
                lines += "        else " + chain.lstrip()
            elif otherwise:
                lines += "        else {\n" + block(otherwise, set(local), returns) + "        }\n"
            continue

        if line.data == "call":
            name, *args = line.children
            if name not in functions:
                error(name, f'There is no function called "{name}"')
            values = ", ".join(expr(a, local) for a in args if a is not None)
            lines += f"        {name}({values});\n"
            continue

        name, value = line.children
        java_value = expr(value, local)
        if line.data == "declare":
            local.add(name)
            is_button = getattr(value, "data", None) == "result" and functions[value.children[0]] == "Button"
            lines += f"        {'boolean' if is_button else 'double'} {name} = {java_value};\n"
        elif kinds.get(name) == "motor" and "limit" in kinds.values():
            lines += f"        {name}Target = {java_value};\n"
        elif kinds.get(name) in ("motor", "crservo"):
            lines += f"        {name}.setPower({java_value});\n"
        elif kinds.get(name) == "servo":
            lines += f"        {name}.setPosition({java_value});\n"
        elif name in local or kinds.get(name) == "variable":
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
    source = take_java(source)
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
        if item.data in ("const", "motor", "servo", "crservo", "variable"):
            kinds[item.children[0]] = item.data
        elif item.data == "limit":
            kinds["limit power"] = "limit"   # has a space, so it can't clash with a real name

    gamepads.clear()
    functions.clear()
    for item in items:
        if item.data == "func":
            name, returns = item.children[0], item.children[-2]
            if returns not in (None, "Number", "Button"):
                error(returns, f'Unknown return type "{returns}". Use Number or Button')
            functions[name] = returns
        elif item.data == "track":
            functions.update(getCurrentVelocity="Number", updateMaxVelocity=None, getMaxVelocity="Number")
    fields = setup = methods = ""
    for item in items:
        if item.data == "const":
            name, value = item.children
            fields += f"    private static final double {name} = {expr(value, set())};\n"
        elif item.data == "variable":   # remembered between calls
            name, value = item.children
            fields += f"    private double {name} = {expr(value, set())};\n"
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
        elif item.data == "raw":
            methods += f"\n    {item.children[0]}\n"
        elif item.data == "on_init":
            setup += apply_limit(block(item.children[0], set()))
        else:
            name, *params, returns, body = item.children
            local = set()
            inputs = []
            gamepads.clear()
            for param in params:
                if param is None:
                    continue
                param_name, kind = param.children
                if kind not in (None, "Button", "Number", "Gamepad"):
                    error(kind, f'Unknown type "{kind}". Use Button, Number or Gamepad')
                java_type = {"Button": "boolean", "Gamepad": "Gamepad"}.get(kind, "double")
                if kind == "Gamepad":
                    gamepads.add(param_name)
                local.add(param_name)
                inputs.append(f"{java_type} {param_name}")
            return_type = {"Button": "boolean", "Number": "double", None: "void"}[returns]
            done = always_returns(body)
            if returns and not done:
                error(name, f'"{name}" must end with a return on every path')
            lines = block(body, local, returns)
            if "limit" in kinds.values() and "Target = " in lines:
                # send the motor powers before every way out of the function
                lines = re.sub(r"(?m)^        return ", "        applyPowers();\n        return ", lines)
                if not done:
                    lines += "        applyPowers();\n"
            methods += f"\n    public {return_type} {name}({', '.join(inputs)}) {{\n"
            methods += lines + "    }\n"

    java = f"""package org.firstinspires.ftc.teamcode.subsystems;

import com.qualcomm.robotcore.hardware.HardwareMap;
import com.qualcomm.robotcore.hardware.DcMotor;
import com.qualcomm.robotcore.hardware.DcMotorEx;
import com.qualcomm.robotcore.hardware.Servo;
import com.qualcomm.robotcore.hardware.CRServo;
import com.qualcomm.robotcore.hardware.Gamepad;
{"".join(line + chr(10) for line in java_imports)}
public class {class_name} {{
{fields}
    public {class_name}(HardwareMap hardwareMap) {{
{setup}    }}
{methods}}}
"""
    return class_name, put_java_back(java)

def main():
    parser = argparse.ArgumentParser(prog="clank")
    parser.add_argument("command", choices=["run", "remake"])
    parser.add_argument("file")
    parser.add_argument("--out", help="folder to write the new file in")
    args = parser.parse_args()

    source_path = Path(args.file)
    if not source_path.is_file():
        raise SystemExit(f"File not found: {args.file}")
    source = source_path.read_text()
    folder = Path(args.out) if args.out else source_path.parent

    if args.command == "run":
        class_name, result = translate(source)
        output = folder / f"{class_name}.java"
    else:
        try:
            class_name, result, warnings = remake(source)
        except (javalang.parser.JavaSyntaxError, javalang.tokenizer.LexerError):
            raise SystemExit("That Java file has a syntax error, or uses Java too new to read")
        output = folder / f"{class_name}.clank"
        if output.exists():
            raise SystemExit(f"{output} already exists. Use --out to pick another folder")

    folder.mkdir(parents=True, exist_ok=True)
    output.write_text(result)
    print(f"Made {output}")

    if args.command == "remake":
        for warning in warnings:
            print(f"Warning: {warning}")
        try:
            translate(result)   # make sure Clank can read what we wrote
        except SystemExit as problem:
            print(f"This file needs fixing before you run it:\n{problem}")

if __name__ == "__main__":
    main()
