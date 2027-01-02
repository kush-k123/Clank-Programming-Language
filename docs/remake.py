"""Turns a simple FTC Java subsystem back into Clank."""
import re
import textwrap

import javalang
from javalang import tree as J

CLANK_TYPES = {"double": "Number", "int": "Integer", "boolean": "Boolean"}
DEVICES = {"DcMotor": "motor", "DcMotorEx": "motor", "Servo": "servo", "CRServo": "crservo"}
LEVEL = {"||": 1, "&&": 2, "==": 4, "!=": 4, "<": 4, ">": 4, "<=": 4, ">=": 4,
         "+": 5, "-": 5, "*": 6, "/": 6}
WORDS = {"||": "or", "&&": "and"}

MODES = {"RUN_USING_ENCODER": "using_encoder", "RUN_WITHOUT_ENCODER": "without_encoder",
         "RUN_TO_POSITION": "to_position", "STOP_AND_RESET_ENCODER": "reset_encoder"}

READS = {("motor", "getCurrentPosition"): "position", ("motor", "getPower"): "power",
         ("motor", "getVelocity"): "velocity", ("motor", "isBusy"): "busy",
         ("crservo", "getPower"): "power", ("servo", "getPosition"): "position",
         ("timer", "seconds"): "seconds"}

class Skip(Exception):
    """Raised for Java that Clank has no way to write."""

