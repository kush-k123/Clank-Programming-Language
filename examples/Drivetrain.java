package org.firstinspires.ftc.teamcode.subsystems;

import com.qualcomm.robotcore.hardware.HardwareMap;
import com.qualcomm.robotcore.hardware.DcMotor;
import com.qualcomm.robotcore.hardware.DcMotorEx;
import com.qualcomm.robotcore.hardware.Servo;
import com.qualcomm.robotcore.hardware.CRServo;
import com.qualcomm.robotcore.hardware.Gamepad;

public class Drivetrain {
    private DcMotorEx frontLeft;
    private DcMotorEx backLeft;
    private DcMotorEx frontRight;
    private DcMotorEx backRight;
    private double frontLeftTarget = 0;
    private double backLeftTarget = 0;
    private double frontRightTarget = 0;
    private double backRightTarget = 0;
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

    private void applyPowers() {
        double largest = 1.0;
        largest = Math.max(largest, Math.abs(frontLeftTarget));
        largest = Math.max(largest, Math.abs(backLeftTarget));
        largest = Math.max(largest, Math.abs(frontRightTarget));
        largest = Math.max(largest, Math.abs(backRightTarget));
        frontLeft.setPower(frontLeftTarget / largest);
        backLeft.setPower(backLeftTarget / largest);
        frontRight.setPower(frontRightTarget / largest);
        backRight.setPower(backRightTarget / largest);
    }

    public void omniDrive(double fl, double bl, double fr, double br) {
        frontLeftTarget = fl;
        backLeftTarget = bl;
        frontRightTarget = fr;
        backRightTarget = br;
        applyPowers();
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
