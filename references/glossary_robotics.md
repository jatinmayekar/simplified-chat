# Robotics & Hardware Glossary Pack

Load for robotics, actuators, sensors, embedded firmware, ROS, kinematics, or hardware bring-up.

| Avoid / Ambiguous | Approved Term(s) | Locked Meaning |
| :--- | :--- | :--- |
| stop | `E-stop` | Hardware power cut removing actuator energy immediately. |
| stop | `soft stop` | Software-commanded controlled deceleration to zero velocity. |
| arm | `manipulator` | Physical robotic limb or linkage. |
| arm | `enable` | Energize actuators or permit motion commands. |
| frame | `coordinate frame` | Mathematical reference frame / TF transform (`base_link`, `odom`). |
| frame | `chassis` | Mechanical structural body of the robot. |
| frame | `image frame` | Single camera capture or video buffer. |
| reset | `reboot` | Power-cycle or restart an MCU, SBC, or host OS. |
| reset | `zero encoder` | Re-reference a joint or wheel encoder origin. |
| run | `launch` / `energize` | Start a persistent node graph / apply motor power. |
| limit | `soft limit` / `hard stop` | Software bound / physical mechanical end-stop. |
| update | `flash` | Write firmware binary to non-volatile MCU/FPGA memory. |

- **Locked Terms:** `actuator`, `end-effector`, `home position`, `control loop`, `watchdog`, `HIL`, `telemetry`, `CAN bus`, `IMU`, `encoder`, `calibrate`, `home`, `clamp`, `latch`.
- **Units Rule:** Always attach explicit SI units (`Nm`, `rad`, `rad/s`, `m/s`, `ms`, `Hz`, `V`, `A`, `degC`). Never write bare numbers for physical limits.
