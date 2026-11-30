# SmartLight: nó para o kit LAFVIN ESP32 Basic Starter Kit

Firmware do nó SmartLight. Lê presença e luz, controla o LED, guarda as leituras numa fila local e envia-as por HTTPS para o servidor do projeto. É o mesmo firmware dos nós no1 e no2; só muda a identificação, no `config.h`.

## Material (todo do kit)

- Placa ESP32 (ESP32 Development Board)
- Sensor de movimento HC-SR501 (PIR)
- Módulo de fotoresistência (3 pinos: VCC, GND, DO)
- 1 LED e 1 resistência de 220 Ω
- Breadboard e fios

## Ligações

| Componente | Pino do componente | Pino da ESP32 |
|---|---|---|
| PIR HC-SR501 | VCC | VIN (5 V) |
| | GND | GND |
| | OUT | GPIO 27 (D27) |
| Módulo de luz | VCC | 3V3 |
| | GND | GND |
| | DO | GPIO 34 (D34) |
| LED | perna comprida (+) | GPIO 5 (D5), através da resistência de 220 Ω |
| | perna curta (-) | GND |

Afinação:
- **PIR:** parafuso do tempo (Tx) todo para o mínimo; jumper em H ou na posição de repetição, se existir. Depois de ligar, o PIR precisa de cerca de 1 minuto para estabilizar.
- **Módulo de luz:** com a luz normal da divisão, rodar o parafuso azul até o segundo LED do módulo acender. Tapar o sensor com a mão: o LED do módulo deve apagar.

## Passos

1. Arduino IDE com o core **esp32 da Espressif, versão 3.x** (Ferramentas, Placa, Gestor de placas, "esp32").
2. Se o computador não reconhecer a placa, instalar o driver USB da placa (CP210x ou CH340, conforme o chip junto à ficha USB).
3. Abrir `smartlight_no/smartlight_no.ino`. Placa: **ESP32 Dev Module**. Porta: a que aparece ao ligar a placa.
4. Criar o separador `config.h` (botão **...** ao lado dos separadores, **New Tab**, nome `config.h`) e colar o conteúdo de `config.h.example`.
5. Preencher `WIFI_SSID`, `WIFI_PASS`, `NO_TOKEN` (enviado à parte, só deste nó) e `DIVISAO` (a divisão onde o nó vai ficar). O `NO_ID` já está como `no3`.
6. Carregar (**Upload**). Se ficar parado em "Connecting...", carregar no botão **BOOT** da placa até começar a gravar.
7. Abrir o Serial Monitor a **115200**.

A rede Wi-Fi tem de ser de 2,4 GHz: a ESP32 não liga a redes só de 5 GHz.

## O que deve aparecer no Serial Monitor

- `Fila offline: 5760 leituras` no arranque.
- `Wi-Fi ligado, IP ...`.
- De 15 em 15 s: `presenca=... luz=... brilho=... | fila=... perdidas=0 recusadas=0`.
- `POST seq=0 -> 200 (fila=1)`: a leitura chegou ao servidor.

| Mensagem | Significado |
|---|---|
| `-> 401` | Token ou NO_ID errados no config.h |
| `-> -1` ou outro valor negativo | Sem resposta do servidor; as leituras ficam na fila e são enviadas depois |
| `Sem Wi-Fi (estado 6)` repetido | Rede ou password erradas, ou rede só de 5 GHz |
| `Wi-Fi caiu, motivo 201` | A placa não encontra a rede (sinal fraco ou nome errado) |
| `Nao regista: hora por acertar (NTP)` | Normal nos primeiros segundos, até a hora acertar |

## Funcionamento contínuo

Para recolher dados todos os dias, a placa deve ficar ligada a um carregador de telemóvel (5 V, 1 A ou mais) e não ao computador, para não parar quando o computador desliga ou adormece.

## Ver as leituras

`curl -H "X-Chave: CHAVE" "https://51-178-48-58.sslip.io/ultimas.php?no_id=no3&n=50"`
A chave é enviada à parte. Não a partilhes nem a ponhas no repositório.

O `config.h` tem a password do Wi-Fi e o token: não vai para o repositório nem se partilha.
