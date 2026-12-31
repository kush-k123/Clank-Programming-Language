"""Turns a simple FTC Java subsystem back into Clank."""
import javalang
from javalang import tree as J

DEVICES = {"DcMotor": "motor", "DcMotorEx": "motor", "Servo": "servo", "CRServo": "crservo"}
LEVEL = {"||": 1, "&&": 2, "==": 4, "!=": 4, "<": 4, ">": 4, "<=": 4, ">=": 4,
         "+": 5, "-": 5, "*": 6, "/": 6}
WORDS = {"||": "or", "&&": "and"}

MODES = {"RUN_USING_ENCODER": "using_encoder", "RUN_WITHOUT_ENCODER": "without_encoder",
         "RUN_TO_POSITION": "to_position", "STOP_AND_RESET_ENCODER": "reset_encoder"}

class Skip(Exception):
    """Raised for Java that Clank has no way to write."""

class Remaker:
    def __init__(self):
        self.devices = {}     # java name -> motor, servo or crservo
        self.limit = False
        self.gamepads = set()   # Gamepad inputs of the current method
        self.calls = set()      # methods the current method calls

    # ----- expressions -----
    def expr(self, node, need=0):
        prefix = list(getattr(node, "prefix_operators", None) or [])
        if getattr(node, "postfix_operators", None) or getattr(node, "selectors", None):
            raise Skip("++, -- or chained calls")
        if isinstance(node, J.Literal):
            text, level = node.value, 9
            if not text[0].isdigit() or not text.replace(".", "", 1).isdigit():
                raise Skip(f"the value {text}")
        elif isinstance(node, J.MemberReference) and not node.qualifier:
            text, level = node.member, 9
        elif isinstance(node, J.MethodInvocation) and not node.qualifier:
            self.calls.add(node.member)
            args = ", ".join(self.number(a) for a in node.arguments)
            text, level = f"{node.member}({args})", 9
        elif (isinstance(node, J.MethodInvocation) and node.member == "getCurrentPosition"
                and self.devices.get(node.qualifier) == "motor"):
            text, level = f"{node.qualifier}.position", 9
        elif (isinstance(node, J.MethodInvocation) and node.member == "getPower"
                and self.devices.get(node.qualifier) in ("motor", "crservo")):
            text, level = f"{node.qualifier}.power", 9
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
        return self.expr(node, 5)   # no and/or/not/comparisons outside an if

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
            if s.type.name not in ("double", "boolean"):
                raise Skip(f"a {s.type.name} variable")
            if any(d.initializer is None for d in s.declarators):
                raise Skip("a variable with no value")
            if s.type.name == "boolean" and not all(
                    isinstance(d.initializer, J.MethodInvocation) for d in s.declarators):
                raise Skip("a boolean variable")
            return [f"{pad}{d.name} : {self.number(d.initializer)}" for d in s.declarators]
        if not isinstance(s, J.StatementExpression):
            raise Skip(type(s).__name__)

        e = s.expression
        if isinstance(e, J.Assignment):
            target = e.expressionl
            if (e.type != "=" or not isinstance(target, J.MemberReference)
                    or target.qualifier or target.selectors):
                raise Skip("this kind of assignment")
            name = target.member
            if self.limit and name.endswith("Target") and self.devices.get(name[:-6]) == "motor":
                name = name[:-6]
            elif name in self.devices:
                raise Skip(f"replacing the device {name}")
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
            if kind and e.member == sets[kind] and not (self.limit and kind == "motor"):
                return [f"{pad}{e.qualifier} = {self.number(e.arguments[0])}"]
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

    consts = []
    for f in fields:
        if f.type.name in DEVICES:
            continue
        for d in f.declarators:
            if {"static", "final"} <= f.modifiers and f.type.name == "double" and d.initializer:
                try:
                    consts.append(f"    const {d.name} : {r.number(d.initializer)}")
                    continue
                except Skip:
                    pass
            ours = (track and "velocity" in d.name.lower()) or (r.limit and d.name.endswith("Target"))
            if not ours:
                warnings.append(f"field {d.name} was not converted")

    # constructor: hardware setup and on init
    config, options, init = {}, {}, []
    constructors = [c for c in cls.body if isinstance(c, J.ConstructorDeclaration)]
    if len(constructors) > 1:
        warnings.append("only the first constructor was converted")
    for s in (constructors[0].body if constructors else []):
        e = getattr(s, "expression", None)
        try:
            if (isinstance(e, J.Assignment) and isinstance(e.value, J.MethodInvocation)
                    and e.value.qualifier == "hardwareMap" and e.value.member == "get"):
                config[e.expressionl.member] = e.value.arguments[1].value
            elif isinstance(e, J.MethodInvocation) and e.member == "setDirection" \
                    and r.devices.get(e.qualifier) == "motor":
                way = {"REVERSE": "reversed", "FORWARD": "forward"}[e.arguments[0].member]
                options.setdefault(e.qualifier, []).append(way)
            elif isinstance(e, J.MethodInvocation) and e.member == "setZeroPowerBehavior" \
                    and r.devices.get(e.qualifier) == "motor" and e.arguments[0].member == "BRAKE":
                options.setdefault(e.qualifier, []).append("brake")
            else:
                init += r.statement(s, 8, set())
        except (Skip, KeyError, AttributeError, IndexError) as why:
            where = f"line {s.position.line}" if s.position else "a line"
            warnings.append(f"constructor {where} was not converted")

    devices = []
    for name, kind in r.devices.items():
        if name not in config:
            warnings.append(f"{name} has no hardwareMap.get in the constructor")
            continue
        extra = ", ".join(options.get(name, []))
        devices.append(f"    {kind} {name} : {config[name]} {extra}".rstrip())

    # methods
    done = {}
    for m in cls.body:
        if not isinstance(m, J.MethodDeclaration) or m.name in generated:
            continue
        try:
            returns = ""
            if m.return_type is not None:
                kind = {"double": "Number", "boolean": "Button"}.get(m.return_type.name)
                if not kind:
                    raise Skip(f"it returns a {m.return_type.name}")
                returns = f" -> {kind}"
            if "static" in m.modifiers:
                raise Skip("it is static")
            params = []
            r.gamepads = set()
            for p in m.parameters:
                if p.type.name not in ("double", "boolean", "Gamepad") or p.type.dimensions:
                    raise Skip(f"a {p.type.name} input")
                if p.type.name == "Gamepad":
                    r.gamepads.add(p.name)
                kind = {"boolean": " -> Button", "Gamepad": " -> Gamepad"}.get(p.type.name, "")
                params.append(p.name + kind)
            calls = set()
            r.calls = calls
            lines = r.block(m.body, 8, calls)
            if not lines:
                raise Skip("it has nothing Clank can write")
            done[m.name] = ([f"    func {m.name}({', '.join(params)}){returns}:"] + lines, calls)
        except Skip as why:
            warnings.append(f"method {m.name} was not converted: {why}")

    # a method that calls a missing method can't be kept either
    changed = True
    while changed:
        changed = False
        for name, (_, calls) in list(done.items()):
            if calls - set(done) - (tracking if track else set()):
                del done[name]
                warnings.append(f"method {name} was not converted: it calls a missing method")
                changed = True

    out = [f"subsystem {cls.name}:"] + consts + devices
    if r.limit:
        out += ["", "    limit power together"]
    if init:
        out += ["", "    on init:"] + init
    for lines, _ in done.values():
        out += [""] + lines
    if track:
        out += ["", "    track maxVelocity of all motors"]
    if len(out) == 1:
        raise SystemExit("Nothing in that file could be converted")
    header = [f"# NOTE: {w}" for w in warnings]
    return cls.name, "\n".join(header + out) + "\n", warnings
