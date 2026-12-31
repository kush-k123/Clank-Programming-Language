package org.firstinspires.ftc.teamcode.subsystems;

import com.qualcomm.robotcore.hardware.HardwareMap;
import com.qualcomm.robotcore.hardware.DcMotorEx;
import com.qualcomm.robotcore.hardware.Servo;

public class Drivetrain {
    private DcMotorEx frontLeft;
    private DcMotorEx backLeft;
    private DcMotorEx frontRight;
    private DcMotorEx backRight;
    private double maxVelocity = 0;

    public Drivetrain(HardwareMap hardwareMap) {
        frontLeft = hardwareMap.get(DcMotorEx.class, "FrontLeftMotor");
        frontLeft.setDirection(DcMotorEx.Direction.REVERSE);
        frontLeft.setZeroPowerBehavior(DcMotorEx.ZeroPowerBehavior.BRAKE);
        backLeft = hardwareMap.get(DcMotorEx.class, "BackLeftMotor");
        backLeft.setDirection(DcMotorEx.Direction.REVERSE);
        backLeft.setZeroPowerBehavior(DcMotorEx.ZeroPowerBehavior.BRAKE);
        frontRight = hardwareMap.get(DcMotorEx.class, "FrontRightMotor");
        frontRight.setZeroPowerBehavior(DcMotorEx.ZeroPowerBehavior.BRAKE);
        backRight = hardwareMap.get(DcMotorEx.class, "BackRightMotor");
        backRight.setZeroPowerBehavior(DcMotorEx.ZeroPowerBehavior.BRAKE);
    }

    public void omniDrive(double fl, double bl, double fr, double br) {
        frontLeft.setPower(fl);
        backLeft.setPower(bl);
        frontRight.setPower(fr);
        backRight.setPower(br);
    }

    public void arcadeDrive(double forward, double turn) {
        double left = forward + turn;
        double right = forward - turn;
        omniDrive(left, left, right, right);
    }

    public void stop() {
        omniDrive(0, 0, 0, 0);
    }

    public double getCurrentVelocity() {
        double fastest = 0;
        fastest = Math.max(fastest, Math.abs(frontLeft.getVelocity()));
        fastest = Math.max(fastest, Math.abs(backLeft.getVelocity()));
        fastest = Math.max(fastest, Math.abs(frontRight.getVelocity()));
        fastest = Math.max(fastest, Math.abs(backRight.getVelocity()));
        return fastest;
    }

    public void updateMaxVelocity() {
        maxVelocity = Math.max(maxVelocity, getCurrentVelocity());
    }

    public double getMaxVelocity() {
        return maxVelocity;
    }
}