class Remaker:
    def __init__(self):
        self.devices = {}     # java name -> motor, servo or crservo
        self.limit = False
        self.gamepads = set()   # Gamepad inputs of the current method
        self.calls = set()      # methods the current method calls
        self.known = set()      # names Clank can see
        self.variables = set()  # numbers remembered between calls
        self.locals = set()     # variables made inside the current method

    # ----- expressions -----
    def expr(self, node, need=0):
        prefix = list(getattr(node, "prefix_operators", None) or [])
        if getattr(node, "postfix_operators", None) or getattr(node, "selectors", None):
            raise Skip("++, -- or chained calls")
        if isinstance(node, J.Literal):
            text, level = node.value, 9
            if text not in ("true", "false") and (
                    not text[0].isdigit() or not text.replace(".", "", 1).isdigit()):
                raise Skip(f"the value {text}")
        elif isinstance(node, J.MemberReference) and not node.qualifier:
            if node.member not in self.known and node.member not in self.devices:
                raise Skip(f"it uses {node.member}")
            text, level = node.member, 9
        elif isinstance(node, J.MethodInvocation) and not node.qualifier:
            self.calls.add(node.member)
            args = ", ".join(self.number(a) for a in node.arguments)
            text, level = f"{node.member}({args})", 9
        elif (isinstance(node, J.MethodInvocation) and node.qualifier == "Math"
                and node.member in ("abs", "min", "max")):
            args = ", ".join(self.number(a) for a in node.arguments)
            text, level = f"{node.member}({args})", 9
        elif (isinstance(node, J.MethodInvocation) and not node.arguments
                and (self.devices.get(node.qualifier), node.member) in READS):
            part = READS[self.devices[node.qualifier], node.member]
            text, level = f"{node.qualifier}.{part}", 9
        elif isinstance(node, J.TernaryExpression):
            text = (f"{self.expr(node.if_true, 1)} if {self.expr(node.condition, 1)} "
                    f"else {self.expr(node.if_false)}")
            level = 0
        elif isinstance(node, J.MemberReference) and node.qualifier in self.gamepads:
            text, level = f"{node.qualifier}.{node.member}", 9
        elif isinstance(node, J.BinaryOperation) and node.operator in LEVEL:
            level = LEVEL[node.operator]
            left = self.expr(node.operandl, level + 1 if level == 4 else level)
            right = self.expr(node.operandr, level + 1)
            text = f"{left} {WORDS.get(node.operator, node.operator)} {right}"
        else:
            raise Skip("a kind of expression Clank doesn't have")
        for op in reversed(prefix):
            if op == "-":
                text, level = (f"-{text}" if level >= 7 else f"-({text})"), 8
            elif op == "!":
                text, level = (f"not {text}" if level >= 3 else f"not ({text})"), 3
            else:
                raise Skip(f"the operator {op}")
        return f"({text})" if level < need else text

    def number(self, node):
        return self.expr(node)

    # ----- statements -----
    def block(self, statements, indent, calls):
        lines = []
        for s in statements or []:
            lines += self.statement(s, indent, calls)
        return lines

    def body_of(self, s, indent, calls):
        inner = s.statements if isinstance(s, J.BlockStatement) else [s]
        lines = self.block(inner, indent, calls)
        if not lines:
            raise Skip("an empty if or else")
        return lines

    def statement(self, s, indent, calls):
        pad = " " * indent
        if getattr(s, "label", None):
            raise Skip("a label")
        if isinstance(s, J.IfStatement):
            lines = [f"{pad}if {self.expr(s.condition)}:"]
            lines += self.body_of(s.then_statement, indent + 4, calls)
            if isinstance(s.else_statement, J.IfStatement):
                chain = self.statement(s.else_statement, indent, calls)
                lines += [f"{pad}else {chain[0].lstrip()}"] + chain[1:]
            elif s.else_statement:
                lines += [f"{pad}else:"] + self.body_of(s.else_statement, indent + 4, calls)
            return lines
        if isinstance(s, J.ReturnStatement):
            if s.expression is None:
                raise Skip("an early return")
            return [f"{pad}return {self.expr(s.expression)}"]
        if isinstance(s, J.LocalVariableDeclaration):
            if s.type.name not in CLANK_TYPES or s.type.dimensions:
                raise Skip(f"a {s.type.name} variable")
            if any(d.initializer is None for d in s.declarators):
                raise Skip("a variable with no value")
            lines = []
            for d in s.declarators:
                mark = "" if s.type.name == "double" else f" -> {CLANK_TYPES[s.type.name]}"
                lines.append(f"{pad}{d.name}{mark} : {self.number(d.initializer)}")
                self.known.add(d.name)
                self.locals.add(d.name)
            return lines
        if not isinstance(s, J.StatementExpression):
            raise Skip(type(s).__name__)

        e = s.expression
        if isinstance(e, J.Assignment):
            target = e.expressionl
            if (e.type in ("+=", "-=", "*=", "/=") and isinstance(target, J.MemberReference)
                    and not target.qualifier and not target.selectors
                    and (target.member in self.variables or target.member in self.locals)):
                return [f"{pad}{target.member} {e.type} {self.number(e.value)}"]
            if (e.type != "=" or not isinstance(target, J.MemberReference)
                    or target.qualifier or target.selectors):
                raise Skip("this kind of assignment")
            name = target.member
            if self.limit and name.endswith("Target") and self.devices.get(name[:-6]) == "motor":
                name = name[:-6]
            elif name in self.devices:
                raise Skip(f"replacing the device {name}")
            elif name not in self.known:
                raise Skip(f"it changes {name}")
            return [f"{pad}{name} = {self.number(e.value)}"]
        if isinstance(e, J.MethodInvocation) and not e.selectors and not e.prefix_operators:
            if not e.qualifier:
                if self.limit and e.member == "applyPowers":
                    return []
                calls.add(e.member)
                args = ", ".join(self.number(a) for a in e.arguments)
                return [f"{pad}{e.member}({args})"]
            kind = self.devices.get(e.qualifier)
            sets = {"motor": "setPower", "crservo": "setPower", "servo": "setPosition"}
            if kind in sets and e.member == sets[kind] and not (self.limit and kind == "motor"):
                return [f"{pad}{e.qualifier} = {self.number(e.arguments[0])}"]
            if kind == "motor" and e.member == "setVelocity" and len(e.arguments) == 1:
                return [f"{pad}{e.qualifier}.velocity = {self.number(e.arguments[0])}"]
            if kind == "timer" and e.member == "reset" and not e.arguments:
                return [f"{pad}{e.qualifier}.reset()"]
            if kind == "motor" and e.member == "setTargetPosition":
                value = e.arguments[0]
                if isinstance(value, J.Cast):
                    value = value.expression
                return [f"{pad}{e.qualifier}.target = {self.number(value)}"]
            if kind == "motor" and e.member == "setMode":
                mode = getattr(e.arguments[0], "member", None)
                if mode in MODES:
                    return [f"{pad}{e.qualifier}.mode = {MODES[mode]}"]
            raise Skip(f"{e.qualifier}.{e.member}()")
        raise Skip("this statement")

