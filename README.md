# SmartLight AI

Licenciatura em Engenharia Informática · IADE · Universidade Europeia · 2026/2027

Projeto PBL do 5.º semestre, grupo g04.

Autores: Diego Silva, Francisco Maia, Luís Carvalho e Ricardo Siqueira

Unidades curriculares:
- Sistemas Distribuídos (Pedro Rosa)
- Computação Física e IoT (Alexandre Pereira)
- Engenharia de Software (Carla Pereira)
- Inteligência Artificial (João Monge)

## Objetivo

O SmartLight AI é um projeto de iluminação inteligente para casa. O sistema:

- deteta presença e mede a luz ambiente através de nós ESP32, instalados em divisões de várias casas;
- acende a luz quando é necessária e ajusta a intensidade em função da luz natural, através de PWM, mesmo sem ligação à rede;
- mede o consumo da iluminação num nó de referência e estima o consumo nos restantes;
- envia as leituras por REST, sobre HTTPS, para um servidor com uma base de dados MySQL;
- permite consultar o estado da iluminação, o histórico e o consumo num dashboard web;
- vai usar IA para prever o consumo da iluminação e gerar alertas, o que está em desenvolvimento.

## Estado do projeto

Na 2.ª entrega, a 30 de novembro de 2026, o protótipo está a funcionar. Quatro nós em casas do grupo, três em Portugal e um na Suíça, enviam leituras a cada 15 segundos para o servidor na cloud. O servidor guarda-as em MySQL e o dashboard mostra o estado, o histórico e o consumo. A preparação dos dados para a IA está em curso e os modelos ficam para a fase 2. Para a demonstração há ainda uma maquete de duas divisões.

## Arquitetura

![Arquitetura](Documentacao/1aEntrega/Img/Arquitetura.png)

O controlo da iluminação é feito no próprio nó, sem depender do Wi-Fi ou do servidor. Quando não há ligação à Internet, as leituras ficam guardadas no nó e são enviadas quando a ligação é restabelecida.

O dashboard consulta os dados através da API. Para gerar previsões de consumo, o módulo de IA irá combinar as leituras dos nós com dados meteorológicos da Open-Meteo.

## Tecnologias

- Nós: ESP32 e ESP32-S3, programados em C++ com Arduino IDE
- Comunicação: REST sobre HTTPS, com dados em JSON
- Servidor: PHP 8 e MySQL, em Docker, com Caddy como proxy HTTPS
- Dashboard: PHP, HTML, CSS e JavaScript, com Chart.js
- IA: Python, com pandas e scikit-learn
- Dados meteorológicos: Open-Meteo

## Documentação

- [Relatório da 2.ª entrega](Documentacao/2aEntrega/README.md)
- [Relatório da 1.ª entrega](Documentacao/1aEntrega/README.md)
- [Plano de testes](Documentacao/tests/plano_de_testes.md) e [resultados](Documentacao/tests/resultados.md)
- [Servidor e API](backend/README.md), [base de dados](database/README.md) e [infraestrutura](infra/README.md)
- [Módulo de IA](ai/README.md)
