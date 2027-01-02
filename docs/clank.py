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
?item: const | motor | servo | crservo | on_init | func | track | limit | raw | variable | timer
variable: NAME ["->" NAME] ":" choice _NL
timer: _TIMER NAME _NL
raw: MEMBERS _NL
MEMBERS.2: /__members[0-9]+/
RAW.2: /__java[0-9]+/
limit: _LIMIT "power" "together" _NL
track: _TRACK "maxVelocity" "of" "all" "motors" _NL

const: _CONST NAME ["->" NAME] ":" choice _NL
servo: _SERVO NAME ":" STRING [OPTION] _NL
crservo: _CRSERVO NAME ":" STRING [OPTION] _NL
motor: _MOTOR NAME ":" STRING [OPTION ("," OPTION)*] _NL
on_init: _ON "init" ":" block
func: _FUNC NAME "(" [param ("," param)*] ")" ["->" NAME] ":" block
param: NAME ["->" NAME]

block: _NL _INDENT statement+ _DEDENT
?statement: declare | assign | call | if_stmt | set_field | give_back | inline_java | change | action
action: NAME "." NAME "(" ")" _NL
change: NAME CHANGE expr _NL
CHANGE: "+=" | "-=" | "*=" | "/="
inline_java: RAW _NL -> raw
set_field: NAME "." NAME "=" choice _NL
give_back: "return" choice _NL
if_stmt: "if" condition ":" block ["else" otherwise]
?otherwise: ":" block | if_stmt
?condition: and_test | condition "or" and_test -> either
?and_test: not_test | and_test "and" not_test -> both
?not_test: comparison | "not" not_test -> opposite
?comparison: expr | expr COMPARE expr -> math
declare: NAME ["->" NAME] ":" choice _NL
assign: NAME "=" choice _NL
call: NAME "(" [choice ("," choice)*] ")" _NL
?choice: condition | condition "if" condition "else" choice -> pick

?expr: term | expr PLUS_MINUS term -> math
?term: value | term TIMES_DIVIDE value -> math
?value: NUMBER | NAME
      | NAME "." NAME -> field
      | NAME "(" [choice ("," choice)*] ")" -> result
      | "-" value -> negative
      | "(" choice ")" -> group

COMPARE: "<=" | ">=" | "==" | "!=" | "<" | ">"
OPTION: "brake" | "reversed" | "forward" | "float"
PLUS_MINUS: "+" | "-"
TIMES_DIVIDE: "*" | "/"
_NL: /(\r?\n[\t ]*)+/
%import common.CNAME -> NAME
%import common.ESCAPED_STRING -> STRING
%import common.NUMBER
%ignore /[\t ]+/
// these are keywords only when another word follows, so a motor can be called "motor"
_MOTOR.2: /motor(?=[ \t]+[A-Za-z_])/
_SERVO.2: /servo(?=[ \t]+[A-Za-z_])/
_CRSERVO.2: /crservo(?=[ \t]+[A-Za-z_])/
_TIMER.2: /timer(?=[ \t]+[A-Za-z_])/
_CONST.2: /const(?=[ \t]+[A-Za-z_])/
_FUNC.2: /func(?=[ \t]+[A-Za-z_])/
_TRACK.2: /track(?=[ \t]+[A-Za-z_])/
_LIMIT.2: /limit(?=[ \t]+[A-Za-z_])/
_ON.2: /on(?=[ \t]+[A-Za-z_])/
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
field_types = {}   # consts and remembered variables -> Java type

TYPES = {"Number": "double", "Integer": "int", "Boolean": "boolean", "Button": "boolean"}
MATH = ("abs", "min", "max")
NOT_BUTTONS = ("left_trigger", "right_trigger", "left_stick_x", "left_stick_y",
               "right_stick_x", "right_stick_y")

def type_of(name, kind, value, local):
    """The Java type for a new name, written with -> or worked out from its value."""
    if kind is None:
        return "boolean" if is_boolean(value, local) else "double"
    if kind not in TYPES:
        error(kind, f'Unknown type "{kind}". Use Number, Integer or Boolean')
    return TYPES[kind]

