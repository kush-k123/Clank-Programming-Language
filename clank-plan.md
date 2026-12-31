## Examples and Rules for Clank Programming Language

## Drivetrain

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

## Intake

```
subsystem Intake:
    # placeholders, tune while testing
    const DOWN_POSITION : 1.0
    const UP_POSITION : 0.5    

    servo intakeServo : "intakeServo"
    motor intakeMotor : "intakeMotor" brake

    on init:
        intakeServo = DOWN_POSITION

    func update(stickY, button dpLeft, button dpRight):
        intakeMotor = -stickY

        if dpLeft:
            intakeServo = DOWN_POSITION
        if dpRight:
            intakeServo = UP_POSITION
```

## Rules

- `:` declares something new, and `=` changes something that already exists. A `:` at the end of a line starts an indented block.
- Setting a motor with `=` sets its power. Setting a servo sets its position.
- Every function uses `func` and parentheses, even with no inputs.
- Inputs are numbers unless marked `button`.
- Motor options go after the name, separated by commas. The default direction is `forward`; write `brake` if you want the motor to brake at zero power.
- `on init:` runs once, when the subsystem is created.
- `track maxVelocity of all motors` generates the three velocity methods. You still call `updateMaxVelocity()` etc in your OpMode loop.
- `#` starts a comment.
- Add a type with ->. It's optional, and the default is a number.
    `count -> Integer : 3
    motorName -> String : "IntakeMotor"
    func update(stickY, dpLeft -> Button):`

- repeat runs a block a set number of times.
    `repeat 3 times:
        flywheel.shoot()`

- while runs a block as long as something is true.
    `while not shooting:
        shooting = false`
