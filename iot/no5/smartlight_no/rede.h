// Configuração guardada na placa, Wi-Fi e hora.
#pragma once

void carregarConfig() {
  prefs.begin("sl", false);
#if !PUBLICAR
  prefs.putString("ssid", WIFI_SSID);
  prefs.putString("pass", WIFI_PASS);
  prefs.putString("url", SERVER_URL);
  prefs.putString("no", NO_ID);
  prefs.putString("tok", NO_TOKEN);
  prefs.putString("div", DIVISAO);
  prefs.putString("div2", DIVISAO2);
#endif
  cfgSsid = prefs.getString("ssid", "");
  cfgPass = prefs.getString("pass", "");
  cfgUrl = prefs.getString("url", "");
  cfgNo = prefs.getString("no", "");
  cfgTok = prefs.getString("tok", "");
  cfgDiv = prefs.getString("div", "sala");
  cfgDiv2 = prefs.getString("div2", "quarto");
  perfilCompleto = String(CHIP) + "-" + PERFIL;
}

void ligarWifi() {
  WiFi.persistent(false);
  WiFi.setAutoReconnect(true);
  WiFi.mode(WIFI_STA);
  WiFi.disconnect(true);
  delay(200);
  WiFi.setScanMethod(WIFI_ALL_CHANNEL_SCAN);
  WiFi.setSortMethod(WIFI_CONNECT_AP_BY_SIGNAL);
  WiFi.begin(cfgSsid.c_str(), cfgPass.c_str());
  ultimaTentativaWifi = millis();
}

void iniciarRede() {
  WiFi.onEvent([](WiFiEvent_t e, WiFiEventInfo_t info) {
    Serial.printf("Wi-Fi caiu, motivo %d\n", info.wifi_sta_disconnected.reason);
  }, ARDUINO_EVENT_WIFI_STA_DISCONNECTED);
  WiFi.onEvent([](WiFiEvent_t e, WiFiEventInfo_t info) {
    Serial.print("Wi-Fi ligado, IP ");
    Serial.println(WiFi.localIP());
  }, ARDUINO_EVENT_WIFI_STA_GOT_IP);
  ligarWifi();
  Serial.println("A ligar ao Wi-Fi em segundo plano...");
}

void manterWifi() {
  if (WiFi.status() == WL_CONNECTED) falhasWifi = 0;
  else if (millis() - ultimaTentativaWifi > RECONNECT_MS) {
    falhasWifi++;
    Serial.printf("Sem Wi-Fi (estado %d), tentativa %d\n", WiFi.status(), falhasWifi);
    if (falhasWifi % 5 == 0) ligarWifi();
    else { WiFi.reconnect(); ultimaTentativaWifi = millis(); }
  }
  if (WiFi.status() == WL_CONNECTED && !ntpIniciado) {
    configTime(0, 0, "pool.ntp.org");
    setenv("TZ", "WET0WEST,M3.5.0/1,M10.5.0", 1);
    tzset();
    ntpIniciado = true;
  }
}

void abrirPedido(HTTPClient &http, WiFiClientSecure &client, const String &url) {
#if USAR_HTTPS
  client.setInsecure();  // sem verificar o certificado
  http.begin(client, url);
#else
  http.begin(url);
#endif
}
