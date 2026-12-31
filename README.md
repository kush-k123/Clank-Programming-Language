# Clank

Clank is a small language for writing FTC subsystems. You describe the hardware and what it does, and Clank writes the Java.

## Why

I got the idea while coding for FTC. Subsystems repeat the same setup: imports, fields, `hardwareMap.get`, motor direction and brake settings. In Clank, each motor takes one line.

## Quick start

You need Python 3. Clone or download this project, then open a terminal in its folder.

On Mac or Linux:

```
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e .
```

On Windows (Command Prompt):

```
py -m venv .venv
.venv\Scripts\activate
python -m pip install -e .
```

This installs Clank and Lark. Now translate a file:

```
clank run examples/Drivetrain.clank
```

This creates `Drivetrain.java` next to the `.clank` file. Copy it into `TeamCode`, in `org/firstinspires/ftc/teamcode/subsystems`, and build in Android Studio.

When you open a new terminal, run the activate command again before using `clank`.

## Syntax highlighting (VS Code)

Clank includes a small VS Code extension that colors `.clank` files.

1. Open VS Code.
2. Open the Command Palette (`Cmd+Shift+P` on Mac, `Ctrl+Shift+P` on Windows or Linux).
3. Run **Developer: Install Extension from Location...**
4. Select the `clank-vscode` folder from this project.
5. Run **Developer: Reload Window**, then open a `.clank` file.

If the file shows as **Plain Text**, click that label in the bottom-right corner and choose **clank**. Colors depend on your VS Code theme.

## Commands

```
clank run xxx.clank            # Clank to Java
clank remake xxx.java          # Java to Clank
```

Add `--out folder` to either command to choose where the new file goes. Without it, the file is saved next to the original. `clank run` replaces an existing Java file with the same name, but `remake` never replaces a `.clank` file.

`remake` converts simple FTC subsystems, not all Java. Anything it can't convert is left out and listed in a warning and a `# NOTE` comment, so check those before using the result. Java comments are not kept.

## Example

```
subsystem Drivetrain:
    motor frontLeft : "FrontLeftMotor" reversed, brake
    motor backLeft : "BackLeftMotor" reversed, brake
    motor frontRight : "FrontRightMotor" forward, brake
    motor backRight : "BackRightMotor" forward, brake

    func omniDrive(fl, bl, fr, br):
        frontLeft = fl
        backLeft = bl
        frontRight = fr
        backRight = br

    func arcadeDrive(forward, turn):
        left : forward + turn
        right : forward - turn
        omniDrive(left, left, right, right)

    func stop():
        omniDrive(0, 0, 0, 0)

    track maxVelocity of all motors

```

A subsystem does nothing until an OpMode creates it and calls it:

```java
Intake intake = new Intake(hardwareMap);
// inside your loop:
intake.update(gamepad1.left_stick_y, gamepad1.dpad_left, gamepad1.dpad_right);
``` 
In normal java (with comments), this would be 85 lines. Clank shortens it to 21 with zero loss in functionality.

