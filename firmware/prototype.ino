// Nano ATmega328P, Arduino AVR Boards avec Wire.setWireTimeout
#include <Wire.h>
const byte MPU=0x68, ENA=9, IN1=8, IN2=7, ENB=10, IN3=6, IN4=5;
const byte TRIG=2, ECHO=3;
float angleZ=0, offsetZ=0;
unsigned long precedent;


void arret(){
  analogWrite(ENA,0);
  analogWrite(ENB,0);
}
void moteur(bool a, bool b, byte pwm){
  digitalWrite(IN1,a); digitalWrite(IN2,!a);
  digitalWrite(IN3,b); digitalWrite(IN4,!b);
  analogWrite(ENA,pwm); analogWrite(ENB,pwm);
}
void erreur(const char *message){
  arret();
  Serial.println(message);
  Serial.print("SDA="); Serial.print(digitalRead(A4));
  Serial.print(" SCL="); Serial.println(digitalRead(A5));
  while(true) delay(100);
}
byte ecrire(byte reg,byte valeur){
  Wire.beginTransmission(MPU);
  Wire.write(reg); Wire.write(valeur);
  return Wire.endTransmission();
}
int16_t lireZ(){
  Wire.beginTransmission(MPU);
  Wire.write(0x47);
  if(Wire.endTransmission(false)!=0) erreur("Erreur adresse gyro");
  if(Wire.requestFrom((int)MPU,2)!=2) erreur("Erreur lecture gyro");
  uint16_t h=Wire.read();
  return (int16_t)((h<<8)|Wire.read());
}
void mesurer(){
  int16_t z=lireZ();
  unsigned long t=micros();
  float dt=(t-precedent)*1e-6f;
  precedent=t;
  float v=(z-offsetZ)/65.5f;
  if(abs(v)>=0.5f) angleZ+=v*dt;
}
// Les lignes sont relachees ou tirees a LOW, jamais forcees a HIGH.
void bas(byte p){
  digitalWrite(p,LOW);
  pinMode(p,OUTPUT);
}
bool attendreHorloge(){
  unsigned long t=micros();
  while(!digitalRead(A5)){
    if(micros()-t>=10000UL) return false;
  }
  delayMicroseconds(10);
  return true;
}
void recupererBus(){
  Wire.end();
  pinMode(A4,INPUT);
  pinMode(A5,INPUT);
  delay(2);
  if(!attendreHorloge()) return;
  if(digitalRead(A4)) return;
  Serial.println(F("Recuperation SDA"));
  for(byte i=0;i<9 && !digitalRead(A4);i++){
    bas(A5);
    delayMicroseconds(10);
    pinMode(A5,INPUT);
    if(!attendreHorloge()) return;
  }
  // Generer STOP
  bas(A5);
  delayMicroseconds(10);
  bas(A4);
  delayMicroseconds(10);
  pinMode(A5,INPUT);
  attendreHorloge();
  pinMode(A4,INPUT);
  delay(2);
}
void initialiserMPU(){
  Serial.println(F("Stop13 - initialisation MPU6050"));
  delay(1000);
  for(byte essai=1;essai<=3;essai++){
    Wire.begin();
    Wire.setClock(100000);
    Wire.setWireTimeout(25000UL,true);
    delay(100);
    Serial.print(F("Essai ")); Serial.print(essai);
    Serial.print(F(" SDA=")); Serial.print(digitalRead(A4));
    Serial.print(F(" SCL=")); Serial.println(digitalRead(A5));
    byte code=ecrire(0x6B,0);
    if(!code){
      delay(100);
      code=ecrire(0x1B,0x08);
      if(!code) return;
    }
    Serial.print(F("Erreur I2C code ")); Serial.println(code);
    if(essai<3) recupererBus();
  }
  erreur("Echec MPU - moteurs arretes");
}
void echoISR();
void setup(){
  Serial.begin(9600);
  for(byte i=5;i<=10;i++) pinMode(i,OUTPUT);
  arret();
  pinMode(TRIG,OUTPUT); digitalWrite(TRIG,LOW);
  pinMode(ECHO,INPUT);
  initialiserMPU();
  Serial.println("MPU OK - garder immobile");
  delay(500);
  long somme=0;
  for(int i=0;i<500;i++){ somme+=lireZ(); delay(5); }
  offsetZ=somme/500.0f;
  Serial.println("Calibration terminee");
  attachInterrupt(digitalPinToInterrupt(ECHO),echoISR,CHANGE);
  precedent=micros();
}

// D3 capture les deux fronts de ECHO sans bloquer le gyroscope.
volatile unsigned long front=0, largeur=0;
volatile byte phase=0;
void echoISR(){
  unsigned long t=micros();
  if(digitalRead(ECHO)){
    if(phase==1){ front=t; phase=2; }
  } else if(phase==2){
    largeur=t-front;
    phase=3;
  }
}

unsigned long tir=0, dernierLog=0;
bool attenteEcho=false, premier=true, avance=false;
float cm=-1;
byte libres=0;

void distanceRecue(float d){
  cm=(d>=2 && d<=400)?d:-1;
  if(cm<=13){
    arret();
    avance=false;
    libres=0;
    return;
  }
  // Trois mesures libres consecutives avant de repartir.
  if(libres<3) libres++;
  if(libres==3 && !avance){
    moteur(LOW,LOW,150);
    avance=true;
  }
}

void sonar(){
  if(attenteEcho){
    unsigned long duree=0;
    bool expire=micros()-tir>=30000UL;
    noInterrupts();
    bool fini=phase==3;
    if(fini) duree=largeur;
    if(fini || expire) phase=0;
    interrupts();
    if(fini || expire){
      attenteEcho=false;
      distanceRecue(duree*0.01715f);
    }
  }
  if(!attenteEcho && (premier || micros()-tir>=75000UL)){
    premier=false;
    tir=micros();
    attenteEcho=true;
    phase=1;
    digitalWrite(TRIG,HIGH);
    delayMicroseconds(10);
    digitalWrite(TRIG,LOW);
  }
}

void loop(){
  mesurer();
  sonar();
  if(millis()-dernierLog>=100){
    dernierLog=millis();
    Serial.print(F("Distance: "));
    if(cm<0) Serial.print(F("N/D"));
    else { Serial.print(cm,2); Serial.print(F(" cm")); }
    Serial.print(F(" | Z: ")); Serial.print(angleZ,1);
    Serial.println(avance?" deg | AVANCER":" deg | STOP");
  }
  delay(3);
}