def invocations(node):
    return [n for _, n in node.filter(J.MethodInvocation)] if node else []

TOKENS = re.compile(r'''//[^\n]*|/\*.*?\*/|"(?:\\.|[^"\\\n])*"|'(?:\\.|[^'\\\n])*'|[{}();,]|[^\s{}();,"'/]+|/''', re.S)

def split_members(source):
    """Returns the original text of each thing inside the first class, comments included."""
    tokens = [t for t in TOKENS.finditer(source) if not t.group().startswith(("//", "/*"))]
    i = 0
    while tokens[i].group() != "class":
        i += 1
    while tokens[i].group() != "{":
        i += 1
    start, braces, parens, chunks = tokens[i].end(), 0, 0, []
    for n in range(i + 1, len(tokens)):
        t = tokens[n].group()
        braces += (t == "{") - (t == "}")
        parens += (t == "(") - (t == ")")
        if braces < 0:        # end of the class
            break
        if braces or parens or t not in (";", "}"):
            continue
        if t == "}" and tokens[n + 1].group() in (";", ","):
            continue          # an array or anonymous class: wait for the ;
        if t == "}" and tokens[n + 1].group() in ("else", "catch", "finally", "while"):
            continue
        text = source[start:tokens[n].end()]
        start = tokens[n].end()
        if text.strip() != ";":
            chunks.append(text.expandtabs(4))
    return chunks

def tidy(text):
    return textwrap.dedent(text.strip("\n")).strip("\n").split("\n")

def java_block(lines, indent):
    pad = " " * indent
    return [f"{pad}java:"] + [f"{pad}    {line}".rstrip() for line in lines]

def statement_text(constructor, body, wanted):
    """The original lines of one statement in the constructor."""
    inside = constructor[constructor.index("{") + 1:constructor.rindex("}")]
    pieces = split_members("class X {" + inside + "}")
    if len(pieces) != len(body):
        raise SystemExit("Couldn't separate the constructor. Remake it by hand")
    return tidy(pieces[next(i for i, s in enumerate(body) if s is wanted)])

