package org.firstinspires.ftc.teamcode.subsystems;

import com.qualcomm.robotcore.hardware.HardwareMap;
import com.qualcomm.robotcore.hardware.DcMotorEx;
import com.qualcomm.robotcore.hardware.Servo;

public class Intake {
    private static final double DOWN_POSITION = 1.0;
    private static final double UP_POSITION = 0.5;
    private Servo intakeServo;
    private DcMotorEx intakeMotor;

    public Intake(HardwareMap hardwareMap) {
        intakeServo = hardwareMap.get(Servo.class, "intakeServo");
        intakeMotor = hardwareMap.get(DcMotorEx.class, "intakeMotor");
        intakeMotor.setZeroPowerBehavior(DcMotorEx.ZeroPowerBehavior.BRAKE);
        intakeServo.setPosition(DOWN_POSITION);
    }

    public void update(double stickY, boolean dpLeft, boolean dpRight) {
        intakeMotor.setPower(-stickY);
        if (dpLeft) {
        intakeServo.setPosition(DOWN_POSITION);
        }
        if (dpRight) {
        intakeServo.setPosition(UP_POSITION);
        }
    }
}
