// Valores por omissão, constantes e variáveis partilhadas.
#pragma once

#include "sdkconfig.h"

#ifndef PUBLICAR
#define PUBLICAR 0
#endif
#ifndef PERFIL
#define PERFIL "padrao"
#endif

#if defined(CONFIG_IDF_TARGET_ESP32S3)
#define CHIP "esp32s3"
#elif defined(CONFIG_IDF_TARGET_ESP32S2)
#define CHIP "esp32s2"
#elif defined(CONFIG_IDF_TARGET_ESP32C3)
#define CHIP "esp32c3"
#else
#define CHIP "esp32"
#endif

#ifndef USAR_OLED
#define USAR_OLED 0
#endif
#ifndef USAR_INA219
#define USAR_INA219 0
#endif
#ifndef USAR_HTTPS
#define USAR_HTTPS 1
#endif
#ifndef FILA_FLASH
#define FILA_FLASH 1
#endif
#ifndef DIVISAO
#define DIVISAO "sala"
#endif

#ifndef DIVISAO2
#define DIVISAO2 "quarto"
#endif

#ifndef PIN_PIR
#define PIN_PIR 27
#endif
#ifndef PIN_PIR2
#define PIN_PIR2 25
#endif
#ifndef PIN_LUZ_DIG
#define PIN_LUZ_DIG 34
#endif
#ifndef PIN_LUZ_ANA
#define PIN_LUZ_ANA 35
#endif
#ifndef PIN_LED
#define PIN_LED 18
#endif
#ifndef PIN_LED2
#define PIN_LED2 19
#endif
// 1 se o LED liga entre 3V3 e o GPIO (acende com o GPIO a LOW), como na maquete
#ifndef LED_INVERTIDO
#define LED_INVERTIDO 1
#endif
#ifndef USAR_LED_ESTADO
#define USAR_LED_ESTADO 1
#endif
#ifndef PIN_LED_ESTADO
#define PIN_LED_ESTADO 2
#endif
#ifndef PIN_SDA
#define PIN_SDA 21
#endif
#ifndef PIN_SCL
#define PIN_SCL 22
#endif

// Limites da regra de luz. Acima de *_APAGA o LED fica apagado. Com menos luz passa por 40%, 70% e 100%.
#ifndef LUX_APAGA
#define LUX_APAGA 300
#endif
#ifndef LUX_40
#define LUX_40 150
#endif
#ifndef LUX_70
#define LUX_70 50
#endif
#ifndef ANA_APAGA
#define ANA_APAGA 3000
#endif
#ifndef ANA_40
#define ANA_40 2000
#endif
#ifndef ANA_70
#define ANA_70 1000
#endif

#ifndef OLED_SH1106
#define OLED_SH1106 0
#endif
#ifndef OLED_SO_PRESENCA
#define OLED_SO_PRESENCA 1
#endif

const int pirPin = PIN_PIR;
const int pirPin2 = PIN_PIR2;
const int luzDigPin = PIN_LUZ_DIG;
const int potPin = PIN_LUZ_ANA;
const int ledPin = PIN_LED;
const int ledPin2 = PIN_LED2;

const unsigned long TIMEOUT_MS = 10000;
const unsigned long LEITURA_MS = 15000;
const unsigned long RECONNECT_MS = 20000;
const unsigned long REENVIO_MS = 15000;
const unsigned long ECRA_MS = 1000;
const unsigned long ENVIO_TIMEOUT_MS = 2000;
const int FILA_AVISO = 3;
const unsigned long CONFIRMA_MS = 300000;
const unsigned long FW_REPETIR_MS = 600000;

struct Leitura {
  uint32_t ts;
  uint32_t seq;
  uint32_t boot;
  int16_t luzRaw;
  uint8_t presenca;    // divisão 1 (sala)
  uint8_t ledPct;
  uint8_t presenca2;   // divisão 2 (quarto)
  uint8_t ledPct2;
  int16_t corrente;   // décimas de mA
};
const int FILA_MAX = 5760;
Leitura* fila = nullptr;
int filaCap = 0, filaIni = 0, filaN = 0;
unsigned long perdidas = 0;
unsigned long rejeitadas = 0;

Preferences prefs;
String cfgSsid, cfgPass, cfgUrl, cfgNo, cfgTok, cfgDiv, cfgDiv2, perfilCompleto;

int fwServidor = 0;
String md5Servidor;
uint32_t fwFalhada = 0, fwAlvo = 0;
bool fwPendente = false;
unsigned long inicioConfirmacao = 0, ultimaTentativaFw = 0;

unsigned long ultimoMovimento = 0, ultimoMovimento2 = 0, ultimaLeitura = 0, ultimaTentativaWifi = 0, ultimaTentativaEnvio = 0;
unsigned long esperaEnvio = 0;
int falhasWifi = 0;
bool temPresenca = false, temPresenca2 = false;
bool ntpIniciado = false;
long bootId = 0;
uint32_t proximoSeq = 0;
int luzAtual = 0, brilhoAtual = 0, brilhoAtual2 = 0;
