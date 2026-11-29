# SmartLight AI: protótipo funcional

Iluminação inteligente para casa, com IoT e IA

Universidade Europeia, IADE, Faculdade de Design, Tecnologia e Comunicação

Licenciatura em Engenharia Informática, 5.º semestre, 2026/2027

Grupo g04: Diego Silva (20241346), Francisco Maia (20241284), Luís Carvalho (20240451) e Ricardo Siqueira (20241613)

Unidades curriculares: Sistemas Distribuídos, Computação Física e IoT, Inteligência Artificial e Engenharia de Software

Palavras-chave: IoT, ESP32, iluminação inteligente, sistemas distribuídos, REST, MySQL, previsão de consumo

Repositório: https://github.com/LCarvalhoIADE/smartlight_ai

2.ª entrega, 30 de novembro de 2026

## Resumo da 2.ª entrega

Este relatório atualiza o da 1.ª entrega ([Documentacao/1aEntrega](../1aEntrega/README.md)). As secções que não mudaram ficam como estavam. As restantes descrevem o que já está feito e o que falta até à entrega final. Explicam também o que mudou e porquê.

| Prometido para 30/11 (1.ª entrega) | Estado |
|---|---|
| Nós ativos a recolher dados (presença, luz, consumo estimado) | Feito: 4 casas e 1 maquete em 2 países, 7 divisões, uma leitura a cada 15 s |
| Servidor MySQL, API REST e HTTPS | Feito: VPS com Docker, 4 endpoints, token por nó, cópia de segurança diária |
| Dashboard operacional com estado e histórico | Feito: casas por país, gráfico de 24 h, consumo e poupança, alertas de comunicação e início de sessão |
| Dados preparados para a IA | Em curso: aquisição, validação e energia feitas; a meteorologia está em curso. Os modelos ficam para a fase 2, como previsto |

Onde encontrar cada parte do relatório técnico:

| Conteúdo | Secção |
|---|---|
| Funcionalidade do protótipo | 1 e 3 |
| Solução e arquitetura implementada | 5 e 6 |
| Diagramas de circuitos | 7 |
| Atividades realizadas | 8 |

## 1. Descrição do projeto

### Problema

Em muitas casas, as luzes ficam acesas em divisões vazias ou mantêm a mesma intensidade mesmo quando há luz natural suficiente. Além disso, nem sempre é fácil perceber quanto se gasta em iluminação, porque esse consumo não aparece separado na fatura de eletricidade.

### Solução

O SmartLight AI é um sistema que controla a iluminação de forma automática, recolhe dados sobre a sua utilização e prevê o consumo. A solução inclui:

- nós ESP32 que detetam presença, medem a luz ambiente e regulam a intensidade dos LEDs por PWM;
- um servidor que recebe as leituras por REST, sobre HTTPS, e as guarda numa base de dados MySQL;
- um módulo de IA que combina os dados dos nós com dados meteorológicos para prever o consumo da iluminação;
- um dashboard web onde se consulta o estado das casas, o histórico, o consumo e, mais tarde, as previsões.

O controlo da iluminação é feito no próprio nó, sem depender do Wi-Fi nem do servidor. Se a ligação falhar, o nó guarda as leituras e envia-as quando a ligação voltar.

### Objetivos

1. Acender e regular a luz de acordo com a presença e a luz ambiente, para que não fique ligada sem necessidade.
2. Recolher dados de várias casas e guardar as leituras durante falhas da rede ou do servidor, para as enviar mais tarde.
3. Medir ou estimar o consumo da iluminação em cada nó.
4. Desenvolver um modelo de previsão do consumo, avaliar os seus resultados face a uma previsão simples de referência e gerar alertas quando o consumo observado se afastar do previsto.
5. Mostrar o estado das casas, o histórico, o consumo, as previsões e os alertas num dashboard que possa ser consultado no computador ou no telemóvel.

### Funcionalidade do protótipo

O protótipo cumpre o ciclo completo, do sensor ao dashboard. Cada nó deteta se há alguém na divisão e mede a luz ambiente. A intensidade do LED toma quatro níveis (0, 40, 70 e 100 %), escolhidos pela luz ambiente, com uma rampa de cerca de 1 s entre níveis, e a luz apaga passado o tempo definido sem presença (10 s por omissão). Esta decisão é tomada no próprio nó e não depende da rede.

