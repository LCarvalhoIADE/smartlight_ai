// Fila de leituras em memória e cópia opcional para a flash.
#pragma once

void iniciarFila() {
  for (filaCap = FILA_MAX; filaCap >= 100; filaCap /= 2) {
    fila = (Leitura*)malloc(sizeof(Leitura) * filaCap);
    if (fila) break;
  }
  if (!fila) filaCap = 0;
  Serial.printf("Fila offline: %d leituras (%u bytes)\n", filaCap, (unsigned)(sizeof(Leitura) * filaCap));
}

void guardar(const Leitura &l) {
  if (filaCap == 0) return;
  if (filaN == filaCap) { filaIni = (filaIni + 1) % filaCap; filaN--; perdidas++; }
  fila[(filaIni + filaN) % filaCap] = l;
  filaN++;
}

void registar(int raw, int brilho255, int brilho255b) {
  time_t agora = time(nullptr);
  if (agora < 1700000000) { Serial.println("Nao regista: hora por acertar (NTP)"); return; }
  if (bootId == 0) bootId = (long)agora;
  Leitura l;
  l.ts = (uint32_t)agora;
  l.seq = proximoSeq++;
  l.boot = (uint32_t)bootId;
  l.luzRaw = (int16_t)raw;
  l.presenca = temPresenca ? 1 : 0;
  l.ledPct = (uint8_t)map(brilho255, 0, 255, 0, 100);
  l.presenca2 = temPresenca2 ? 1 : 0;
  l.ledPct2 = (uint8_t)map(brilho255b, 0, 255, 0, 100);
#if USAR_INA219
  l.corrente = lerCorrente();
#else
  l.corrente = -1;
#endif
  guardar(l);
}

#if FILA_FLASH
#include <LittleFS.h>

const char* FICH_FILA = "/fila.bin";
const char* FICH_TEMP = "/fila.tmp";
const uint32_t FILA_MAGIC = 0x534C4635;
const unsigned long GRAVAR_MS = 300000;
const int GRAVAR_MIN = 20;
bool flashOk = false, ficheiroExiste = false;
unsigned long ultimaGravacao = 0;

// Grava num ficheiro temporário e só depois renomeia, para um corte de energia não estragar a cópia.
void gravarFila() {
  File f = LittleFS.open(FICH_TEMP, "w");
  if (!f) { Serial.println("Flash: erro ao abrir o ficheiro"); return; }
  uint32_t cab[2] = { FILA_MAGIC, (uint32_t)filaN };
  f.write((const uint8_t*)cab, sizeof cab);
  int primeira = min(filaN, filaCap - filaIni);
  f.write((const uint8_t*)&fila[filaIni], sizeof(Leitura) * primeira);
  if (filaN > primeira) f.write((const uint8_t*)&fila[0], sizeof(Leitura) * (filaN - primeira));
  f.close();
  LittleFS.remove(FICH_FILA);
  LittleFS.rename(FICH_TEMP, FICH_FILA);
  ficheiroExiste = true;
  Serial.printf("Flash: fila copiada (%d leituras)\n", filaN);
}

void carregarFila() {
  if (!LittleFS.exists(FICH_FILA)) return;
  ficheiroExiste = true;
  File f = LittleFS.open(FICH_FILA, "r");
  if (!f) return;
  uint32_t cab[2] = {0, 0};
  if (f.read((uint8_t*)cab, sizeof cab) != sizeof cab || cab[0] != FILA_MAGIC) {
    f.close(); Serial.println("Flash: ficheiro da fila inválido, ignorado"); return;
  }
  int n = 0;
  Leitura l;
  while (n < (int)cab[1] && f.read((uint8_t*)&l, sizeof l) == sizeof l) { guardar(l); n++; }
  f.close();
  Serial.printf("Flash: recuperadas %d leituras do arranque anterior\n", n);
}

void iniciarFlash() {
  flashOk = LittleFS.begin(true);
  if (flashOk) carregarFila();
  else Serial.println("Flash indisponível: fila só em RAM");
}

void tratarFlash() {
  if (!flashOk) return;
  if (filaN >= GRAVAR_MIN && millis() - ultimaGravacao > GRAVAR_MS) {
    ultimaGravacao = millis();
    gravarFila();
  } else if (filaN == 0 && ficheiroExiste) {
    LittleFS.remove(FICH_FILA);
    ficheiroExiste = false;
    Serial.println("Flash: fila enviada, ficheiro apagado");
  }
}
#else
inline void iniciarFlash() {}
inline void tratarFlash() {}
#endif
