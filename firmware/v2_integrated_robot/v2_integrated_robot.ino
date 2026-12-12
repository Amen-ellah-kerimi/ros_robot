// Integrated robot firmware: Nano (ATmega328P) + L298N + MPU6050 + HC-SR04.
// Based on the standalone prototype (gyro integration, I2C bus recovery,
// non-blocking sonar ISR, calibration), with the Pi in charge of motion.
//
// Pi <-> Arduino protocol (9600 baud, newline terminated, hardware/arduino.py):
// 9600 is verified on this robot's FTDI Nano clone (115200 never decoded there).
//   Pi -> CMD,FORWARD,140 | CMD,BACKWARD,120 | CMD,LEFT,120 | CMD,RIGHT,120
//       | CMD,STOP,0 | PING
//   Arduino -> READY,MPU_OK            (once, after MPU calibration)
//              OK <ACTION> <speed>     (per accepted command)
//              BLOCKED <ACTION> dist=<cm> / ERR ...
//              TEL,dist=<cm>,z=<deg>,blocked=<0|1>,moving=<0|1>  (every 100 ms)
// dist=-1.00 means no valid echo. The Pi treats READY/TEL as "ready to move".
//
// Safety lives HERE, not on the Pi:
//  - Power-on / boot: motors stopped. Nothing moves until a CMD arrives
//    (the prototype's auto-forward behaviour is gone; see STANDALONE_DEMO).
//  - Watchdog: no valid CMD for WATCHDOG_MS while moving -> motors stop.
//    The Pi re-sends an active command at least every 250 ms (heartbeat).
//  - Sonar gate: while the front distance is invalid (no echo) or
//    <= BLOCK_CM, any command with a forward-driving side is refused and a
//    running forward/pivot motion is stopped at once. BACKWARD is always
//    allowed (escape). Forward resumes only after 3 consecutive clear
//    readings (> BLOCK_CM), as in the prototype.
//  - MPU6050 failure: motors stop and the sketch halts on FAULT (I2C
//    recovery is attempted 3x at boot before that).
//
// Wiring (verified in the prototype; LEFT/RIGHT side assignment is assumed):
//   L298N: ENA=9 IN1=8 IN2=7 (side A) | ENB=10 IN3=6 IN4=5 (side B)
//   Forward pattern: IN1/IN3 LOW, IN2/IN4 HIGH (prototype polarity).
//   HC-SR04: TRIG=2 ECHO=3.  MPU6050: I2C on A4(SDA)/A5(SCL), addr 0x68.
// Bench-test LEFT/RIGHT with wheels up first: if pivots are swapped, swap
// the IN1/IN2 and IN3/IN4 pairs in drive() (or swap the pairs physically).
#include <Wire.h>

// Set to 1 only for a no-Pi bench test: robot drives itself forward at
// DEMO_SPEED whenever the path is clear (prototype behaviour), serial
// commands are then not meaningful. Default 0 = Pi-controlled.
#define STANDALONE_DEMO 0

const byte MPU = 0x68, ENA = 9, IN1 = 8, IN2 = 7, ENB = 10, IN3 = 6, IN4 = 5;
const byte TRIG = 2, ECHO = 3;
const int BAUD = 9600;
const unsigned long WATCHDOG_MS = 600;
const float BLOCK_CM = 13.0f;      // front obstacle threshold (prototype)
const byte DEMO_SPEED = 150;       // prototype forward speed

float angleZ = 0, offsetZ = 0;
unsigned long precedent;

bool moving = false;
int curLeftDir = 0, curRightDir = 0;   // +1 forward, -1 reverse, 0 stopped
unsigned long lastCmdMs = 0;

float cm = -1;                          // last valid distance, -1 = none
bool distValid = false;
byte libres = 0;                        // consecutive clear readings (max 3)

// D3 captures both ECHO edges without blocking the gyroscope.
volatile unsigned long front = 0, largeur = 0;
volatile byte phase = 0;
void echoISR();

void arret() {
  analogWrite(ENA, 0);
  analogWrite(ENB, 0);
}

void stopRobot() {
  analogWrite(ENA, 0);
  analogWrite(ENB, 0);
  digitalWrite(IN1, LOW);
  digitalWrite(IN2, LOW);
  digitalWrite(IN3, LOW);
  digitalWrite(IN4, LOW);
  moving = false;
  curLeftDir = 0;
  curRightDir = 0;
}

// Side dirs: +1 forward, -1 reverse, 0 stopped. Forward polarity matches
// the prototype: IN1/IN3 LOW, IN2/IN4 HIGH.
void drive(int leftDir, int rightDir, int speed) {
  digitalWrite(IN1, leftDir == 0 ? LOW : (leftDir < 0 ? HIGH : LOW));
  digitalWrite(IN2, leftDir > 0 ? HIGH : LOW);
  digitalWrite(IN3, rightDir == 0 ? LOW : (rightDir < 0 ? HIGH : LOW));
  digitalWrite(IN4, rightDir > 0 ? HIGH : LOW);
  analogWrite(ENA, leftDir == 0 ? 0 : speed);
  analogWrite(ENB, rightDir == 0 ? 0 : speed);
  curLeftDir = leftDir;
  curRightDir = rightDir;
  moving = (leftDir != 0 || rightDir != 0) && speed > 0;
}

