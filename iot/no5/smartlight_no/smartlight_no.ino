// SmartLight, firmware do nó, versão 10, duas divisões (sala e quarto).
#include <WiFi.h>
#include <HTTPClient.h>
#include <WiFiClientSecure.h>
#include <Preferences.h>
#include <Update.h>
#include <time.h>
#include "config.h"
#include "definicoes.h"

#define FW_VERSAO 10
#define STR_(x) #x
#define STR(x) STR_(x)
const char FW_MARCA[] __attribute__((used)) = "SLFW:" STR(FW_VERSAO) ":SLPF:" CHIP "-" PERFIL ":SLPUB:" STR(PUBLICAR) ":";

#include "sensores.h"
#include "ecra.h"
#include "fila.h"
#include "rede.h"
#include "servidor.h"

void setup() {
  Serial.begin(115200);
  carregarConfig();
  iniciarAtualizacao();
  Serial.printf("SmartLight nó %s %s\n", cfgNo.c_str(), FW_MARCA);
  if (cfgSsid.length() == 0 || cfgTok.length() == 0 || cfgNo.length() == 0 || cfgUrl.length() == 0)
    Serial.println("Sem configuração guardada. Gravar uma vez com PUBLICAR 0 e o config.h preenchido");
  iniciarSensores();
  iniciarEcra();
  iniciarFila();
  iniciarFlash();
  iniciarRede();
}

void loop() {
  verificarRegresso();
  manterWifi();

  int raw, brilho, brilho2;
  regraLuz(raw, brilho, brilho2);

  if (millis() - ultimaLeitura > LEITURA_MS) {
    ultimaLeitura = millis();
    registar(raw, brilho, brilho2);
    int16_t cUlt = filaN > 0 ? fila[(filaIni + filaN - 1) % filaCap].corrente : -1;
    Serial.printf("sala=%d quarto=%d luz=%d brilho=%d/%d corrente=%d.%d mA | fila=%d perdidas=%lu recusadas=%lu\n",
                  temPresenca, temPresenca2, raw, brilho, brilho2, cUlt < 0 ? -1 : cUlt / 10, cUlt < 0 ? 0 : cUlt % 10,
                  filaN, perdidas, rejeitadas);
  }

  ledEstado();
  tratarFila();
  tratarAtualizacao();
  tratarFlash();
  atualizarEcra();
  delay(200);
}
