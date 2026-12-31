package examples;

import com.qualcomm.robotcore.hardware.HardwareMap;
import com.qualcomm.robotcore.hardware.DcMotorEx;
import com.qualcomm.robotcore.hardware.Servo;
import com.qualcomm.robotcore.hardware.CRServo;

public class Spinner {
    private CRServo wheel;

    public Spinner(HardwareMap hardwareMap) {
        wheel = hardwareMap.get(CRServo.class, "wheel");
    }

    public void spin(double power) {
        wheel.setPower(power);
    }

    public void stop() {
        wheel.setPower(0);
    }
}