A cada 15 segundos o nó envia uma leitura por divisão ao servidor, por HTTPS, com a hora da medição e o consumo, que é medido no no1 e na maquete e estimado nos restantes nós. Se a ligação falhar, as leituras ficam numa fila no nó e são enviadas por ordem quando a ligação volta, sem duplicados. O servidor valida cada leitura e guarda-a na base de dados. O dashboard mostra o estado de cada divisão, o histórico das últimas 24 horas, o consumo e a poupança do dia e o aviso das casas sem comunicação.

### Estado do protótipo

Há quatro nós instalados em casas de elementos do grupo, três em Portugal e um na Suíça, com cinco divisões no total. Cada nó deteta presença, mede a luz ambiente, controla os LEDs e envia uma leitura por divisão a cada 15 segundos. O servidor recebe dados de forma contínua desde 21 de outubro de 2026 e tem **952 803 leituras guardadas** das quatro casas (valor de 29/11, às 20:51).

Além das casas há um nó de demonstração, a maquete de duas divisões (no5), com uma ESP32, dois sensores PIR, dois LEDs, um sensor de luz, um sensor de corrente e um ecrã OLED. É a maquete que se usa na demonstração. Não é uma casa e as suas leituras não estão incluídas na contagem acima.

Os objetivos 1, 2 e 3 estão cumpridos no protótipo. O objetivo 5 está cumprido para o estado, o histórico, o consumo e os alertas de comunicação. O objetivo 4 depende da fase 2.

## 2. Público-alvo

Sem alterações em relação à 1.ª entrega.

O público principal são pessoas e famílias que querem gastar menos em iluminação sem terem de pensar em apagar cada luz. Há ainda dois públicos secundários: senhorios e gestores de alojamento local, que pagam a energia de casas onde não estão, e pequenos escritórios e lojas, com divisões vazias durante parte do dia.

O utilizador de referência é uma pessoa sem conhecimentos técnicos que consulta o estado da luz e o consumo no telemóvel.

## 3. Guiões de teste

Os guiões mantêm-se. Junta-se o estado de cada um no protótipo.

### Guião 1: chegar a uma divisão (cumprido)

1. A Ana chega a casa ao fim da tarde. A sala está vazia, com pouca luz, e a luz está apagada.
2. Entra na sala. A luz acende em menos de um segundo.
3. Abre a persiana e entra luz natural. A intensidade da luz baixa sozinha.
4. Sai da sala. Passado o tempo definido sem presença (10 s por omissão), a luz apaga.

No protótipo, a intensidade tem quatro níveis (0, 40, 70 e 100 %), escolhidos pela luz ambiente, com uma rampa de cerca de 1 s entre níveis. Numa divisão onde a pessoa fica parada, o PIR deixa de a detetar. No no1 o radar mmWave resolve esse caso e, no quarto do no2, é resolvido com um sensor ultrassónico colocado por cima da porta.

### Guião 2: consultar o consumo (parcialmente cumprido)

1. No dia seguinte, a Ana abre o dashboard no telemóvel e inicia sessão.
2. Vê o estado atual de cada divisão: com ou sem presença e a intensidade da luz. **Cumprido.**
3. Abre o histórico das últimas 24 horas e vê a que horas a luz esteve acesa e quanto gastou hoje. **Cumprido.**
4. Consulta a previsão de consumo para o dia seguinte. **Fase 2**, depende do modelo de IA.

### Guião 3: falha da ligação (cumprido)

1. A ligação Wi-Fi da casa da Ana falha durante alguns minutos.
2. Durante esse tempo, a luz continua a acender e a apagar como antes.
3. Quando a ligação volta, a Ana abre o dashboard.
4. O histórico mostra também o período sem ligação, sem falhas nem leituras repetidas.

