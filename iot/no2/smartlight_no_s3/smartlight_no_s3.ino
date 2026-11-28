// SmartLight AI - nó ESP32-S3 (kit Freenove) com corredor + quarto, compatível com o servidor do grupo.
// Protocolo igual ao nó do Luís (smartlight_no v1): POST JSON para leituras.php, cabeçalho X-Token,
// ts em segundos UTC, boot_id numérico, fila offline em RAM com reenvio sem duplicados (no_id, boot_id, seq).
// Acrescenta: quarto com HC-SR04 (deteta figura parada), escalões com histerese e rampa de 1 s no LED.
// Core Arduino-ESP32 3.x, placa "ESP32S3 Dev Module". Sem bibliotecas extra.
#include <WiFi.h>
#include <HTTPClient.h>
#include <WiFiClientSecure.h>
#include <time.h>
#include "config.h"

#ifndef USAR_HTTPS
#define USAR_HTTPS 1
#endif
#ifndef N_DIVISOES
#define N_DIVISOES 2
#endif

// ---------- parâmetros ----------
const unsigned long TIMEOUT_MS   = 10000;  // LED aceso depois da última presença
const unsigned long LEITURA_MS   = 15000;  // uma leitura guardada a cada 15 s
const unsigned long RECONNECT_MS = 20000;  // tempo para o Wi-Fi ligar antes de tentar de novo
const unsigned long REENVIO_MS   = 15000;  // espera depois de um envio falhado
const unsigned long CICLO_MS     = 20;     // ciclo da regra local
const unsigned long MEDIDA_MS    = 100;    // HC-SR04: uma medida a cada 100 ms
const float DIST_PRESENCA_CM     =130.0;   // HC-SR04: objeto a menos de 130 cm = presença (calibrar)
const int NIVEIS[4]   = {0, 102, 178, 255};   // 0 %, 40 %, 70 %, 100 %
const int LIMIARES[3] = {3000, 2000, 1000};   // luz 0..4095: >3000 muito claro ... <1000 escuro
const int HISTERESE   = 100;
const float PASSO_RAMPA = 255.0 * CICLO_MS / 1000.0;   // 0 -> 100 % em cerca de 1 s

// ---------- divisões ----------
enum TipoSensor { PIR, ULTRASSOM };
struct Divisao {
  const char* id;
  TipoSensor sensor;
  int pinA, pinB, pinLed;      // PIR: pinA = OUT | ULTRASSOM: pinA = TRIG, pinB = ECHO
  bool presenca;
  unsigned long ultimaPresenca, ultimaMedida;
  float brilho;                // PWM atual (0..255), muda em rampa
  float distCm;
};
Divisao divs[2] = {
  {"corredor",   PIR,       PIN_PIR_CORREDOR, -1,       PIN_LED_CORREDOR,   false, 0, 0, 0, -1},
  {"quarto", ULTRASSOM, PIN_TRIG,     PIN_ECHO, PIN_LED_QUARTO, false, 0, 0, 0, -1},
};

// ---------- fila offline (buffer circular em RAM) ----------
struct Leitura {
  uint32_t ts;                 // hora da medição (UTC, segundos)
  uint32_t seq;                // número da leitura neste arranque
  int16_t luzRaw;
  uint8_t presenca[2];
  uint8_t ledPct[2];
};
const int FILA_MAX = 5760;     // 24 h a uma leitura por 15 s
Leitura* fila = nullptr;
int filaCap = 0, filaIni = 0, filaN = 0;
unsigned long perdidas = 0, rejeitadas = 0;

unsigned long ultimaLeitura = 0, ultimaTentativaWifi = 0, ultimaTentativaEnvio = 0, esperaEnvio = 0;
unsigned long ultimoCiclo = 0;
bool ntpIniciado = false;
long bootId = 0;
uint32_t proximoSeq = 0;
int nivelLuz = 3, luzRaw = 0;

// ---------- luz ambiente ----------
int indicePorLuz(int luz) {
  if (luz > LIMIARES[0]) return 0;
  if (luz > LIMIARES[1]) return 1;
  if (luz > LIMIARES[2]) return 2;
  return 3;
}
void atualizarNivelLuz(int luz) {           // só muda de escalão com margem (histerese)
  int novo = indicePorLuz(luz);
  if (novo == nivelLuz) return;
  int comMargem = indicePorLuz(novo < nivelLuz ? luz - HISTERESE : luz + HISTERESE);
  if (comMargem == novo) nivelLuz = novo;
}
int lerLuz() {
  long soma = 0;
  for (int i = 0; i < 5; i++) soma += analogRead(PIN_LUZ_ANA);
  return soma / 5;
}

