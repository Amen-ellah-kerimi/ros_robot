// v1_serial_mic_check — step 1 of the Arduino integration ladder.
//
// ONE job only: prove the Pi <-> Nano serial link works, in both
// directions, before any motor/IMU/sonar code is involved.
//
//   Pi -> Nano : "MIC_CHECK\n"        (scripts/test_arduino_mic_check.py)
//   Nano -> Pi : "MIC_CHECK received count=<n>"   (n increases per check,
//                so a stale/buffered line cannot fake a pass)
//   Nano -> Pi : "READY,MIC_CHECK_V1" (once at boot, see below)
//
// Deliberately NOT in this version:
//  - No motor pins are touched and no MPU6050/HC-SR04 init runs, so
//    flashing this sketch cannot move the robot, and there is no
//    ~4 s "keep still" calibration window to wait through.
//  - That is the point of v1: if this fails, the problem is baud rate,
//    port, cable or newline framing — nothing else.
//
// Baud: 9600 on BOTH ends. This matches the Pi app
// (ROBOT_ARDUINO_BAUD, config.py) and the integrated firmware in
// firmware/v2_integrated_robot/v2_integrated_robot.ino. 9600 is the
// prototype's baud and the rate verified on this robot's FTDI Nano
// clone (115200 was tested on the Pi and never decoded cleanly).
//
// Boot/reset note: opening the USB serial port from the Pi resets the
// Nano, so anything sent in the first moment is lost. The Pi tester
// therefore waits for the READY line above before sending MIC_CHECK.
//
// Manual test (no Pi needed): open the Arduino Serial Monitor at
// 9600 baud with line ending "New Line", type MIC_CHECK, and watch
// for "MIC_CHECK received ..." plus the onboard LED blinking.
// Typing "mic check" or "PING" also works.
//
// Board: Arduino Nano (ATmega328P). Folder name must match this file
// name for arduino-cli; opening the .ino in the Arduino IDE is fine.

const int BAUD = 9600;
const byte LED_PIN = 13;  // onboard LED, blinks on each received check

char lineBuf[48];
byte lineLen = 0;
bool lineOverflow = false;

unsigned long replyCount = 0;
unsigned long ledOffAt = 0;
bool ledOn = false;

void handleLine(char *s) {
  // Trim leading/trailing spaces, lower-case, turn spaces into '_'
  // so "MIC_CHECK", "mic check" and "Mic Check" all match.
  while (*s == ' ') s++;
  char *end = s + strlen(s);
  while (end > s && *(end - 1) == ' ') *(--end) = '\0';
  for (char *p = s; *p; p++) {
    if (*p >= 'A' && *p <= 'Z') *p += 32;
    else if (*p == ' ') *p = '_';
  }
  if (s[0] == '\0') return;  // empty line (e.g. Serial Monitor): ignore

  if (strcmp(s, "mic_check") == 0 || strcmp(s, "ping") == 0) {
    replyCount++;
    Serial.print(F("MIC_CHECK received count="));
    Serial.println(replyCount);
    digitalWrite(LED_PIN, HIGH);
    ledOn = true;
    ledOffAt = millis() + 200;
    return;
  }
  Serial.println(F("ERR,unknown_command"));
}

void readSerialLines() {
  while (Serial.available() > 0) {
    char c = (char)Serial.read();
    if (c == '\n') {
      if (lineOverflow) {
        Serial.println(F("ERR,line_too_long"));
      } else if (lineLen > 0) {
        lineBuf[lineLen] = '\0';
        handleLine(lineBuf);
      }
      lineLen = 0;
      lineOverflow = false;
    } else if (c == '\r') {
      // ignored: tolerate CRLF senders
    } else if (!lineOverflow) {
      if (lineLen < sizeof(lineBuf) - 1) lineBuf[lineLen++] = c;
      else lineOverflow = true;
    }
  }
}

void setup() {
  pinMode(LED_PIN, OUTPUT);
  digitalWrite(LED_PIN, LOW);
  Serial.begin(BAUD);
  Serial.println(F("READY,MIC_CHECK_V1"));
  Serial.println(F("v1 mic-check ready: send MIC_CHECK"));
}

void loop() {
  readSerialLines();
  if (ledOn && millis() >= ledOffAt) {
    digitalWrite(LED_PIN, LOW);
    ledOn = false;
  }
}