Este guião foi verificado em duas falhas reais. A 27/10 o servidor ficou indisponível mais de uma hora e meia e o no1 guardou as leituras e enviou-as depois, com a hora da medição e sem duplicados. Entre 18/11 às 19:59 e 19/11 às 12:32 o no2 esteve 16 h 33 min sem Wi-Fi e, quando a ligação voltou, enviou as 2957 leituras de cada divisão (corredor e quarto), sem buracos na sequência nem repetições, a cerca de 0,6 s por leitura. Sem Wi-Fi o no2 demorou em média 20,15 s entre leituras, em vez dos 15 s habituais. Enquanto a casa não comunica, o dashboard mostra o aviso «Sem comunicação há X min» ao fim de 60 s.

## 4. Enquadramento nas unidades curriculares

Sem alterações em relação à 1.ª entrega.

| UC | Contributo para o projeto |
|---|---|
| Sistemas Distribuídos | Gestão do projeto, arquitetura cliente-servidor, infraestrutura do servidor na cloud, API REST, vários nós a enviar dados, recuperação de falhas e leituras sem duplicados. |
| Computação Física e IoT | Programação do ESP32, sensores e atuadores, controlo local da luz, envio dos dados para a cloud por REST, estrutura da base de dados e protocolo REST. |
| Inteligência Artificial | Integração dos dados dos nós com dados meteorológicos, tratamento e qualidade dos dados, escolha de variáveis, modelo de previsão do consumo, avaliação do erro e deteção de consumos anormais. |
| Engenharia de Software | Requisitos funcionais e não funcionais, guiões de teste, modelação UML, plano e validação de testes. |

## 5. Requisitos técnicos e tecnologias

### Nós instalados

| Nó | País | Placa | Presença | Luz ambiente | Consumo |
|---|---|---|---|---|---|
| no1 | Portugal | ESP32 DevKit V1, com ecrã OLED | Radar mmWave LD2410C | BH1750, em lux | Medido com o INA219 |
| no2 | Suíça | ESP32-S3 (kit Freenove) | PIR HC-SR501 (corredor) e ultrassónico HC-SR04 (quarto) | Fotorresistência, 0 a 4095 (convertida em 0 a 100 %) | Estimado pela intensidade do LED |
| no3 | Portugal | ESP32 DevKit V1 | Sensor PIR | Módulo digital, claro ou escuro | Estimado pela intensidade do LED |
| no4 | Portugal | ESP32 DevKit V1 | Sensor PIR | Módulo digital, claro ou escuro | Estimado pela intensidade do LED |

Todos os nós usam LEDs com resistência de 220 Ω, ligados diretamente aos GPIO e regulados por PWM. A medição do no1 (cerca de 5,6 mA e 18,5 mW com o LED a 100 %) serve de referência para a estimativa do consumo nos restantes nós.

Entre 2 e 27/11, o no1 consumiu em média cerca de 21 mWh por dia (0,26 mA de corrente média), com o LED aceso cerca de 1,6 horas por dia. O dia de maior consumo foi 21/11, com 123 mWh e 7,5 horas de LED aceso.

### Software e serviços

| Componente | Tecnologia |
|---|---|
| Firmware dos nós | C++, com Arduino IDE (core Arduino-ESP32 3.x) |
| Comunicação | REST sobre HTTPS, com dados em JSON |
| Proxy HTTPS | Caddy |
| Servidor e base de dados | PHP 8 e MySQL, em Docker, numa máquina virtual na cloud |
| Dashboard | PHP (intermediário com a API) e HTML, CSS e JavaScript, com Chart.js |
| IA | Python, com pandas e scikit-learn. Testes automáticos com pytest |
| Dados meteorológicos | Open-Meteo (histórico e previsões) |
| Controlo de versões | Git e GitHub |

### Requisitos principais

Os requisitos completos estão na especificação de requisitos entregue em Engenharia de Software (51 requisitos funcionais e 33 não funcionais). Os principais para o protótipo, e o seu estado:

| Requisito | Estado |
|---|---|
| O nó controla a luz com base na presença e na luz ambiente, sem depender do servidor | Cumprido |
| O nó envia uma leitura a cada 15 segundos, com a identificação do nó e a data e hora da medição | Cumprido |
| Se a rede ou o servidor falharem, o nó guarda as leituras e envia-as depois | Cumprido (até 24 h) |
| O servidor só aceita leituras de nós autenticados e não grava a mesma leitura duas vezes | Cumprido |
| O dashboard mostra o estado, o histórico e o consumo | Cumprido |
| O dashboard mostra as previsões e os alertas de consumo | Fase 2 |
| O módulo de IA produz previsões de consumo e compara o erro com o de uma previsão simples | Fase 2 |

