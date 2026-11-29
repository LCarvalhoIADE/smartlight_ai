// PIR, luz, corrente e LED.
#pragma once

#if SENSOR_LUZ == 0 || USAR_OLED || USAR_INA219
#include <Wire.h>
#endif
#if SENSOR_LUZ == 0
#include <BH1750.h>
BH1750 sensorLuz;
#endif

int nivelBrilho(int luz) {
  if (luz > ANA_APAGA) return 0;
  if (luz > ANA_40) return 102;
  if (luz > ANA_70) return 178;
  return 255;
}
int nivelBrilhoLux(float lux) {
  if (lux > LUX_APAGA) return 0;
  if (lux > LUX_40) return 102;
  if (lux > LUX_70) return 178;
  return 255;
}

#if USAR_INA219
const uint8_t INA_ADDR = 0x40;
bool inaOk = false;

bool inaEscrever(uint8_t reg, uint16_t v) {
  Wire.beginTransmission(INA_ADDR);
  Wire.write(reg); Wire.write(v >> 8); Wire.write(v & 0xFF);
  return Wire.endTransmission() == 0;
}
bool inaLer(uint8_t reg, int16_t &v) {
  Wire.beginTransmission(INA_ADDR);
  Wire.write(reg);
  if (Wire.endTransmission(false) != 0) return false;
  if (Wire.requestFrom(INA_ADDR, (uint8_t)2) != 2) return false;
  v = (int16_t)((Wire.read() << 8) | Wire.read());
  return true;
}
void iniciarINA() {
  inaOk = inaEscrever(0x00, 0x07FF);
  Serial.println(inaOk ? "INA219 encontrado" : "INA219 não responde");
}
// Corrente em décimas de mA, -1 se falhar.
int16_t lerCorrente() {
  int16_t raw;
  if (!inaOk || !inaLer(0x01, raw)) return -1;
  return raw < 0 ? 0 : raw;
}
#endif

void lerLuz(int &raw, int &brilho255) {
#if SENSOR_LUZ == 0
  float lux = sensorLuz.readLightLevel();
  raw = (int)lux; brilho255 = nivelBrilhoLux(lux);
#elif SENSOR_LUZ == 1
  raw = digitalRead(luzDigPin) == HIGH ? 1 : 0;
  brilho255 = raw ? 255 : 0;
#elif SENSOR_LUZ == 3
  raw = analogRead(potPin); brilho255 = nivelBrilho(raw);
#else
  raw = -1; brilho255 = 255;
#endif
}

// Escreve o brilho (0 a 255). Com LED_INVERTIDO o PWM é invertido, porque o LED acende com o GPIO a LOW.
void escreverLed(int pino, int brilho) {
  ledcWrite(pino, LED_INVERTIDO ? 255 - brilho : brilho);
}

void iniciarSensores() {
  pinMode(pirPin, INPUT);
  pinMode(pirPin2, INPUT);
  pinMode(luzDigPin, INPUT);
  ledcAttach(ledPin, 5000, 8);
  ledcAttach(ledPin2, 5000, 8);
  escreverLed(ledPin, 0);
  escreverLed(ledPin2, 0);
#if USAR_LED_ESTADO
  pinMode(PIN_LED_ESTADO, OUTPUT);
#endif
#if SENSOR_LUZ == 0 || USAR_OLED || USAR_INA219
  Wire.begin(PIN_SDA, PIN_SCL);
#endif
#if USAR_INA219
  iniciarINA();
#endif
#if SENSOR_LUZ == 0
  sensorLuz.begin();
#endif
}

// Duas divisões com PIR, LED e temporizador próprios. A luz ambiente é partilhada.
void regraLuz(int &raw, int &brilho, int &brilho2) {
  if (digitalRead(pirPin) == HIGH) { ultimoMovimento = millis(); temPresenca = true; }
  if (temPresenca && millis() - ultimoMovimento > TIMEOUT_MS) temPresenca = false;
  if (digitalRead(pirPin2) == HIGH) { ultimoMovimento2 = millis(); temPresenca2 = true; }
  if (temPresenca2 && millis() - ultimoMovimento2 > TIMEOUT_MS) temPresenca2 = false;
  int b;
  lerLuz(raw, b);
  brilho = temPresenca ? b : 0;
  brilho2 = temPresenca2 ? b : 0;
  escreverLed(ledPin, brilho);
  escreverLed(ledPin2, brilho2);
  luzAtual = raw;
  brilhoAtual = brilho;
  brilhoAtual2 = brilho2;
}

void ledEstado() {
#if USAR_LED_ESTADO
  digitalWrite(PIN_LED_ESTADO, filaN >= FILA_AVISO && (millis() / 250) % 2 == 0);
#endif
}
