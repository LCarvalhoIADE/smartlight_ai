# SmartLight: nó para o kit LAFVIN ESP32 Basic Starter Kit

SmartLight — No4 (ESP32)

Firmware do nó SmartLight para o projeto. Lê a presença e a luminosidade, controla localmente o LED, guarda as leituras numa fila em memória e envia-as para o servidor através de HTTPS.

O código-fonte é partilhado pelos vários nós do projeto. A configuração de cada montagem é feita no respetivo config.h, que não deve ser incluído no repositório.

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

A rede Wi-Fi tem de ser de 2,4 GHz, porque a ESP32 não liga a redes só de 5 GHz.

## O que deve aparecer no Serial Monitor

- `Fila offline: até 5760 leituras` no arranque.
- `Wi-Fi ligado, IP ...`.
- De 15 em 15 s: `presenca=... luz=... brilho=... | fila=... perdidas=0 recusadas=0`.

| Mensagem | Significado |
|---|---|
| `-> 401` | Token ou NO_ID errados no config.h |
| `-> -1` ou outro valor negativo | Sem resposta do servidor. As leituras ficam na fila e são enviadas depois |
| `Sem Wi-Fi (estado 6)` repetido | Rede ou password erradas, ou rede só de 5 GHz |
| `Wi-Fi caiu, motivo 201` | A placa não encontra a rede (sinal fraco ou nome errado) |
| `Nao regista: hora por acertar (NTP)` | Normal nos primeiros segundos, até a hora acertar |

## Funcionamento contínuo

Para recolher dados todos os dias, a placa deve ficar ligada a um carregador de telemóvel (5 V, 1 A ou mais) e não ao computador, para não parar quando o computador desliga ou adormece.

O `config.h` tem a password do Wi-Fi e o token: não vai para o repositório nem se partilha (está no `.gitignore`).