## 6. Solução e arquitetura implementada

A arquitetura manteve-se como na 1.ª entrega e está agora implementada.

![Arquitetura da solução](../1aEntrega/Img/Arquitetura.png)

### Nós e comunicação

Cada nó lê os sensores e decide a intensidade da luz em ciclos curtos (20 ms no no2). É sempre o nó que contacta o servidor, por isso não é preciso abrir portas no router de casa. As leituras seguem em JSON, por HTTPS, com o token do nó no cabeçalho `X-Token`.

Cada leitura é identificada pelo nó, pelo arranque da placa (`boot_id`), por um número de sequência e pela divisão. A base de dados tem uma chave única sobre estes quatro campos, por isso uma leitura reenviada fica guardada uma só vez.

Quando o envio falha, a leitura fica numa fila no nó. A fila fica na memória e tem capacidade para 5760 leituras de cada nó, o que corresponde a 24 horas, incluindo todas as divisões. O firmware tem uma opção para a copiar para a flash, que está desligada na demonstração e cujo teste (T45) está planeado. Quando a ligação volta, a fila é enviada por ordem, com a hora da medição.

### Servidor e API

O servidor corre numa máquina virtual na cloud, com três contentores Docker: o proxy HTTPS (Caddy), a aplicação PHP com a API e a base de dados MySQL, que não está acessível a partir da Internet.

O token de cada nó não fica guardado em claro: a tabela `nos` guarda só o hash do token (`token_hash`), e a API compara o hash do token recebido com o guardado. Assim, quem tiver acesso à base de dados não fica a conhecer os tokens dos nós.

| Endpoint | Função | Acesso |
|---|---|---|
| `leituras.php` | Recebe as leituras dos nós | Token de cada nó |
| `ultimas.php` | Última leitura de cada divisão | Chave de leitura ou token do nó |
| `historico.php` | Leituras de um nó num período, com paginação | Chave de leitura ou token do nó |
| `nos.php` | País, fuso horário, coordenadas aproximadas e tipo de sensor de luz de cada casa | Chave de leitura |

A base de dados tem uma cópia de segurança diária às 03:30 (UTC), com 7 dias de histórico. Os testes do servidor estão registados em `backend/TESTES.md`: 38 dos 53 testes planeados já foram feitos.

### Dashboard

O dashboard corre num servidor PHP e pede os dados à API através de um intermediário (`dados.php`), que envia a chave de leitura no cabeçalho `X-Chave`. A chave fica só no servidor e nunca chega ao browser.

- Casas desenhadas, uma cor por casa, agrupadas por país (Portugal e Suíça), com a bandeira e a hora local.
- Cada divisão fica mais amarela conforme a intensidade do LED, com um ponto quando há presença.
- Aviso «Sem comunicação» numa casa ao fim de 60 s sem leituras, e lista das casas nessa situação no topo da página.
- Ao escolher uma divisão: valores da última leitura, gráfico das últimas 24 horas (presença, LED e luz) e consumo de hoje, com a poupança face a uma luz a 100 % durante o tempo em que esteve acesa.
- Início e fim de sessão, com as palavras-passe guardadas com hash.
- Página preparada para telemóvel, sem deslocamento horizontal a 360 px.

### Previsão do consumo

O módulo de IA está a ser construído em duas fases.

Fase 1, em curso: preparação dos dados.

- Aquisição do histórico de cada nó pela API, com autenticação e paginação.
- Validação do histórico: estrutura, horas, duplicados, intervalos e cobertura temporal.
- Cálculo da energia por hora: medida no no1, estimada pela intensidade do LED nos restantes, com a potência de referência identificada.
- Meteorologia da Open-Meteo, histórica e prevista, para a localização de cada nó.
- 215 testes automáticos aprovados (11/11/2026).

Fase 2, a partir de dezembro: previsão e avaliação.

- Previsão de referência simples, Regressão Linear e Random Forest.
- Avaliação com o erro absoluto médio (MAE), separação temporal dos dados e sem uso de informação futura.
- Integração das previsões com a API e o dashboard.

