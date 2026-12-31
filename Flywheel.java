package org.firstinspires.ftc.teamcode.subsystems;

import com.qualcomm.robotcore.hardware.DcMotor;
import com.qualcomm.robotcore.hardware.DcMotorEx;
import com.qualcomm.robotcore.hardware.Gamepad;
import com.qualcomm.robotcore.hardware.HardwareMap;

public class FlyWheel {
    private final DcMotorEx motor;

    public FlyWheel(HardwareMap hardwareMap) {
        motor = hardwareMap.get(DcMotorEx.class, "FlywheelMotor");
        motor.setMode(DcMotor.RunMode.RUN_USING_ENCODER);
        motor.setZeroPowerBehavior(DcMotor.ZeroPowerBehavior.BRAKE);
    }

    public void control(Gamepad gamepad) {
        if (gamepad.a) {
            motor.setPower(1.0);      // Full speed
        } else if (gamepad.b) {
            motor.setPower(0.0);      // Stop
        } else if (gamepad.x) {
            motor.setPower(0.5);      // Half speed
        } else if (gamepad.y) {
            motor.setPower(0.25);     // Low speed
        }
    }

    public double getPower() {
        return motor.getPower();
    }
    public void setPower(double power) {motor.setPower(power);}
    public void stop() {motor.setPower(0);}
}
