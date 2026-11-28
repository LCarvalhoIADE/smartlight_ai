# Nó 2

Firmware do nó 2 (Suíça), com duas divisões: corredor e quarto.

Baseado no firmware do Luís (`smartlight_no` v1): o mesmo servidor, o mesmo formato JSON, o cabeçalho `X-Token`,
`ts` em segundos UTC, envio de 15 em 15 s e fila offline com reenvio sem duplicados.
Acrescenta o quarto (HC-SR04 + segundo LED), os escalões com histerese e a rampa de 1 s no LED.

## Ligações (kit Freenove ESP32-S3)

Esquema completo em `Documentacao/2aEntrega/Img/no2_esquema.png`.

| Componente | Pino |
|---|---|
| Fotoresistência com divisor de 10 kΩ | GPIO 1 |
| PIR HC-SR501 (corredor), OUT | GPIO 41 (VCC no 5V) |
| LED do corredor, com 220 Ω | GPIO 14 |
| HC-SR04 (quarto, por cima da porta), TRIG | GPIO 47 (VCC no 5V) |
| HC-SR04 (quarto), ECHO | GPIO 21, através do divisor 1 kΩ + 2 kΩ |
| LED do quarto, com 220 Ω | GPIO 12 |

## Passos

1. Abrir `smartlight_no_s3/smartlight_no_s3.ino` no Arduino IDE (core Espressif esp32 3.x). Placa: **ESP32S3 Dev Module**.
2. Criar o separador `config.h` (botão **...** → **New Tab**) e colar o conteúdo de `config.h.example`.
3. Preencher `WIFI_SSID`, `WIFI_PASS` e `NO_TOKEN` (token enviado pelo Luís). O `NO_ID` é `no2`.
4. Upload e Serial Monitor a 115200.

## O que deve aparecer

- `Fila offline: 5760 leituras (...), divisoes=2`
- `Wi-Fi ligado, IP ...`
- De 15 em 15 s: `luz=... escalao=...% | corredor: pres=... led=... | quarto: pres=... led=... dist=...cm | fila=... perdidas=0 recusadas=0`
- `POST seq=0 -> 200 (fila=1)`

Se o servidor responder **422** com duas divisões, pôr `N_DIVISOES 1` no `config.h` (envia só o corredor)
e pedir ao Luís para o servidor aceitar o quarto.

O `config.h` tem a password do Wi-Fi e o token: não vai para o repositório nem se partilha (está no `.gitignore`).

## Regra local

- Presença: PIR no corredor; no quarto, o HC-SR04 deteta uma pessoa parada a menos de 130 cm (`DIST_PRESENCA_CM`).
- Luz ambiente em quatro escalões (`LIMIARES` 3000/2000/1000, com histerese de 100), que dão o LED a 0, 40, 70 ou 100 %.
- O LED apaga 10 s depois da última presença (`TIMEOUT_MS`).
- PWM a 5 kHz e 8 bits, com rampa de cerca de 1 s entre níveis.