### Artefacto físico

A demonstração do protótipo é feita com a maquete de duas divisões (no5), que envia as leituras para o mesmo servidor e aparece no dashboard. Os quatro nós das casas continuam a recolher dados e o seu estado consulta-se no dashboard.

![Maquete de duas divisões](Img/maquete_foto.png)

## 7. Diagramas de circuitos

Cada montagem tem um diagrama com as ligações da placa aos sensores, ao ecrã e ao LED. Os ficheiros estão na pasta `Img`.

| Montagem | Diagrama |
|---|---|
| no1 | [no1_esquema.png](Img/no1_esquema.png) |
| no2 | [no2_esquema.png](Img/no2_esquema.png) |
| no3 | [no3_esquema.png](Img/no3_esquema.png) |
| no4 | [no4_esquema.png](Img/no4_esquema.png) |
| Maquete (no5) | [maquete_esquema.png](Img/maquete_esquema.png) |

### no1

![Esquema de ligações do no1](Img/no1_esquema.png)

O radar LD2410C é alimentado a 5 V pelo pino VIN da placa e a sua saída OUT liga ao pino D27. O BH1750, o INA219 e o ecrã OLED partilham o barramento I2C, com SDA no D21 e SCL no D22, e são alimentados a 3,3 V. O LED liga ao D5 através do INA219, que está em série com a resistência de 220 Ω (Vin+ ao D5 e Vin- à resistência), o que permite medir a corrente do LED.

### no2

![Esquema de ligações do no2](Img/no2_esquema.png)

O PIR do corredor (HC-SR501) e o sensor ultrassónico do quarto (HC-SR04) são alimentados a 5 V. A saída OUT do PIR liga ao GPIO41 e o TRIG do HC-SR04 ao GPIO47. A saída ECHO do HC-SR04 é de 5 V, por isso passa por um divisor de 1 kΩ e 2 kΩ, que a reduz para cerca de 3,3 V antes de chegar ao GPIO21. A fotorresistência forma um divisor com uma resistência de 10 kΩ, ligado ao GPIO1: com mais luz, a tensão sobe. Os LEDs do corredor (GPIO14) e do quarto (GPIO12) têm cada um uma resistência de 220 Ω em série.

### no3

![Esquema de ligações do no3](Img/no3_esquema.png)

O módulo de luz digital é alimentado a 3,3 V e a sua saída liga ao pino D27. O PIR HC-SR501 é alimentado a 5 V pelo pino VIN da placa e a sua saída liga ao pino D26. O LED vermelho liga ao D18 através de uma resistência de 220 Ω, com o cátodo a GND.

### no4

![Esquema de ligações do no4](Img/no4_esquema.png)

O módulo de fotorresistência é alimentado a 3,3 V e a sua saída digital DO liga ao pino D34. O PIR HC-SR501 é alimentado a 5 V pelo pino VIN da placa e a sua saída OUT liga ao pino D27. O LED liga ao D5 através de uma resistência de 220 Ω, com o cátodo (perna curta) a GND.

### Maquete (no5)

![Esquema de ligações da maquete](Img/maquete_esquema.png)

Os dois PIR HC-SR501 são alimentados a 5 V. A saída do PIR da sala liga ao D27 e a do quarto ao D25. O BH1750, o ecrã OLED e o INA219 partilham o barramento I2C, com SDA no D21 e SCL no D22, e são alimentados a 3,3 V. O INA219 tem o Vin+ ao 3,3 V e o Vin- às duas resistências de 220 Ω, uma por LED, por isso mede o consumo dos dois LEDs em conjunto. Os cátodos dos LEDs ligam ao D18 (sala) e ao D19 (quarto), e os LEDs acendem com o pino a nível baixo, pelo que o firmware inverte o PWM.

## 8. Atividades realizadas

