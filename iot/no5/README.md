# SmartLight: maquete de duas divisões (no5)

Firmware da maquete usada na demonstração. Lê a presença de duas divisões, sala e quarto, e a luz ambiente, controla localmente os dois LEDs, guarda as leituras numa fila em memória e envia-as por HTTPS para o servidor do projeto.

O código-fonte é partilhado pelos vários nós do projeto. A configuração de cada montagem é feita no respetivo `config.h`, que não deve ser incluído no repositório.

## Material

- Placa ESP32 DevKit V1
- 2 sensores de movimento HC-SR501 (PIR)
- Sensor de luz BH1750
- Sensor de corrente INA219
- Ecrã OLED SSD1306
- 2 LEDs e 2 resistências de 220 Ω
- Breadboard e fios

## Ligações

| Componente | Pino do componente | Pino da ESP32 |
|---|---|---|
| PIR da sala | VCC | VIN (5 V) |
| | GND | GND |
| | OUT | GPIO 27 (D27) |
| PIR do quarto | VCC | VIN (5 V) |
| | GND | GND |
| | OUT | GPIO 25 (D25) |
| BH1750, OLED e INA219 | VCC | 3V3 |
| | GND | GND |
| | SDA | GPIO 21 (D21) |
| | SCL | GPIO 22 (D22) |
| LED da sala | cátodo | GPIO 18 (D18) |
| LED do quarto | cátodo | GPIO 19 (D19) |

Os ânodos dos dois LEDs ligam, cada um através da sua resistência de 220 Ω, ao pino Vin- do INA219, e o Vin+ do INA219 liga ao 3V3. O INA219 mede assim o consumo dos dois LEDs em conjunto. Como os LEDs ficam entre o 3V3 e o GPIO, acendem com o pino a nível baixo, e o PWM está invertido no código (`LED_INVERTIDO 1`). O esquema completo está em `Documentacao/2aEntrega/Img/no5_esquema.png`.

Afinação do PIR: parafuso do tempo (Tx) todo para o mínimo. Depois de ligar, o PIR precisa de cerca de 1 minuto para estabilizar.

## Passos

1. Arduino IDE com o core **esp32 da Espressif, versão 3.x** (Ferramentas, Placa, Gestor de placas, "esp32").
2. Instalar as bibliotecas **BH1750** e **U8g2** (Gestor de bibliotecas).
3. Abrir `smartlight_no/smartlight_no.ino`. Placa: **ESP32 Dev Module**. Porta: a que aparece ao ligar a placa.
4. Copiar `config.h.example` para `config.h`, na mesma pasta do `.ino`.
5. Preencher `WIFI_SSID`, `WIFI_PASS`, `SERVER_URL` e `NO_TOKEN` (enviado à parte, só deste nó). O `NO_ID` já está como `no5` e as divisões como `sala` e `quarto`.
6. Carregar (**Upload**). Se ficar parado em "Connecting...", carregar no botão **BOOT** da placa até começar a gravar.
7. Abrir o Serial Monitor a **115200**.

A rede Wi-Fi tem de ser de 2,4 GHz.

## O que deve aparecer no Serial Monitor

- `Fila offline: 5760 leituras` no arranque.
- `Wi-Fi ligado, IP ...`.
- De 15 em 15 s: `sala=... quarto=... luz=... brilho=.../... corrente=... mA | fila=... perdidas=0 recusadas=0`.
- `POST seq=... -> 200`: a leitura chegou ao servidor.

Ao mexer no PIR da sala acende só o LED da sala, e ao mexer no do quarto acende só o do quarto. Passados 10 s sem movimento o LED apaga. Com mais de 300 lux os LEDs ficam apagados mesmo com presença, e tapar o BH1750 permite testar o escurecimento.

## Consumo

O INA219 mede os dois LEDs em conjunto. O valor vai só na divisão `sala`, como consumo combinado, e a divisão `quarto` não leva corrente.

No dashboard a maquete aparece como "Maquete", com as divisões Quarto e Sala.
