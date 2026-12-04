#include <Arduino.h>
#include <ESP32Servo.h>

#include "hardware_config.h"

constexpr uint8_t HEIGHT_SERVO_PIN = LASER_HEIGHT_SERVO_PIN;
constexpr uint8_t PUSH_SERVO_PIN = LASER_PUSH_SERVO_PIN;
constexpr uint8_t FAN_OUTPUT_PIN = LASER_FAN_OUTPUT_PIN;
constexpr bool HEIGHT_SERVO_INVERTED = LASER_HEIGHT_SERVO_INVERTED;
constexpr bool FAN_ACTIVE_HIGH = LASER_FAN_ACTIVE_HIGH;

constexpr int SERVO_MIN_PULSE_US = 500;
constexpr int SERVO_MAX_PULSE_US = 2500;
constexpr size_t MAX_COMMAND_LENGTH = 64;

Servo heightServo;
Servo pushServo;

String commandBuffer;
int heightAngle = 230;
int pushAngle = 0;
bool fanOn = false;

void writeFanOutput(bool on) {
  fanOn = on;
  const bool level = FAN_ACTIVE_HIGH ? on : !on;
  digitalWrite(FAN_OUTPUT_PIN, level ? HIGH : LOW);
}

bool parseInteger(const String &text, int &value) {
  if (text.length() == 0) {
    return false;
  }

  for (size_t index = 0; index < text.length(); ++index) {
    if (!isDigit(text.charAt(index)) && !(index == 0 && text.charAt(index) == '-')) {
      return false;
    }
  }

  value = text.toInt();
  return true;
}

bool validAngle(int value) {
  return value >= 0 && value <= 270;
}

void handleCommand(String command) {
  command.trim();

  if (command == "PING") {
    Serial.println("OK PONG");
    return;
  }

  if (command == "STATUS") {
    Serial.printf(
      "OK STATUS HEIGHT=%d PUSH=%d FAN=%d\n",
      heightAngle,
      pushAngle,
      fanOn ? 1 : 0
    );
    return;
  }

  const int separator = command.indexOf(' ');
  if (separator < 0) {
    Serial.println("ERR UNKNOWN_COMMAND");
    return;
  }

  const String name = command.substring(0, separator);
  const String rawValue = command.substring(separator + 1);
  int value = 0;

  if (!parseInteger(rawValue, value)) {
    Serial.println("ERR INVALID_VALUE");
    return;
  }

  if (name == "HEIGHT") {
    if (!validAngle(value)) {
      Serial.println("ERR ANGLE_RANGE");
      return;
    }

    heightAngle = value;
    const int servoAngle = HEIGHT_SERVO_INVERTED ? 270 - value : value;
    heightServo.write(map(servoAngle, 0, 270, 0, 180));
    Serial.printf("OK HEIGHT %d\n", value);
    return;
  }

  if (name == "PUSH") {
    if (!validAngle(value)) {
      Serial.println("ERR ANGLE_RANGE");
      return;
    }

    pushAngle = value;
    pushServo.write(map(value, 0, 270, 0, 180));
    Serial.printf("OK PUSH %d\n", value);
    return;
  }

  if (name == "FAN") {
    if (value != 0 && value != 1) {
      Serial.println("ERR FAN_RANGE");
      return;
    }

    writeFanOutput(value == 1);
    Serial.printf("OK FAN %d\n", value);
    return;
  }

  Serial.println("ERR UNKNOWN_COMMAND");
}

void setup() {
  Serial.begin(115200);
  commandBuffer.reserve(MAX_COMMAND_LENGTH);

  heightServo.attach(
    HEIGHT_SERVO_PIN,
    SERVO_MIN_PULSE_US,
    SERVO_MAX_PULSE_US
  );
  pushServo.attach(
    PUSH_SERVO_PIN,
    SERVO_MIN_PULSE_US,
    SERVO_MAX_PULSE_US
  );

  pinMode(FAN_OUTPUT_PIN, OUTPUT);
  writeFanOutput(false);

  const int initialHeightAngle = HEIGHT_SERVO_INVERTED
    ? 270 - heightAngle
    : heightAngle;
  heightServo.write(map(initialHeightAngle, 0, 270, 0, 180));
  pushServo.write(map(pushAngle, 0, 270, 0, 180));

  Serial.println("READY");
}

void loop() {
  while (Serial.available() > 0) {
    const char character = static_cast<char>(Serial.read());

    if (character == '\n') {
      handleCommand(commandBuffer);
      commandBuffer = "";
      continue;
    }

    if (character == '\r') {
      continue;
    }

    if (commandBuffer.length() >= MAX_COMMAND_LENGTH) {
      commandBuffer = "";
      Serial.println("ERR COMMAND_TOO_LONG");
      continue;
    }

    commandBuffer += character;
  }
}