| Data | Atividade | Responsável |
|---|---|---|
| 19/10 a 24/10 | Nós de teste | Todos |
| 21/10 | Servidor a receber dados e primeiro envio real do no1 | Luís Carvalho |
| 24/10 a 01/11 | Instalação dos nós nas casas do grupo | Todos |
| 27/10 | Manutenção do servidor com mais de uma hora e meia de leituras guardadas no no1 e enviadas depois, sem duplicados | Luís Carvalho |
| 27/10 a 13/11 | Requisitos e UML | Todos |
| 28/10 a 25/11 | API REST, base de dados e HTTPS, com token por nó e cópia de segurança diária | Luís Carvalho |
| 29/10 a 28/11 | Dashboard com casas por país, gráfico de 24 horas, consumo e poupança, alertas de comunicação e início de sessão | Francisco Maia |
| 31/10 | No4 instalado em casa e a enviar dados | Ricardo Siqueira |
| 01/11 | Radar LD2410C e INA219 no no1, com a medição da corrente do LED | Luís Carvalho |
| 01/11 | No2 instalado em casa: PIR no corredor e ultrassom por cima da porta do quarto | Francisco Maia |
| 01/11 a 18/12 (em curso) | Preparação dos dados para a IA: aquisição, validação do histórico, energia por hora e meteorologia | Diego Silva |
| Novembro | Testes do servidor, 38 dos 53 planeados, registados em `backend/TESTES.md` | Luís Carvalho |
| 07/11 a 21/11 | Plano de testes e modelo de registo de resultados (`Documentacao/tests`), alinhado com os requisitos funcionais e não funcionais a 21/11 | Ricardo Siqueira |
| 08/11 | Atualização do servidor (Ubuntu 24.04 e Docker) | Luís Carvalho |
| 10/11 | Revisão da especificação de requisitos: utilizadores e histórias de utilizador | Ricardo Siqueira |
| 18/11 a 19/11 | Falha de Wi-Fi no no2 usada como teste de recuperação: 16 h 33 min sem ligação e 2957 leituras por divisão enviadas depois, sem perdas nem buracos | Francisco Maia e Luís Carvalho |
| 26/11 | Nó da maquete (no5) criado na base de dados e firmware preparado | Diego Silva e Luís Carvalho |
| 28/11 | Esquema de ligações do no2 | Francisco Maia |
| 29/11 | Firmware da maquete com duas divisões (sala e quarto), a enviar ao servidor | Diego Silva e Luís Carvalho |

## 9. Alterações à proposta e justificação

| Na 1.ª entrega | No protótipo | Porquê |
|---|---|---|
| Radar mmWave (LD2410C) em avaliação para detetar pessoas paradas | Radar LD2410C no no1, montado a 1/11, e sensor ultrassónico HC-SR04 por cima da porta do quarto do no2 e sensores PIR nos no3 e no4 | A diversidade de sensores dá-nos dados de vários tipos para a IA. O radar e o ultrassom detetam uma pessoa imóvel, a menos de 130 cm no caso do ultrassom |
| Maquete de cartão para a demonstração de 30/11 | Maquete de duas divisões (no5), usada na demonstração | Permite mostrar ao vivo o controlo da luz em duas divisões. Os nós das casas continuam a recolher os dados que alimentam a IA |
| INA219 para medir o consumo da iluminação | INA219 no no1 e na maquete. Estimativa pela intensidade do LED nos restantes | A medição do no1 serve de referência e permite validar a estimativa nos outros nós |
| Ecrã OLED de 0,96" no nó | OLED no no1 e ecrã tátil de 7" (ESP32-S3) previsto para a fase 2 | O OLED mostra o estado do nó e o ecrã de 7" mostra o estado da casa toda, ligado por Wi-Fi ao servidor |
| Dashboard com cartões por nó | Casas desenhadas e agrupadas por país | Lê-se de relance e separa as casas de Portugal e da Suíça, com a hora local de cada uma |

## 10. Planeamento e calendarização

### Entregas

| Data | Entrega | UC | Estado |
|---|---|---|---|
| 27 out. 2026 | Proposta inicial e apresentação | SD e IoT | Entregue |
| 13 nov. 2026 | Especificação de requisitos | ES | Entregue |
| 14 nov. 2026 | Funcionalidades, sensores e atuadores | IoT | Entregue |
| 30 nov. 2026 | Protótipo funcional e apresentação | SD | Esta entrega |
| 18 dez. 2026 | Planeamento do modelo preditivo | IA | Por fazer |
| 9 jan. 2027 | Estrutura da base de dados e protocolo REST | IoT | Por fazer |
| 15 jan. 2027 | Plano e validação de testes | ES | Por fazer |
| 29 jan. 2027 | Modelo preditivo | IA | Por fazer |
| 1 fev. 2027 | Entrega final | Todas | Por fazer |
| 1 e 2 fev. 2027 | Apresentações finais | IoT e SD | Por fazer |