// ---------- presença ----------
float medirDistanciaCm(int trig, int echo) {
  digitalWrite(trig, LOW);  delayMicroseconds(2);
  digitalWrite(trig, HIGH); delayMicroseconds(10);
  digitalWrite(trig, LOW);
  unsigned long t = pulseIn(echo, HIGH, 12000);   // até ~2 m; 0 = sem eco
  if (t == 0) return -1;
  return t * 0.0343 / 2.0;
}
bool detetaPresenca(Divisao &d, unsigned long agora) {
  if (d.sensor == PIR) return digitalRead(d.pinA) == HIGH;
  if (agora - d.ultimaMedida >= MEDIDA_MS) {
    d.ultimaMedida = agora;
    d.distCm = medirDistanciaCm(d.pinA, d.pinB);
  }
  return d.distCm > 2 && d.distCm < DIST_PRESENCA_CM;
}

// ---------- rede ----------
void ligarWifi() {
  WiFi.mode(WIFI_STA);
  WiFi.disconnect(true);
  delay(200);
  WiFi.setScanMethod(WIFI_ALL_CHANNEL_SCAN);
  WiFi.setSortMethod(WIFI_CONNECT_AP_BY_SIGNAL);
  WiFi.begin(WIFI_SSID, WIFI_PASS);
  ultimaTentativaWifi = millis();
}

void guardar(const Leitura &l) {            // fila cheia: descarta a mais antiga
  if (filaCap == 0) return;
  if (filaN == filaCap) { filaIni = (filaIni + 1) % filaCap; filaN--; perdidas++; }
  fila[(filaIni + filaN) % filaCap] = l;
  filaN++;
}

void registar() {
  time_t agora = time(nullptr);
  if (agora < 1700000000) { Serial.println("Nao regista: hora por acertar (NTP)"); return; }
  if (bootId == 0) bootId = (long)agora;     // identifica este arranque (idempotência)
  Leitura l;
  l.ts = (uint32_t)agora;
  l.seq = proximoSeq++;
  l.luzRaw = (int16_t)luzRaw;
  for (int i = 0; i < 2; i++) {
    l.presenca[i] = divs[i].presenca ? 1 : 0;
    l.ledPct[i] = (uint8_t)(divs[i].brilho * 100 / 255 + 0.5);
  }
  guardar(l);
}

int enviarUma(const Leitura &l) {
  char divJson[200] = "";
  for (int i = 0; i < N_DIVISOES; i++) {
    char um[96];
    snprintf(um, sizeof um, "%s{\"id\":\"%s\",\"presenca\":%s,\"led_pct\":%d,\"modo\":\"auto\"}",
             i ? "," : "", divs[i].id, l.presenca[i] ? "true" : "false", (int)l.ledPct[i]);
    strncat(divJson, um, sizeof divJson - strlen(divJson) - 1);
  }
  char corpo[480];
  snprintf(corpo, sizeof corpo,
    "{\"no_id\":\"%s\",\"boot_id\":%ld,\"seq\":%lu,\"ts\":%lu,"
    "\"ambiente\":{\"luz_raw\":%d,\"luz_pct\":%d},\"divisoes\":[%s]}",
    NO_ID, bootId, (unsigned long)l.seq, (unsigned long)l.ts,
    l.luzRaw, l.luzRaw * 100 / 4095, divJson);
#if USAR_HTTPS
  WiFiClientSecure client;
  client.setInsecure();      // cifrado mas sem verificar o certificado: só para a fase de testes
  HTTPClient http;
  http.begin(client, SERVER_URL);
#else
  HTTPClient http;
  http.begin(SERVER_URL);
#endif
  http.setTimeout(5000);
  http.addHeader("Content-Type", "application/json");
  http.addHeader("X-Token", NO_TOKEN);
  int code = http.POST((uint8_t*)corpo, strlen(corpo));
  http.end();
  return code;
}