bool forwardClear() {
  return distValid && cm > BLOCK_CM && libres >= 3;
}

// Backward is always allowed (escape from the obstacle); anything with a
// forward-driving side needs a valid, clear front reading.
bool canDrive(int leftDir, int rightDir) {
  if (leftDir <= 0 && rightDir <= 0) return true;
  return forwardClear();
}

void fatal(const char *code) {
  stopRobot();
  Serial.print(F("FAULT,"));
  Serial.println(code);
  Serial.print(F("SDA=")); Serial.print(digitalRead(A4));
  Serial.print(F(" SCL=")); Serial.println(digitalRead(A5));
  while (true) delay(100);
}

byte ecrire(byte reg, byte valeur) {
  Wire.beginTransmission(MPU);
  Wire.write(reg); Wire.write(valeur);
  return Wire.endTransmission();
}

int16_t lireZ() {
  Wire.beginTransmission(MPU);
  Wire.write(0x47);
  if (Wire.endTransmission(false) != 0) fatal("gyro_addr");
  if (Wire.requestFrom((int)MPU, 2) != 2) fatal("gyro_read");
  uint16_t h = Wire.read();
  return (int16_t)((h << 8) | Wire.read());
}

void mesurer() {
  int16_t z = lireZ();
  unsigned long t = micros();
  float dt = (t - precedent) * 1e-6f;
  precedent = t;
  float v = (z - offsetZ) / 65.5f;   // deg/s, +/-500 dps range (0x1B = 0x08)
  if (v >= 0.5f || v <= -0.5f) angleZ += v * dt;  // deadband as prototype
}

// I2C lines are released or pulled LOW, never forced HIGH.
void bas(byte p) {
  digitalWrite(p, LOW);
  pinMode(p, OUTPUT);
}

bool attendreHorloge() {
  unsigned long t = micros();
  while (!digitalRead(A5)) {
    if (micros() - t >= 10000UL) return false;
  }
  delayMicroseconds(10);
  return true;
}

void recupererBus() {
  Wire.end();
  pinMode(A4, INPUT);
  pinMode(A5, INPUT);
  delay(2);
  if (!attendreHorloge()) return;
  if (digitalRead(A4)) return;
  Serial.println(F("BUS_RECOVER"));
  for (byte i = 0; i < 9 && !digitalRead(A4); i++) {
    bas(A5);
    delayMicroseconds(10);
    pinMode(A5, INPUT);
    if (!attendreHorloge()) return;
  }
  bas(A5);
  delayMicroseconds(10);
  bas(A4);
  delayMicroseconds(10);
  pinMode(A5, INPUT);
  attendreHorloge();
  pinMode(A4, INPUT);
  delay(2);
}

void initialiserMPU() {
  Serial.println(F("BOOT,MPU_INIT"));
  delay(1000);
  for (byte essai = 1; essai <= 3; essai++) {
    Wire.begin();
    Wire.setClock(100000);
    Wire.setWireTimeout(25000UL, true);
    delay(100);
    Serial.print(F("MPU_TRY,")); Serial.print(essai);
    Serial.print(F(" SDA=")); Serial.print(digitalRead(A4));
    Serial.print(F(" SCL=")); Serial.println(digitalRead(A5));
    byte code = ecrire(0x6B, 0);
    if (!code) {
      delay(100);
      code = ecrire(0x1B, 0x08);
      if (!code) return;
    }
    Serial.print(F("MPU_ERR,")); Serial.println(code);
    if (essai < 3) recupererBus();
  }
  fatal("mpu_init");
}

void distanceInvalid() {
  cm = -1;
  distValid = false;
  libres = 0;
  if (curLeftDir > 0 || curRightDir > 0) stopRobot();
}

void distanceRecue(float d) {
  if (d < 2 || d > 400) { distanceInvalid(); return; }
  cm = d;
  distValid = true;
  if (d <= BLOCK_CM) {
    libres = 0;
    if (curLeftDir > 0 || curRightDir > 0) stopRobot();
    return;
  }
  if (libres < 3) libres++;
}

// --- Serial command parser: fixed buffer, no String churn on 2 KB RAM. ---
char lineBuf[48];
byte lineLen = 0;
bool lineOverflow = false;

int clampSpeed(int s) { return s < 0 ? 0 : (s > 255 ? 255 : s); }