### Plano de trabalho

```mermaid
gantt
    title SmartLight AI: plano de trabalho
    dateFormat YYYY-MM-DD
    axisFormat %d/%m

    section Planeamento
    Proposta inicial                  :done, p1, 2026-10-13, 2026-10-27
    Requisitos e UML                  :done, p2, 2026-10-27, 2026-11-13

    section Nós
    Nós de teste                      :done, n1, 2026-10-19, 2026-10-24
    Nós instalados nas casas          :done, n2, 2026-10-24, 2026-11-01
    Maquete de duas divisões          :active, n3a, 2026-11-26, 2026-11-30
    Fila de leituras na flash         :n3, 2026-12-01, 2027-01-09

    section Servidor
    API REST e base de dados          :done, s1, 2026-10-28, 2026-11-25
    Dashboard                         :done, s2, 2026-10-29, 2026-11-28
    Protótipo funcional               :milestone, m2, 2026-11-30, 0d

    section IA
    Preparação dos dados              :active, i1, 2026-11-01, 2026-12-18
    Treino e avaliação                :i2, 2026-12-18, 2027-01-29

    section Integração e testes
    Previsões e meteorologia no dashboard :t1, 2026-12-15, 2027-01-20
    Plano e validação de testes       :t2, 2026-11-20, 2027-01-15
    Relatório final, vídeos e poster  :t3, 2027-01-10, 2027-02-01
    Entrega final                     :milestone, m3, 2027-02-01, 0d
```

### O que falta até à entrega final

| Área | Trabalho |
|---|---|
| IA | Treinar e avaliar os modelos; publicar a previsão das 24 horas seguintes para o dashboard |
| Dashboard | Meteorologia do dia e da semana; escolha do período do histórico; fim de sessão após 30 min sem atividade; previsões e alertas de consumo |
| Nós | Guardar a fila de leituras na flash do nó, para não perder dados em cortes de Wi-Fi muito longos |
| Testes | Fazer os testes do servidor que faltam; plano e validação de testes de ES |

### Distribuição de tarefas

| Área | Responsável | Apoio |
|---|---|---|
| Maquete e firmware dos nós | Todos | |
| Servidor, API e base de dados | Luís Carvalho | |
| Dashboard | Francisco Maia | |
| Módulo de IA | Diego Silva | |
| Infraestrutura, segurança e plano de testes | Ricardo Siqueira | Francisco Maia |
| Requisitos, UML e testes | Todos | |

### Riscos

| Risco | Probabilidade | Impacto | Medidas | Ponto de situação |
|---|---|---|---|---|
| Poucos dados para treinar e avaliar o modelo | Média | Alto | Começar a recolha cedo, nas casas do grupo, e comparar o modelo com uma previsão simples | Recolha desde 21/10, com as 4 casas a enviar desde 31/10 |
| Nós desligados ou sensores mal calibrados | Média | Médio | Registar paragens e ajustes de cada nó | O dashboard mostra as casas sem comunicação. A calibração do no2 está registada num diário de bordo |
| Dados de presença em casas reais | Alta | Médio | Consentimento de quem vive em cada casa e acesso aos dados só pelo grupo | Dados acessíveis só com chave ou sessão. Localização guardada ao nível da localidade |
| Avaria de hardware | Média | Médio | Ter uma placa de reserva e guardar fotografias e vídeos dos testes | Sem avarias até agora |
| Elemento do grupo sem disponibilidade | Média | Alto | Tarefas pequenas, cada componente acompanhado por dois elementos | Mantém-se |
| Funcionalidades a mais para o tempo disponível | Alta | Alto | Fechar primeiro o controlo local, o envio e a consulta dos dados | Base fechada. Extras passaram para a fase 2 |
| Credenciais ou tokens publicados no Git | Média | Alto | `.gitignore`, só ficheiros de configuração de exemplo e revisão antes de cada publicação | Verificado no teste T29: nenhuma credencial no histórico do repositório |
