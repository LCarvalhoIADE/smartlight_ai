// Ecrã OLED (opcional). Sem USAR_OLED as funções ficam vazias.
#pragma once

#if USAR_OLED
#include <U8g2lib.h>
#if OLED_SH1106
U8G2_SH1106_128X64_NONAME_F_HW_I2C oled(U8G2_R0, U8X8_PIN_NONE, PIN_SCL, PIN_SDA);
#else
U8G2_SSD1306_128X64_NONAME_F_HW_I2C oled(U8G2_R0, U8X8_PIN_NONE, PIN_SCL, PIN_SDA);
#endif
unsigned long ultimoEcra = 0;

void iniciarEcra() {
  oled.begin();
  oled.setFont(u8g2_font_6x10_tf);
  oled.drawUTF8(0, 10, "SmartLight");
  oled.drawUTF8(0, 25, "A ligar ao Wi-Fi...");
  oled.sendBuffer();
}

void atualizarEcra() {
  if (millis() - ultimoEcra <= ECRA_MS) return;
  ultimoEcra = millis();
  if (OLED_SO_PRESENCA && !temPresenca && !temPresenca2) { oled.setPowerSave(1); return; }
  oled.setPowerSave(0);
  char l[32];
  oled.clearBuffer();
  oled.setFont(u8g2_font_6x10_tf);
  snprintf(l, sizeof l, "SmartLight %s", cfgNo.c_str());
  oled.drawUTF8(0, 10, l);
  oled.drawHLine(0, 13, 128);
#if SENSOR_LUZ == 0
  snprintf(l, sizeof l, "Luz: %d lux", luzAtual);
#elif SENSOR_LUZ == 1
  snprintf(l, sizeof l, "Luz: %s", luzAtual ? "escuro" : "claro");
#elif SENSOR_LUZ == 3
  snprintf(l, sizeof l, "Luz: %d", luzAtual);
#else
  snprintf(l, sizeof l, "Luz: sem sensor");
#endif
  oled.drawUTF8(0, 25, l);
  snprintf(l, sizeof l, "Sala:%s Quarto:%s", temPresenca ? "sim" : "nao", temPresenca2 ? "sim" : "nao");
  oled.drawUTF8(0, 36, l);
#if USAR_INA219
  int16_t c = lerCorrente();
  if (c >= 0) snprintf(l, sizeof l, "LED %d/%d%% %d.%dmA", (int)map(brilhoAtual, 0, 255, 0, 100), (int)map(brilhoAtual2, 0, 255, 0, 100), c / 10, c % 10);
  else snprintf(l, sizeof l, "LED %d/%d%%", (int)map(brilhoAtual, 0, 255, 0, 100), (int)map(brilhoAtual2, 0, 255, 0, 100));
#else
  snprintf(l, sizeof l, "LED %d/%d%%", (int)map(brilhoAtual, 0, 255, 0, 100), (int)map(brilhoAtual2, 0, 255, 0, 100));
#endif
  oled.drawUTF8(0, 47, l);
  time_t agora = time(nullptr);
  struct tm t;
  localtime_r(&agora, &t);
  if (agora > 1700000000) snprintf(l, sizeof l, "%s  Fila %d  %02d:%02d",
      WiFi.status() == WL_CONNECTED ? "Wi-Fi" : "Sem Wi-Fi", filaN, t.tm_hour, t.tm_min);
  else snprintf(l, sizeof l, "%s  Fila %d",
      WiFi.status() == WL_CONNECTED ? "Wi-Fi" : "Sem Wi-Fi", filaN);
  oled.drawUTF8(0, 60, l);
  oled.sendBuffer();
}
#else
inline void iniciarEcra() {}
inline void atualizarEcra() {}
#endif