def is_boolean(node, local):
    if isinstance(node, str):
        return node in ("true", "false") or (local.get(node) or field_types.get(node)) == "boolean"
    if node.data in ("opposite", "either", "both"):
        return True
    if node.data in ("group", "pick"):
        return is_boolean(node.children[0], local)
    if node.data == "math":
        return node.children[1] in ("<", ">", "<=", ">=", "==", "!=")
    if node.data == "field":
        owner, part = node.children
        return part == "busy" or (owner in gamepads and part not in NOT_BUTTONS)
    if node.data == "result":
        return TYPES.get(functions.get(node.children[0])) == "boolean"
    return False

MODES = {"using_encoder": "RUN_USING_ENCODER", "without_encoder": "RUN_WITHOUT_ENCODER",
         "to_position": "RUN_TO_POSITION", "reset_encoder": "STOP_AND_RESET_ENCODER"}

def error(token, message):
    raise SystemExit(f"Line {token.line}: {message}")

def expr(node, local):
    if isinstance(node, str):   # a single number or name
        if node.type == "NAME" and node not in local and node not in kinds and node not in ("true", "false"):
            error(node, f'"{node}" doesn\'t exist')
        return str(node)
    if node.data == "field":
        pad, button = node.children
        reads = {("motor", "position"): "getCurrentPosition", ("motor", "power"): "getPower",
                 ("motor", "velocity"): "getVelocity", ("motor", "busy"): "isBusy",
                 ("crservo", "power"): "getPower", ("servo", "position"): "getPosition",
                 ("timer", "seconds"): "seconds"}
        if (kinds.get(pad), button) in reads:
            return f"{pad}.{reads[kinds[pad], button]}()"
        if pad not in gamepads:
            error(pad, f'"{pad}" is not a Gamepad input')
        if button not in GAMEPAD_FIELDS:
            error(button, f'A gamepad has no "{button}"')
        return f"{pad}.{button}"
    if node.data == "result":
        name, *args = node.children
        values = ", ".join(expr(a, local) for a in args if a is not None)
        if name in MATH and name not in functions:
            return f"Math.{name}({values})"
        if name not in functions:
            error(name, f'There is no function called "{name}"')
        if functions[name] is None:
            error(name, f'"{name}" doesn\'t return anything')
        return f"{name}({values})"
    if node.data == "negative":
        return f"-{expr(node.children[0], local)}"
    if node.data == "group":
        return f"({expr(node.children[0], local)})"
    if node.data == "pick":
        yes, condition, no = (expr(child, local) for child in node.children)
        return f"({condition} ? {yes} : {no})"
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
    # how far the lines directly under "subsystem" are indented
    member = next((re.match(r"[ \t]*", l).group() for l in lines
                   if l[:1] in (" ", "\t") and l.strip() and not l.strip().startswith("#")), "")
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
        mark = "__members" if indent == member else "__java"
        result.append(f"{indent}{mark}{len(java_blocks)}")
        result += [""] * (end - i - 1)   # keep line numbers the same
        java_blocks.append("\n".join(code).strip("\n"))
        i = end
    return "\n".join(result)

def java_code(node):
    return java_blocks[int(re.search(r"[0-9]+", node.children[0]).group())]