Normal Java:
``` java
package org.firstinspires.ftc.teamcode.subsystems;

import com.qualcomm.robotcore.hardware.HardwareMap;
import com.qualcomm.robotcore.hardware.DcMotorEx;

public class Drivetrain {
    private DcMotorEx frontLeftDrive;
    private DcMotorEx backLeftDrive;
    private DcMotorEx frontRightDrive;
    private DcMotorEx backRightDrive;
    private double maxObservedVelocity = 0;
    private double currentVelocity = 0;

    // Constructor to initialize hardware using the OpMode's hardwareMap
    public Drivetrain(HardwareMap hardwareMap) {
        frontLeftDrive = hardwareMap.get(DcMotorEx.class, "FrontLeftMotor");
        backLeftDrive = hardwareMap.get(DcMotorEx.class, "BackLeftMotor");
        frontRightDrive = hardwareMap.get(DcMotorEx.class, "FrontRightMotor");
        backRightDrive = hardwareMap.get(DcMotorEx.class, "BackRightMotor");

        frontLeftDrive.setDirection(DcMotorEx.Direction.REVERSE);
        backLeftDrive.setDirection(DcMotorEx.Direction.REVERSE);
        frontRightDrive.setDirection(DcMotorEx.Direction.FORWARD);
        backRightDrive.setDirection(DcMotorEx.Direction.FORWARD);

        frontLeftDrive.setZeroPowerBehavior(DcMotorEx.ZeroPowerBehavior.BRAKE);
        backLeftDrive.setZeroPowerBehavior(DcMotorEx.ZeroPowerBehavior.BRAKE);
        frontRightDrive.setZeroPowerBehavior(DcMotorEx.ZeroPowerBehavior.BRAKE);
        backRightDrive.setZeroPowerBehavior(DcMotorEx.ZeroPowerBehavior.BRAKE);
    }

    public void omniDrive(double frontLeftPower, double backLeftPower, double frontRightPower, double backRightPower) {

        frontLeftDrive.setPower(frontLeftPower);
        frontRightDrive.setPower(frontRightPower);
        backLeftDrive.setPower(backLeftPower);
        backRightDrive.setPower(backRightPower);
    }

    public void arcadeDrive(double forward, double turn)
    {
        double leftPower = forward + turn;
        double rightPower = forward - turn;
        omniDrive(leftPower, leftPower, rightPower, rightPower);
    }

    public void stop()
    {
        omniDrive(0,0,0,0);
    }
    // Gets the highest current velocity across all four motors
    public double getCurrentVelocity() {

        currentVelocity = Math.max(
                Math.abs(frontLeftDrive.getVelocity()),
                Math.abs(frontRightDrive.getVelocity())
        );

        currentVelocity = Math.max(
                currentVelocity,
                Math.abs(backLeftDrive.getVelocity())
        );

        currentVelocity = Math.max(
                currentVelocity,
                Math.abs(backRightDrive.getVelocity())
        );

        return currentVelocity;
    }

    // Updates the highest velocity ever recorded
    public void updateMaxVelocity() {

        double velocity = getCurrentVelocity();

        if (velocity > maxObservedVelocity) {
            maxObservedVelocity = velocity;
        }
    }

    public double getMaxVelocity() {
        return maxObservedVelocity;
    }
}
```

## Language guide

| Syntax | Meaning |
|---|---|
| `subsystem Name:` | Starts a subsystem, which becomes a Java class |
| `motor name : "ConfigName"` | A motor. Options: `forward` (default), `reversed`, `brake` |
| `servo name : "ConfigName"` | A positional servo |
| `crservo name : "ConfigName"` | A continuously rotating servo | 
| `const NAME : 0.5` | A fixed number |
| `name : value` | Creates a variable inside a function |
| `name = value` | Sets a motor's power, a servo's position or a variable |
| `on init:` | Runs once when the subsystem is created. Put it after your hardware lines |
| `func name(a, b -> Button):` | A function. Inputs are numbers unless marked `Button` |
| `func name() -> Number:` | A function that returns a value (`Number` or `Button`) |
| `motor.mode = to_position` | Sets the motor mode |
| `motor.target = 500` / `motor.position` | Sets the target or reads the encoder position |
| `motor.power` | Reads a motor's or `crservo`'s current power |
| `if condition:` / `else if condition:` / `else:` | Runs the first block whose condition is true, or the `else` block if none are. Combine conditions with `and` or `or`, and reverse one with `not` |
| `track maxVelocity of all motors` | Adds methods for current and highest motor speed |
| `limit power together` | Scales all motor powers down equally if any would go over 1 (if your programs asks for 1.5 left and 0.5 right, this scales it down to 1.0 left and 0.33 right , maintaining the 3:1 ratio.)|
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

- No loops or sensors yet.
- Functions cannot return values.
- Not tested on a physical robot.

## AI assistance

I used Claude (by Anthropic) to help design the language and write the translator.
