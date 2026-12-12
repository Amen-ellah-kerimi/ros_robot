// Standalone robot Arduino firmware — NEW, separate from any existing sketch.
// DO NOT FLASH BLINDLY: edit the pin constants below for YOUR board + wiring.
//
// Protocol (115200 baud, newline terminated) — matches hardware/arduino.py "csv":
//   CMD,FORWARD,120
//   CMD,BACKWARD,120
//   CMD,LEFT,100      (pivot left:  left side reverse, right side forward)
//   CMD,RIGHT,100     (pivot right: left side forward, right side reverse)
//   CMD,STOP,0
// Speed is PWM 0-255, clamped here. Replies "OK <ACTION> <speed>".
//
// Safety lives HERE, not on the Pi: if no valid command arrives for
// WATCHDOG_MS (600 ms) the motors stop. The Pi re-sends an active motion
// command at least every 250 ms (heartbeat), so a dead Pi/USB link stops
// the robot within ~0.6 s. Power-on state is also STOP.
//
// Hardware assumed: Arduino Uno/Nano-class board + L298N dual H-bridge
// driving the left pair and right pair of a 4-wheel differential robot.
// ESP32: change the pin constants to your ESP32 pins (analogWrite duty
// 0-255 works the same with the Arduino ESP32 core); nothing else changes.
//
// NOTE on existing firmware found on the dev PC: this repo had NO MCU
// firmware (the old hardware package was a stub). The only motor sketch found was
// an ESP32/MQTT sketch (Recepteur.ino in Downloads/"motion robot.zip")
// speaking single chars z/s/q/d/x at 115200 — supported on the Pi side via
// ROBOT_ARDUINO_PROTOCOL=legacy_char. This sketch implements the csv
// protocol instead; pick ONE protocol and flash/match accordingly.
#include <Arduino.h>

// ===== EDIT FOR YOUR WIRING =====
// L298N: left motor IN1/IN2 + ENA(PWM), right motor IN3/IN4 + ENB(PWM)
const int PIN_IN1 = 8;
const int PIN_IN2 = 9;
const int PIN_ENA = 10;
const int PIN_IN3 = 7;
const int PIN_IN4 = 6;
const int PIN_ENB = 5;
// =================================

const long WATCHDOG_MS = 600;
const int BAUD = 115200;

bool moving = false;
unsigned long lastCmdMs = 0;
String line;

void stopRobot() {
  analogWrite(PIN_ENA, 0);
  analogWrite(PIN_ENB, 0);
  digitalWrite(PIN_IN1, LOW);
  digitalWrite(PIN_IN2, LOW);
  digitalWrite(PIN_IN3, LOW);
  digitalWrite(PIN_IN4, LOW);
  moving = false;
}

// side: +1 forward, -1 reverse, 0 stopped. speed: 0-255 PWM.
void drive(int leftDir, int rightDir, int speed) {
  digitalWrite(PIN_IN1, leftDir > 0 ? HIGH : LOW);
  digitalWrite(PIN_IN2, leftDir < 0 ? HIGH : LOW);
  digitalWrite(PIN_IN3, rightDir > 0 ? HIGH : LOW);
  digitalWrite(PIN_IN4, rightDir < 0 ? HIGH : LOW);
  analogWrite(PIN_ENA, leftDir == 0 ? 0 : speed);
  analogWrite(PIN_ENB, rightDir == 0 ? 0 : speed);
  moving = (leftDir != 0 || rightDir != 0) && speed > 0;
}

int clampSpeed(int s) { return s < 0 ? 0 : (s > 255 ? 255 : s); }

void handleLine(String s) {
  s.trim();
  if (s.length() == 0) return;
  // Expect: CMD,<ACTION>,<speed>
  if (!s.startsWith("CMD,")) { Serial.println("ERR expected CMD,<ACTION>,<speed>"); return; }
  int c1 = s.indexOf(',', 4);
  if (c1 < 0) { Serial.println("ERR bad format"); return; }
  String action = s.substring(4, c1);
  int speed = clampSpeed(s.substring(c1 + 1).toInt());
  lastCmdMs = millis();  // only reachable for well-formed CMD lines
  if (action == "FORWARD")        { drive(+1, +1, speed); }
  else if (action == "BACKWARD")  { drive(-1, -1, speed); }
  else if (action == "LEFT")      { drive(-1, +1, speed); }
  else if (action == "RIGHT")     { drive(+1, -1, speed); }
  else if (action == "STOP")      { stopRobot(); speed = 0; }
  else { Serial.println("ERR unknown action"); return; }
  Serial.print("OK ");
  Serial.print(action);
  Serial.print(" ");
  Serial.println(speed);
}

void setup() {
  Serial.begin(BAUD);
  pinMode(PIN_IN1, OUTPUT); pinMode(PIN_IN2, OUTPUT); pinMode(PIN_ENA, OUTPUT);
  pinMode(PIN_IN3, OUTPUT); pinMode(PIN_IN4, OUTPUT); pinMode(PIN_ENB, OUTPUT);
  stopRobot();
  lastCmdMs = millis();
  Serial.println("READY CMD,<ACTION>,<speed> watchdog=600ms");
}

void loop() {
  while (Serial.available() > 0) {
    char c = (char)Serial.read();
    if (c == '\n' || c == '\r') { handleLine(line); line = ""; }
    else if (line.length() < 48) { line += c; }
  }
  if (moving && millis() - lastCmdMs > WATCHDOG_MS) stopRobot();  // comms lost -> stop
}
