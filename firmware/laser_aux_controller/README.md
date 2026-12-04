# ESP32 Laser Auxiliary Controller

Arduino firmware for the ESP32 that drives the laser module's card-handling
servos and extraction fan over a single line-based USB serial interface.
The host side of this interface is the Python package
[`laser_auxiliary_control`](../../laser_auxiliary_control/).

## Hardware configuration

Pin assignments and polarities are defined in
[`hardware_config.h`](hardware_config.h):

| Definition | Value | Meaning |
| --- | --- | --- |
| `LASER_HEIGHT_SERVO_PIN` | GPIO 13 | Height servo (raises and lowers the card actuator) |
| `LASER_PUSH_SERVO_PIN` | GPIO 12 | Push servo (moves the card in and out) |
| `LASER_FAN_OUTPUT_PIN` | GPIO 14 | Control signal for the extraction fan driver |
| `LASER_HEIGHT_SERVO_INVERTED` | `true` | Height servo direction is mirrored (`270 - angle`) |
| `LASER_FAN_ACTIVE_HIGH` | `true` | A high level switches the fan on |

These values match the installed module. If the wiring changes, update
`hardware_config.h` before flashing.

The fan must never be powered directly from an ESP32 GPIO. The output pin only
drives the installed, properly rated driver, relay, or MOSFET stage.

## Build and flash

Requirements: the ESP32 Arduino core and the
[ESP32Servo](https://github.com/madhephaestus/ESP32Servo) library.

```bash
arduino-cli compile --fqbn esp32:esp32:esp32 .
arduino-cli upload  --fqbn esp32:esp32:esp32 --port /dev/ttyUSB1 .
```

Replace `/dev/ttyUSB1` with the port of the ESP32. On the deployed system,
prefer the stable `/dev/serial/by-id/...` path.

## Serial protocol

115200 baud, one ASCII command per line, terminated by `\n` (`\r` is ignored).
Commands longer than 64 characters are rejected.

| Command | Successful response | Notes |
| --- | --- | --- |
| `PING` | `OK PONG` | Connection check |
| `STATUS` | `OK STATUS HEIGHT=<a> PUSH=<a> FAN=<0\|1>` | Last commanded values |
| `HEIGHT <0-270>` | `OK HEIGHT <a>` | Height servo angle |
| `PUSH <0-270>` | `OK PUSH <a>` | Push servo angle |
| `FAN <0\|1>` | `OK FAN <0\|1>` | Extraction fan off/on |

Error responses are `ERR UNKNOWN_COMMAND`, `ERR INVALID_VALUE`,
`ERR ANGLE_RANGE`, `ERR FAN_RANGE`, and `ERR COMMAND_TOO_LONG`.

Servo angles use a virtual range of 0 to 270 degrees, which the firmware
maps to the servo library's 0 to 180 degrees.

## Start-up behaviour

On reset the firmware switches the fan off, moves the height servo to 230 and
the push servo to 0, and then prints `READY`. Make sure the card path is clear
before powering the controller, because both servos move immediately.
