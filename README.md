# Clank

Clank is a small language for writing FTC subsystems. You describe the hardware and what it does, and Clank writes the Java.

## Why

I got the idea while coding for FTC. Subsystems repeat the same setup: imports, fields, `hardwareMap.get`, motor direction and brake settings. In Clank, each motor takes one line.

## Quick start

You need Python 3 and Lark.

```
python -m pip install lark
python clank.py Intake.clank
```

This creates `Intake.java` in the folder you run it from. Copy it into `TeamCode`, in `org/firstinspires/ftc/teamcode/subsystems`, and build in Android Studio. On a Mac, you may need `python3` instead of `python`.

## Example

```
subsystem Intake:
    const DOWN_POSITION : 1.0
    const UP_POSITION : 0.5    # placeholder, tune while testing

    servo intakeServo : "intakeServo"
    motor intakeMotor : "intakeMotor" brake

    on init:
        intakeServo = DOWN_POSITION

    func update(stickY, dpLeft -> Button, dpRight -> Button):
        intakeMotor = -stickY

        if dpLeft:
            intakeServo = DOWN_POSITION
        if dpRight:
            intakeServo = UP_POSITION
```

A subsystem does nothing until an OpMode creates it and calls it:

```java
Intake intake = new Intake(hardwareMap);
// inside your loop:
intake.update(gamepad1.left_stick_y, gamepad1.dpad_left, gamepad1.dpad_right);
```

## Language guide

| Syntax | Meaning |
|---|---|
| `subsystem Name:` | Starts a subsystem, which becomes a Java class |
| `motor name : "ConfigName"` | A motor. Options: `forward` (default), `reversed`, `brake` |
| `servo name : "ConfigName"` | A positional servo |
| `const NAME : 0.5` | A fixed number |
| `name : value` | Creates a variable inside a function |
| `name = value` | Sets a motor's power, a servo's position or a variable |
| `on init:` | Runs once when the subsystem is created. Put it after your hardware lines |
| `func name(a, b -> Button):` | A function. Inputs are numbers unless marked `Button` |
| `if condition:` / `else:` | Runs a block when a condition is true, or otherwise |
| `track maxVelocity of all motors` | Adds methods for current and highest motor speed |
| `# text` | A comment |

Indent blocks with 4 spaces. Math supports `+ - * /` and parentheses. Comparisons are `< > <= >= == !=`.

For `track`, call `updateMaxVelocity()` in your OpMode loop. Speeds are in encoder ticks per second.

## Errors

Clank points to the line with the problem:

```
Syntax error on line 3:
    func f()
This line needs a : at the end.
```

## How it works

`clank.py` uses [Lark](https://github.com/lark-parser/lark) to parse the source into a tree, then walks that tree and writes Java.

## Limitations

- No loops, sensors or continuous rotation servos yet.
- Functions cannot return values.
- Not tested on a physical robot.

## AI assistance

I used Claude (by Anthropic) to help design the language and write the translator.