def put_java_back(java):
    def replace(match):
        code = java_blocks[int(match.group(3))]
        return textwrap.indent(code, match.group(1))
    return re.sub(r"(?m)^([ \t]*)__(java|members)([0-9]+)$", replace, java)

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

        if line.data == "action":
            owner, verb = line.children
            if kinds.get(owner) != "timer" or verb != "reset":
                error(owner, f'Only a timer has an action like this: {owner}.reset()')
            lines += f"        {owner}.reset();\n"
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
            elif setting == "velocity":
                lines += f"        {motor}.setVelocity({expr(value, local)});\n"
            elif setting == "mode":
                if not isinstance(value, str) or value not in MODES:
                    error(motor, f'The mode must be one of: {", ".join(MODES)}')
                lines += f"        {motor}.setMode(DcMotor.RunMode.{MODES[value]});\n"
            else:
                error(setting, f'You can set mode, target or velocity, not "{setting}"')
            continue

        if line.data == "if_stmt":
            condition, body, otherwise = line.children
            lines += f"        if ({expr(condition, local)}) {{\n"
            lines += block(body, dict(local), returns) + "        }\n"
            if otherwise and otherwise.data == "if_stmt":   # else if
                chain = block(Tree("block", [otherwise]), dict(local), returns)
                lines += "        else " + chain.lstrip()
            elif otherwise:
                lines += "        else {\n" + block(otherwise, dict(local), returns) + "        }\n"
            continue

        if line.data == "call":
            name, *args = line.children
            if name not in functions:
                error(name, f'There is no function called "{name}"')
            values = ", ".join(expr(a, local) for a in args if a is not None)
            lines += f"        {name}({values});\n"
            continue

        name, *kind, value = line.children
        java_value = expr(value, local)
        if line.data == "declare":
            java_type = type_of(name, kind[0], value, local)
            local[name] = java_type
            lines += f"        {java_type} {name} = {java_value};\n"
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
    field_types.clear()
    for item in items:
        if item.data == "timer":
            kinds[item.children[0]] = "timer"
        if item.data in ("const", "variable"):
            name, kind, value = item.children
            field_types[name] = type_of(name, kind, value, {})
        if item.data == "func":
            name, returns = item.children[0], item.children[-2]
            if returns is not None and returns not in TYPES:
                error(returns, f'Unknown return type "{returns}". Use Number, Integer or Boolean')
            functions[name] = returns
        elif item.data == "track":
            functions.update(getCurrentVelocity="Number", updateMaxVelocity=None, getMaxVelocity="Number")
    fields = setup = methods = ""
    for item in items:
        if item.data == "const":
            name, _, value = item.children
            fields += f"    private static final {field_types[name]} {name} = {expr(value, {})};\n"
        elif item.data == "variable":   # remembered between calls
            name, _, value = item.children
            fields += f"    private {field_types[name]} {name} = {expr(value, {})};\n"
        elif item.data == "timer":
            name = item.children[0]
            fields += f"    private final ElapsedTime {name} = new ElapsedTime();\n"
        elif item.data == "servo":
            name, config, option = item.children
            fields += f"    private Servo {name};\n"
            setup += f"        {name} = hardwareMap.get(Servo.class, {config});\n"
            if option in ("brake", "float"):
                error(option, f"A servo can't use {option}")
            if option == "reversed":
                setup += f"        {name}.setDirection(Servo.Direction.REVERSE);\n"
        elif item.data == "crservo":
            name, config, option = item.children
            fields += f"    private CRServo {name};\n"
            setup += f"        {name} = hardwareMap.get(CRServo.class, {config});\n"
            if option in ("brake", "float"):
                error(option, f"A crservo can't use {option}")
            if option == "reversed":
                setup += f"        {name}.setDirection(DcMotorSimple.Direction.REVERSE);\n"
        elif item.data == "motor":
            name, config, *options = item.children
            fields += f"    private DcMotorEx {name};\n"
            setup += f"        {name} = hardwareMap.get(DcMotorEx.class, {config});\n"
            if "reversed" in options:
                setup += f"        {name}.setDirection(DcMotorEx.Direction.REVERSE);\n"
            if "brake" in options:
                setup += f"        {name}.setZeroPowerBehavior(DcMotorEx.ZeroPowerBehavior.BRAKE);\n"
            if "float" in options:
                setup += f"        {name}.setZeroPowerBehavior(DcMotorEx.ZeroPowerBehavior.FLOAT);\n"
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
            setup += apply_limit(block(item.children[0], {}))
        else:
            name, *params, returns, body = item.children
            local = {}
            inputs = []
            gamepads.clear()
            for param in params:
                if param is None:
                    continue
                param_name, kind = param.children
                if kind not in (None, "Gamepad") and kind not in TYPES:
                    error(kind, f'Unknown type "{kind}". Use Number, Integer, Boolean or Gamepad')
                java_type = "Gamepad" if kind == "Gamepad" else TYPES.get(kind, "double")
                if kind == "Gamepad":
                    gamepads.add(param_name)
                local[param_name] = java_type
                inputs.append(f"{java_type} {param_name}")
            return_type = TYPES.get(returns, "void")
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
import com.qualcomm.robotcore.hardware.DcMotorSimple;
import com.qualcomm.robotcore.util.ElapsedTime;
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