void tratarFila() {
  if (filaN == 0 || WiFi.status() != WL_CONNECTED) return;
  if (millis() - ultimaTentativaEnvio < esperaEnvio) return;
  const Leitura &l = fila[filaIni];
  int code = enviarUma(l);
  ultimaTentativaEnvio = millis();
  Serial.printf("POST seq=%lu -> %d (fila=%d)\n", (unsigned long)l.seq, code, filaN);
  if (code == 200 || code == 400 || code == 422) {
    // 200: aceite (nova ou duplicada). 400/422: inválida, nunca vai passar, sai da fila.
    if (code != 200) { rejeitadas++; Serial.println("Leitura recusada pelo servidor, descartada"); }
    filaIni = (filaIni + 1) % filaCap;
    filaN--;
    esperaEnvio = 0;
  } else {
    esperaEnvio = REENVIO_MS;   // sem resposta, 401, 5xx: fica na fila e tenta mais tarde
  }
}

// ---------- programa ----------
void setup() {
  Serial.begin(115200);
  for (int i = 0; i < N_DIVISOES; i++) {
    if (divs[i].sensor == PIR) {
      pinMode(divs[i].pinA, INPUT);
    } else {
      pinMode(divs[i].pinA, OUTPUT); digitalWrite(divs[i].pinA, LOW);
      pinMode(divs[i].pinB, INPUT);
    }
    ledcAttach(divs[i].pinLed, 5000, 8);
    ledcWrite(divs[i].pinLed, 0);
  }
  analogReadResolution(12);

  for (filaCap = FILA_MAX; filaCap >= 100; filaCap /= 2) {
    fila = (Leitura*)malloc(sizeof(Leitura) * filaCap);
    if (fila) break;
  }
  if (!fila) filaCap = 0;
  Serial.printf("Fila offline: %d leituras (%u bytes), divisoes=%d\n",
                filaCap, (unsigned)(sizeof(Leitura) * filaCap), N_DIVISOES);

  WiFi.onEvent([](WiFiEvent_t e, WiFiEventInfo_t info) {
    Serial.printf("Wi-Fi caiu, motivo %d\n", info.wifi_sta_disconnected.reason);
  }, ARDUINO_EVENT_WIFI_STA_DISCONNECTED);
  WiFi.onEvent([](WiFiEvent_t e, WiFiEventInfo_t info) {
    Serial.print("Wi-Fi ligado, IP ");
    Serial.println(WiFi.localIP());
  }, ARDUINO_EVENT_WIFI_STA_GOT_IP);
  ligarWifi();
  Serial.println("A ligar ao Wi-Fi em segundo plano... (o PIR precisa de ~1 min para estabilizar)");
}

void loop() {
  unsigned long agora = millis();
  if (WiFi.status() != WL_CONNECTED && agora - ultimaTentativaWifi > RECONNECT_MS) {
    Serial.printf("Sem Wi-Fi (estado %d), a tentar de novo...\n", WiFi.status());
    ligarWifi();
  }
  if (WiFi.status() == WL_CONNECTED && !ntpIniciado) { configTime(0, 0, "pool.ntp.org"); ntpIniciado = true; }

  // Regra local: corre sempre, com ou sem Wi-Fi/servidor
  if (agora - ultimoCiclo >= CICLO_MS) {
    ultimoCiclo = agora;
    luzRaw = lerLuz();
    atualizarNivelLuz(luzRaw);
    for (int i = 0; i < N_DIVISOES; i++) {
      Divisao &d = divs[i];
      if (detetaPresenca(d, agora)) { d.presenca = true; d.ultimaPresenca = agora; }
      if (d.presenca && agora - d.ultimaPresenca > TIMEOUT_MS) d.presenca = false;
      int alvo = d.presenca ? NIVEIS[nivelLuz] : 0;
      if (d.brilho < alvo) d.brilho = min((float)alvo, d.brilho + PASSO_RAMPA);
      if (d.brilho > alvo) d.brilho = max((float)alvo, d.brilho - PASSO_RAMPA);
      ledcWrite(d.pinLed, (int)d.brilho);
    }
  }

  // Uma leitura a cada 15 s vai para a fila
  if (agora - ultimaLeitura > LEITURA_MS) {
    ultimaLeitura = agora;
    registar();
    Serial.printf("luz=%d escalao=%d%% | corredor: pres=%d led=%d | quarto: pres=%d led=%d dist=%.1fcm | fila=%d perdidas=%lu recusadas=%lu\n",
                  luzRaw, NIVEIS[nivelLuz] * 100 / 255,
                  divs[0].presenca, (int)divs[0].brilho,
                  divs[1].presenca, (int)divs[1].brilho, divs[1].distCm,
                  filaN, perdidas, rejeitadas);
  }

  tratarFila();   // envia o que estiver na fila, uma leitura de cada vez
}
