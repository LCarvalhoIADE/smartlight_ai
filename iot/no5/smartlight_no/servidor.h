// Atualização do firmware e envio das leituras.
#pragma once


void confirmarFirmware() {
  if (!fwPendente) return;
  fwPendente = false;
  prefs.putUChar("pend", 0);
  prefs.putUChar("tent", 0);
  if (FW_VERSAO < (int)fwAlvo) {
    prefs.putUInt("falhada", fwAlvo);
    fwFalhada = fwAlvo;
    Serial.println("O número da versão no ficheiro é menor que o publicado, não volta a tentar");
  }
  Serial.printf("Firmware v%d confirmado\n", FW_VERSAO);
}

void regressar(const char* motivo) {
  Serial.printf("A voltar ao firmware anterior (%s)\n", motivo);
  prefs.putUInt("falhada", fwAlvo);
  prefs.putUChar("pend", 0);
  prefs.putUChar("tent", 0);
  fwPendente = false;
  if (Update.canRollBack() && Update.rollBack()) {
    delay(500);
    ESP.restart();
  }
  Serial.println("Sem versão anterior para onde voltar");
}

void iniciarAtualizacao() {
  fwFalhada = prefs.getUInt("falhada", 0);
  fwPendente = prefs.getUChar("pend", 0) == 1;
  if (!fwPendente) return;
  fwAlvo = prefs.getUInt("alvo", 0);
  uint8_t tent = prefs.getUChar("tent", 0) + 1;
  prefs.putUChar("tent", tent);
  inicioConfirmacao = millis();
  Serial.printf("Firmware novo em prova (arranque %u)\n", tent);
  if (tent > 3) regressar("reinícios sem confirmação");
}

void verificarRegresso() {
  if (fwPendente && millis() - inicioConfirmacao > CONFIRMA_MS) regressar("sem confirmação do servidor");
}

bool descarregarFirmware(int versao) {
  String u = cfgUrl;
  u.replace("leituras.php", "fw.php");
  u += "?no=" + cfgNo + "&perfil=" + perfilCompleto;
  WiFiClientSecure client;
  HTTPClient http;
  abrirPedido(http, client, u);
  http.setConnectTimeout(5000);
  http.setTimeout(15000);
  http.addHeader("X-Token", cfgTok);
  int code = http.GET();
  if (code != 200) {
    Serial.printf("Firmware: pedido recusado (%d)\n", code);
    http.end();
    return false;
  }
  int tam = http.getSize();
  if (tam < 100000 || md5Servidor.length() != 32) {
    Serial.println("Firmware: resposta inválida");
    http.end();
    return false;
  }
  if (!Update.begin(tam)) {
    Serial.println("Firmware: sem espaço para a atualização");
    http.end();
    return false;
  }
  Update.setMD5(md5Servidor.c_str());
  escreverLed(ledPin, 0);
  escreverLed(ledPin2, 0);
  Serial.printf("Firmware: a descarregar a v%d (%d bytes)\n", versao, tam);
  size_t esc = Update.writeStream(*http.getStreamPtr());
  http.end();
  if (esc != (size_t)tam || !Update.end()) {
    Serial.printf("Firmware: falhou (%u de %d bytes, erro %u)\n", (unsigned)esc, tam, (unsigned)Update.getError());
    Update.abort();
    return false;
  }
  prefs.putUInt("alvo", versao);
  prefs.putUChar("pend", 1);
  prefs.putUChar("tent", 0);
  Serial.println("Firmware: descarregado e verificado, a reiniciar");
  delay(500);
  ESP.restart();
  return true;
}

void tratarAtualizacao() {
  if (fwPendente || fwServidor <= FW_VERSAO || (uint32_t)fwServidor == fwFalhada) return;
  if (WiFi.status() != WL_CONNECTED || filaN > 0 || temPresenca || temPresenca2) return;
  if (millis() < 60000) return;
  if (ultimaTentativaFw != 0 && millis() - ultimaTentativaFw < FW_REPETIR_MS) return;
  ultimaTentativaFw = millis();
  Serial.printf("Firmware v%d disponível (atual v%d)\n", fwServidor, FW_VERSAO);
  descarregarFirmware(fwServidor);
}

int enviarUma(const Leitura &l) {
  char amb[64];
#if SENSOR_LUZ == 0
  snprintf(amb, sizeof amb, "{\"luz_raw\":%d,\"luz_pct\":%d}", l.luzRaw, constrain(l.luzRaw / 10, 0, 100));
#elif SENSOR_LUZ == 1
  snprintf(amb, sizeof amb, "{\"luz_raw\":%d}", l.luzRaw);
#elif SENSOR_LUZ == 3
  snprintf(amb, sizeof amb, "{\"luz_raw\":%d,\"luz_pct\":%d}", l.luzRaw, l.luzRaw * 100 / 4095);
#else
  strcpy(amb, "{}");
#endif
  char corr[32] = "";
  if (l.corrente >= 0) snprintf(corr, sizeof corr, ",\"corrente_ma\":%d.%d", l.corrente / 10, l.corrente % 10);
  char corpo[760];
  snprintf(corpo, sizeof corpo,
    "{\"no_id\":\"%s\",\"boot_id\":%ld,\"seq\":%lu,\"ts\":%lu,\"fw\":%d,\"perfil\":\"%s\",\"ambiente\":%s,"
    "\"divisoes\":[{\"id\":\"%s\",\"presenca\":%s,\"led_pct\":%d,\"modo\":\"auto\"%s},"
    "{\"id\":\"%s\",\"presenca\":%s,\"led_pct\":%d,\"modo\":\"auto\"}]}",
    cfgNo.c_str(), (long)l.boot, (unsigned long)l.seq, (unsigned long)l.ts, FW_VERSAO, perfilCompleto.c_str(), amb,
    cfgDiv.c_str(), l.presenca ? "true" : "false", (int)l.ledPct, corr,
    cfgDiv2.c_str(), l.presenca2 ? "true" : "false", (int)l.ledPct2);

  WiFiClientSecure client;
  HTTPClient http;
  abrirPedido(http, client, cfgUrl);
  http.setConnectTimeout(ENVIO_TIMEOUT_MS);
  http.setTimeout(ENVIO_TIMEOUT_MS);
  http.addHeader("Content-Type", "application/json");
  http.addHeader("X-Token", cfgTok);
  int code = http.POST((uint8_t*)corpo, strlen(corpo));
  if (code == 200) {
    String r = http.getString();
    int p = r.indexOf("\"fw\":");
    fwServidor = p >= 0 ? r.substring(p + 5).toInt() : 0;
    int m = r.indexOf("\"md5\":\"");
    md5Servidor = m >= 0 ? r.substring(m + 7, m + 39) : "";
  }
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
  if (code == 200) confirmarFirmware();
  if (code == 200 || code == 400 || code == 422) {
    // 400 e 422 são leituras inválidas e saem da fila
    if (code != 200) { rejeitadas++; Serial.println("Leitura recusada pelo servidor, descartada"); }
    filaIni = (filaIni + 1) % filaCap;
    filaN--;
    esperaEnvio = 0;
  } else {
    esperaEnvio = REENVIO_MS;
  }
}