void handleLine(char *s) {
  if (strcmp(s, "PING") == 0) {
    Serial.println(F("READY,MPU_OK"));
    return;
  }
  if (strncmp(s, "CMD,", 4) != 0) { Serial.println(F("ERR expected CMD,<ACTION>,<speed>")); return; }
  char *c1 = strchr(s + 4, ',');
  if (!c1) { Serial.println(F("ERR bad format")); return; }
  char action[12];
  size_t n = (size_t)(c1 - (s + 4));
  if (n == 0 || n >= sizeof(action)) { Serial.println(F("ERR bad action")); return; }
  memcpy(action, s + 4, n);
  action[n] = '\0';
  int speed = clampSpeed(atoi(c1 + 1));

  int leftDir = 0, rightDir = 0;
  if (strcmp(action, "FORWARD") == 0)       { leftDir = 1;  rightDir = 1; }
  else if (strcmp(action, "BACKWARD") == 0) { leftDir = -1; rightDir = -1; }
  else if (strcmp(action, "LEFT") == 0)     { leftDir = -1; rightDir = 1; }
  else if (strcmp(action, "RIGHT") == 0)    { leftDir = 1;  rightDir = -1; }
  else if (strcmp(action, "STOP") == 0)     { }
  else { Serial.println(F("ERR unknown action")); return; }

  lastCmdMs = millis();  // valid command: feed the watchdog
  if (strcmp(action, "STOP") == 0) {
    stopRobot();
    speed = 0;
  } else if (!canDrive(leftDir, rightDir)) {
    stopRobot();
    Serial.print(F("BLOCKED "));
    Serial.print(action);
    Serial.print(F(" dist="));
    Serial.println(cm, 2);
    return;
  } else {
    drive(leftDir, rightDir, speed);
  }
  Serial.print(F("OK "));
  Serial.print(action);
  Serial.print(F(" "));
  Serial.println(speed);
}

void readSerialCommands() {
  while (Serial.available() > 0) {
    char c = (char)Serial.read();
    if (c == '\n') {
      if (!lineOverflow && lineLen > 0) {
        lineBuf[lineLen] = '\0';
        handleLine(lineBuf);
      } else if (lineOverflow) {
        Serial.println(F("ERR line too long"));
      }
      lineLen = 0;
      lineOverflow = false;
    } else if (c == '\r') {
      // ignored
    } else if (!lineOverflow) {
      if (lineLen < sizeof(lineBuf) - 1) lineBuf[lineLen++] = c;
      else lineOverflow = true;
    }
  }
}

void setup() {
  Serial.begin(BAUD);
  for (byte i = 5; i <= 10; i++) pinMode(i, OUTPUT);
  arret();
  pinMode(TRIG, OUTPUT); digitalWrite(TRIG, LOW);
  pinMode(ECHO, INPUT);
  initialiserMPU();
  Serial.println(F("CALIBRATING keep still"));
  delay(500);
  long somme = 0;
  for (int i = 0; i < 500; i++) { somme += lireZ(); delay(5); }
  offsetZ = somme / 500.0f;
  attachInterrupt(digitalPinToInterrupt(ECHO), echoISR, CHANGE);
  precedent = micros();
  lastCmdMs = millis();
  Serial.println(F("READY,MPU_OK"));
}

void echoISR() {
  unsigned long t = micros();
  if (digitalRead(ECHO)) {
    if (phase == 1) { front = t; phase = 2; }
  } else if (phase == 2) {
    largeur = t - front;
    phase = 3;
  }
}

unsigned long tir = 0, dernierLog = 0;
bool attenteEcho = false, premier = true;

void sonar() {
  if (attenteEcho) {
    unsigned long duree = 0;
    bool expire = micros() - tir >= 30000UL;
    noInterrupts();
    bool fini = phase == 3;
    if (fini) duree = largeur;
    if (fini || expire) phase = 0;
    interrupts();
    if (fini) {
      attenteEcho = false;
      distanceRecue(duree * 0.01715f);
    } else if (expire) {
      attenteEcho = false;
      distanceInvalid();
    }
  }
  if (!attenteEcho && (premier || micros() - tir >= 75000UL)) {
    premier = false;
    tir = micros();
    attenteEcho = true;
    phase = 1;
    digitalWrite(TRIG, HIGH);
    delayMicroseconds(10);
    digitalWrite(TRIG, LOW);
  }
}

void telemetry() {
  Serial.print(F("TEL,dist="));
  Serial.print(cm, 2);
  Serial.print(F(",z="));
  Serial.print(angleZ, 1);
  Serial.print(F(",blocked="));
  Serial.print((distValid && cm <= BLOCK_CM) ? 1 : 0);
  Serial.print(F(",moving="));
  Serial.println(moving ? 1 : 0);
}

void loop() {
  mesurer();
  sonar();
  readSerialCommands();
#if STANDALONE_DEMO
  if (forwardClear() && !moving) { drive(1, 1, DEMO_SPEED); lastCmdMs = millis(); }
#else
  if (moving && millis() - lastCmdMs > WATCHDOG_MS) stopRobot();  // comms lost -> stop
#endif
  if (millis() - dernierLog >= 100) {
    dernierLog = millis();
    telemetry();
  }
  delay(3);
}
