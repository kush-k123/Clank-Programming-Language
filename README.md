# Clank
 
Clank is a small language for writing FTC subsystems. You describe the hardware and what it does, and Clank writes the Java. It can also turn simple Java subsystems back into Clank.
 
## Why
 
I got the idea while coding for FTC. A CAD teammate was redesigning our drivetrain and wanted to understand what the current code did, so they could design around it. No programmers were around, so they opened the file themselves and found long Java full of boilerplate and object-oriented concepts they didn't know. That's why I created Clank: a simpler language that helps FTC team members who don't know advanced Java understand their robot's code.
 
## Quick start

You need Python 3, Git and [pipx](https://pipx.pypa.io/).

Install pipx if you don't have it:

| System | Commands |
|---|---|
| Mac (Homebrew) | `brew install pipx`, then `pipx ensurepath` |
| Windows | `py -m pip install --user pipx`, then `py -m pipx ensurepath` |
| Debian/Debian Based Distros | `sudo apt install pipx`, then `pipx ensurepath` |
| Arch/Arch Based Distros | `sudo pacman -S pipx`, then `pipx ensurepath`

Open a new terminal and install Clank:

```
https://github.com/kush-k123/Clank-Programming-Language.git
```

Now `clank` works in any folder:

```
clank run MySubsystem.clank
```

This creates a `.java` file next to your `.clank` file. The file is named after the `subsystem`. Copy it into `TeamCode`, in `org/firstinspires/ftc/teamcode/subsystems`, and build in Android Studio.

To update Clank later, run the install command again with `--force` added.
## Commands
 
```
clank run File.clank           # Clank to Java
clank remake File.java         # Java to Clank
```
 
Add `--out folder` to either command to choose where the new file goes. Without it, the file is saved next to the original. `clank run` replaces an existing Java file with the same name, but `remake` never replaces a `.clank` file.
 
`remake` works best on simple FTC subsystems. Methods, fields and constructor code that Clank can't express are kept as Java inside `java:` blocks, and each one is listed in a warning and a `# NOTE` comment. Comments in converted code are not kept. `remake` stops with a message if a class has more than one constructor, or a constructor that takes anything besides a `HardwareMap`. Always build the result before using it.
 
## Syntax highlighting (VS Code)
 
Clank includes a small VS Code extension that colors `.clank` files.
 
1. Open VS Code.
2. Open the Command Palette (`Cmd+Shift+P` on Mac, `Ctrl+Shift+P` on Windows or Linux).
3. Run **Developer: Install Extension from Location...**
4. Select the `clank-vscode` folder from this project.
5. Run **Developer: Reload Window**, then open a `.clank` file.
 
If the file shows as **Plain Text**, click that label in the bottom-right corner and choose **clank**. Colors depend on your VS Code theme.
 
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
Drivetrain drivetrain = new Drivetrain(hardwareMap);
// inside your loop:
drivetrain.arcadeDrive(-gamepad1.left_stick_y, gamepad1.right_stick_x);
drivetrain.updateMaxVelocity();
```
 
The handwritten Java below is 85 lines with comments. The Clank version above is 21 lines and behaves the same way.
 
```java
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
| `crservo name : "ConfigName"` | A continuous rotation servo |
| `const NAME : 0.5` | A fixed number |
| `name : value` | Creates a number variable. Directly under `subsystem`, it is remembered between calls. Inside a function, it starts over each call |
| `name += 1` | Changes a variable. Also `-=`, `*=` and `/=` |
| `on init:` | Runs once when the subsystem is created. Put it after your hardware lines |
| `func name(a, b -> Button, pad -> Gamepad):` | A function. Inputs are numbers unless marked |
| `func name() -> Number:` | A function that returns a value (`Number` or `Button`) with `return` |
| `if condition:` / `else if condition:` / `else:` | Runs the first block whose condition is true, or the `else` block if none are. Combine conditions with `and` or `or`, and reverse one with `not` |
| `motor.mode = to_position` | Sets the motor mode: `using_encoder`, `without_encoder`, `to_position` or `reset_encoder` |
| `motor.target = 500` | Sets the target for `to_position`. Set it before the mode |
| `motor.position` | Reads the encoder position |
| `motor.power` | Reads a motor's or `crservo`'s current power |
| `track maxVelocity of all motors` | Adds methods for current and highest motor speed |
| `limit power together` | Scales all motor powers down equally if any would go over 1. For example, 1.5 left and 0.5 right becomes 1.0 left and 0.33 right, keeping the 3:1 ratio |
| `true`, `false`, `-> Boolean`, `-> Integer` | True/false and whole number values |
| `a if condition else b` | Picks one of two values |
| `servo name : "Config" reversed` | Reverses a servo or `crservo`. Motors also accept `float` |
| `motor.velocity`, `motor.busy` | Sets or reads velocity, or checks if the motor is still moving |
| `timer name`, `name.reset()`, `name.seconds` | A timer |
| `abs`, `min`, `max` | Basic math |
| `java:` | A block of plain Java, copied into the output |
| `# text` | A comment |
 
Indent blocks with 4 spaces. Math supports `+ - * /` and parentheses. Comparisons are `< > <= >= == !=`.
 
For `track`, call `updateMaxVelocity()` in your OpMode loop. Speeds are in encoder ticks per second.
 
## The `java:` block
 
When Clank can't do something, you can write it in Java:
 
```
subsystem Claw:
    servo claw : "claw"
 
    java:
        private boolean open = false;
 
    func toggle():
        java:
            open = !open;
            claw.setPosition(open ? 1.0 : 0.0);
```
 
A `java:` block can go inside a subsystem, a function or `on init`. Any `import` lines in it are moved to the top of the Java file.
 
Keep these limits in mind:
 
- Clank does not check the Java. Mistakes show up when you build in Android Studio.
- Clank code can't use variables or methods that you create in Java. Use them from another `java:` block.
- With `limit power together`, calling `setPower` in Java skips the limit, and returning early from Java skips sending the new powers.
- Java code that uses a `private` helper added by Clank, such as `applyPowers`, depends on the matching Clank line staying in the file.
 
## Errors
 
Clank points to the line with the problem:
 
```
Syntax error on line 3:
    func f()
This line needs a : at the end.
```
 
## How it works
 
`clank.py` uses [Lark](https://github.com/lark-parser/lark) to parse Clank into a tree, then walks that tree and writes Java. `remake.py` uses `javalang` to read Java and writes Clank.
 
## Limitations
 
- Without a `java:` block, there are no sensors, loops, timers, lists, true/false variables, text variables, math helpers such as `abs`, velocity control or PIDF, servo direction, or float zero power behavior.
- Clank is made for FTC subsystems, not general programming.
 
## Testing
 
Early versions built in Android Studio and ran in the [virtual_robot](https://github.com/Beta8397/virtual_robot) simulator. Not every feature has been tested there, and nothing has been tested on a physical robot.
 
## AI assistance
 
I used Claude (by Anthropic) to help program the language, and Claude wrote code in `clank.py` and `remake.py`. Most ideation of features was done by me.