def remake(source):
    """Returns (class name, clank source, list of warnings)."""
    unit = javalang.parse.parse(source)
    classes = [t for t in unit.types if isinstance(t, J.ClassDeclaration)]
    if not classes:
        raise SystemExit("No class found in that file")
    cls = classes[0]
    r, warnings = Remaker(), []
    fields = [f for f in cls.body if isinstance(f, J.FieldDeclaration)]
    methods = {m.name: m for m in cls.body if isinstance(m, J.MethodDeclaration)}
    for f in fields:
        if f.type.name in DEVICES:
            for d in f.declarators:
                r.devices[d.name] = DEVICES[f.type.name]
    motors = [n for n, kind in r.devices.items() if kind == "motor"]

    # recognise the methods that Clank writes for you
    generated = set()
    if motors and "applyPowers" in methods:
        sent = set()
        for call in invocations(methods["applyPowers"]):
            arg = call.arguments[0] if call.arguments else None
            if (call.member == "setPower" and isinstance(arg, J.BinaryOperation)
                    and arg.operator == "/"
                    and getattr(arg.operandl, "member", "") == f"{call.qualifier}Target"):
                sent.add(call.qualifier)
        if sent == set(motors):
            r.limit = True
            generated.add("applyPowers")
    tracking = {"getCurrentVelocity", "updateMaxVelocity", "getMaxVelocity"}
    track = False
    if motors and tracking <= set(methods):
        read = {c.qualifier for c in invocations(methods["getCurrentVelocity"])
                if c.member == "getVelocity"}
        if read == set(motors):
            track = True
            generated |= tracking

    texts = split_members(source)
    if len(texts) != len(cls.body):
        raise SystemExit("Couldn't read the layout of that class")
    original = {id(member): text for member, text in zip(cls.body, texts)}
    if cls.extends or getattr(cls, "implements", None):
        warnings.append("extends/implements was dropped from the class line")

    constructors = [c for c in cls.body if isinstance(c, J.ConstructorDeclaration)]
    if len(constructors) > 1:
        raise SystemExit("Clank can't remake a class with more than one constructor")
    body, hardware_map = [], "hardwareMap"
    if constructors:
        params = constructors[0].parameters
        if [p.type.name for p in params] != ["HardwareMap"]:
            raise SystemExit("Clank can only remake a constructor that takes just a HardwareMap")
        body, hardware_map = constructors[0].body, params[0].name

    # devices whose configuration name is written out in the constructor
    config = {}
    for s in body:
        e = getattr(s, "expression", None)
        if (isinstance(e, J.Assignment) and isinstance(e.value, J.MethodInvocation)
                and e.value.qualifier == hardware_map and e.value.member == "get"
                and isinstance(e.value.arguments[1], J.Literal)):
            name = getattr(e.expressionl, "member", None)
            if name in r.devices:
                config[name] = e.value.arguments[1].value
    r.devices = {name: kind for name, kind in r.devices.items() if name in config}
    timers = [d.name for f in fields if f.type.name == "ElapsedTime" for d in f.declarators
              if isinstance(d.initializer, J.ClassCreator) and not d.initializer.arguments]
    for name in timers:
        r.devices[name] = "timer"

    consts, dropped, kept_fields = [], [], []
    for f in fields:
        names = [d.name for d in f.declarators]
        if f.type.name in DEVICES and all(n in r.devices for n in names):
            continue
        if all(n in timers for n in names):
            continue
        mark = "" if f.type.name == "double" else f" -> {CLANK_TYPES.get(f.type.name)}"
        if f.type.name in CLANK_TYPES and {"static", "final"} <= f.modifiers:
            try:
                lines = [f"    const {d.name}{mark} : {r.number(d.initializer)}" for d in f.declarators]
                consts += lines
                r.known.update(names)
                continue
            except (Skip, AttributeError):
                pass
        if r.limit and all(n.endswith("Target") and n[:-6] in r.devices for n in names):
            continue          # Clank declares these itself
        if track and all("velocity" in n.lower() for n in names):
            dropped.append(f)  # only needed if kept Java still uses them
            continue
        if f.type.name in CLANK_TYPES and not ({"static", "final", "volatile"} & f.modifiers):
            try:
                empty = "false" if f.type.name == "boolean" else "0"
                lines = [f"    {d.name}{mark} : {r.number(d.initializer) if d.initializer else empty}"
                         for d in f.declarators]
                consts += lines
                r.known.update(names)
                r.variables.update(names)
                continue
            except (Skip, AttributeError):
                pass
        kept_fields.append(f)
    r.known.update(r.devices)

    # constructor: whatever isn't hardware setup goes in on init
    options, init, pending = {}, [], []
    def flush():
        if pending:
            init.extend(java_block(pending, 8))
            pending.clear()
    for s in body:
        e = getattr(s, "expression", None)
        if (isinstance(e, J.Assignment) and isinstance(e.value, J.MethodInvocation)
                and getattr(e.expressionl, "member", None) in config and e.value.member == "get"):
            continue
        if isinstance(e, J.MethodInvocation) and r.devices.get(e.qualifier) in ("servo", "crservo"):
            arg = getattr(e.arguments[0], "member", None) if e.arguments else None
            if e.member == "setDirection" and arg in ("REVERSE", "FORWARD"):
                if arg == "REVERSE":
                    options[e.qualifier] = ["reversed"]
                continue
        if isinstance(e, J.MethodInvocation) and r.devices.get(e.qualifier) == "motor":
            arg = getattr(e.arguments[0], "member", None) if e.arguments else None
            if e.member == "setDirection" and arg in ("REVERSE", "FORWARD"):
                options.setdefault(e.qualifier, []).append(
                    "reversed" if arg == "REVERSE" else "forward")
                continue
            if e.member == "setZeroPowerBehavior" and arg in ("BRAKE", "FLOAT"):
                options.setdefault(e.qualifier, []).append(arg.lower())
                continue
        try:
            lines = r.statement(s, 8, set())
            flush()
            init += lines
        except (Skip, AttributeError, IndexError):
            pending.extend(statement_text(original[id(constructors[0])], body, s))
            warnings.append("part of the constructor was kept as Java")
    flush()

    devices = []
    for name, kind in r.devices.items():
        if kind == "timer":
            devices.append(f"    timer {name}")
            continue
        extra = ", ".join(options.get(name, []))
        devices.append(f"    {kind} {name} : {config[name]} {extra}".rstrip())

    # methods and anything else in the class
    done, kept = {}, {}
    names = [m.name for m in cls.body if isinstance(m, J.MethodDeclaration)]
    for m in cls.body:
        if isinstance(m, (J.FieldDeclaration, J.ConstructorDeclaration)):
            continue
        if not isinstance(m, J.MethodDeclaration):
            kept[id(m)] = m
            warnings.append(f"{getattr(m, 'name', 'something')} was kept as Java")
            continue
        if m.name in generated:
            continue
        try:
            if names.count(m.name) > 1:
                raise Skip("there are two methods with this name")
            returns = ""
            if m.return_type is not None:
                kind = CLANK_TYPES.get(m.return_type.name)
                if not kind or m.return_type.dimensions:
                    raise Skip(f"it returns a {m.return_type.name}")
                returns = f" -> {kind}"
            if "static" in m.modifiers or m.body is None:
                raise Skip("it is static or has no body")
            params = []
            r.gamepads, r.calls, r.locals = set(), set(), set()
            before = set(r.known)
            try:
                for p in m.parameters:
                    if p.type.name not in (*CLANK_TYPES, "Gamepad") or p.type.dimensions:
                        raise Skip(f"a {p.type.name} input")
                    if p.type.name == "Gamepad":
                        r.gamepads.add(p.name)
                    r.known.add(p.name)
                    kind = CLANK_TYPES.get(p.type.name, "Gamepad")
                    mark = "" if kind == "Number" else f" -> {kind}"
                    params.append(p.name + mark)
                lines = r.block(m.body, 8, r.calls)
            finally:
                r.known = before
            if not lines:
                raise Skip("it has nothing Clank can write")
            done[m.name] = (m, [f"    func {m.name}({', '.join(params)}){returns}:"] + lines, r.calls)
        except Skip as why:
            kept[id(m)] = m
            warnings.append(f"method {m.name} was kept as Java: {why}")

    # Clank can't call a Java method, so callers of one stay in Java too
    changed = True
    while changed:
        changed = False
        for name, (m, _, calls) in list(done.items()):
            if calls - set(done) - (tracking if track else set()):
                del done[name]
                kept[id(m)] = m
                warnings.append(f"method {name} was kept as Java: it calls a Java method")
                changed = True

    java = [original[id(m)] for m in cls.body if id(m) in kept]
    everything = "\n".join(java + init)
    kept_fields += [f for f in dropped
                    if any(re.search(rf"\b{d.name}\b", everything) for d in f.declarators)]
    added = {f"import com.qualcomm.robotcore.hardware.{n};" for n in
             "HardwareMap DcMotor DcMotorEx Servo CRServo Gamepad DcMotorSimple".split()}
    added.add("import com.qualcomm.robotcore.util.ElapsedTime;")
    top = [line.strip() for line in source.split("\n")
           if line.startswith("import ") and line.strip() not in added]
    if not (java or kept_fields or "java:" in everything):
        top = []
    if hardware_map != "hardwareMap" and "java:" in "\n".join(init):
        alias = f"HardwareMap {hardware_map} = hardwareMap;"
        if init[0].strip() == "java:":
            init.insert(1, f"            {alias}")
        else:
            init = java_block([alias], 8) + init
    members = list(top)
    for f in kept_fields:
        members += tidy(original[id(f)])
        warnings.append(f"field {f.declarators[0].name} was kept as Java")
    for text in java:
        members += [""] + tidy(text)

    out = [f"subsystem {cls.name}:"] + consts + devices
    if members:
        out += [""] + java_block(members, 4)
    if r.limit:
        out += ["", "    limit power together"]
        if java:
            warnings.append("setPower inside java: blocks skips limit power together")
    if init:
        out += ["", "    on init:"] + init
    for _, lines, _ in done.values():
        out += [""] + lines
    if track:
        out += ["", "    track maxVelocity of all motors"]
    if len(out) == 1:
        raise SystemExit("Nothing in that file could be converted")
    header = [f"# NOTE: {w}" for w in warnings]
    return cls.name, "\n".join(header + out) + "\n", warnings
