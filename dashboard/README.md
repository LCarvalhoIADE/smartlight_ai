# Dashboard

Página web onde se consulta o estado da iluminação de cada casa. Funciona no computador e no telemóvel (testada a 360 píxeis de largura, sem deslocamento horizontal).

## O que mostra

- **Resumo no topo:** três cartões com as casas a comunicar, as divisões com luz acesa e os países monitorizados.
- **Filtro por país:** Todas, Portugal ou Suíça.
- **Modo demonstração:** um botão na barra lateral troca entre os dados reais e os dados de exemplo, sem mexer no `config.php`. Serve para a apresentação.
- **Registo de clientes** (RF01): cada cliente cria a conta com o código da sua casa e só vê essa casa. Os administradores do `config.php` veem todas.
- **Previsão para amanhã:** no detalhe da divisão, o total previsto e um gráfico das 24 horas, lidos no formato do contrato de previsões da IA (`ai/docs/contrato_previsoes.md`). A previsão só aparece se o `data_alvo_local` for o dia de amanhã no fuso do nó. Se a emissão das 20h falhar e o servidor devolver uma previsão antiga, o cartão diz que ainda não há previsão para amanhã e para que dia é a mais recente, em vez de a mostrar como sendo de amanhã. Antes das 20h explica que a previsão de amanhã ainda não saiu. Sem previsão no servidor aparece «Ainda não há previsão»; no modo demonstração usa uma previsão de exemplo.
- **Fim de sessão por inatividade** (RF05): a sessão termina ao fim de 30 minutos sem interação (a atualização automática não conta). O limite muda-se no `config.php` com `inatividade_s`.
- **Início de sessão** (RF02, RF03): só se vê o painel depois de entrar, e a ligação «Sair» termina a sessão.
- **A lista das casas sem comunicação** (RF40), no topo da página, com o tempo decorrido desde a última leitura.
- **As casas agrupadas por país**, com a bandeira e a hora local de cada país.
- **Cada casa como um desenho**, com telhado, chaminé e paredes numa cor própria. Cada divisão é uma sala do desenho, que fica amarela com a intensidade do LED: apagada a 0 %, amarelo forte a 100 %.
- **Em cada divisão:** o nome, a intensidade do LED e um ponto no canto quando há presença.
- **O estado da comunicação de cada casa:** «A comunicar» (círculo cheio) ou «Sem comunicação há X min» (quadrado vazio, a vermelho). O estado nunca é indicado só pela cor. Uma casa fica sem comunicação quando passa mais tempo sem enviar leituras do que o valor de `offline_s` (60 s por omissão).
- **Divisões paradas:** as divisões sem leituras há mais de 24 horas ficam escondidas. Se a casa estiver toda parada, mostra-se tudo, esbatido, para se ver que está offline.
- **O detalhe da divisão escolhida** (carregando na sala do desenho, ou com o teclado):
  - os valores da última leitura: presença, LED, luz ambiente e modo;
  - um gráfico das últimas 24 horas com a presença, o LED e a luz ambiente, com as horas na hora local da casa;
  - o consumo de hoje e a poupança.
- **A luz ambiente no formato de cada sensor:** em lux, em percentagem (sensores analógicos, 0 a 4095) ou claro/escuro (sensores digitais, em que 1 = escuro).
- A página atualiza-se sozinha a cada 15 segundos, ao mesmo ritmo a que os nós enviam leituras.

## Consumo e poupança

O consumo conta desde a meia-noite, na hora local da casa. Cada leitura conta durante o tempo até à leitura seguinte, no máximo 60 s, para que uma falha de comunicação não conte como luz acesa.

- **No nó 1:** potência = 3,3 V × corrente medida pelo INA219.
- **Nos outros nós:** potência estimada = 17,9 mW × intensidade do LED / 100.
- **Poupança (RF26):** diferença entre o consumo que a luz teria a 100 % durante o tempo em que esteve acesa e o consumo registado. O tempo com a luz apagada não entra na comparação.

## Ficheiros

| Ficheiro | Função |
|---|---|
| `index.php` | Estrutura da página: cabeçalho, zona das casas e painel de detalhe. |
| `login.php` e `logout.php` | Início e fim de sessão. |
| `registo.php` | Criação de conta de cliente (RF01): email, palavra-passe com pelo menos 8 caracteres e o código da casa entregue pelo instalador. A conta fica ligada só a essa casa. |
| `privado/` | Guarda as contas criadas no registo (`contas.php`). Não vai para o Git e não é acessível pelo browser. |
| `modo.php` | Liga e desliga o modo demonstração (dados de exemplo) só para a sessão atual, a partir do botão da barra lateral. |
| `inc/auth.php` | Controla a sessão e protege a página e os pedidos de dados. |
| `dados.php` | Pede os dados à API do servidor e devolve-os à página em JSON (`?o=estado`, `?o=nos`, `?o=historico` ou `?o=previsao`). |
| `exemplo.php` | Dados inventados com as casas e divisões reais (nós 1 a 4) e a maquete (nó 5), para testar sem servidor. A maquete não entra nas contagens dos cartões de resumo. |
| `assets/painel.js` | Desenha as casas, o detalhe, o gráfico e o consumo, e atualiza a página. |
| `assets/style.css` | Aspeto da página. Paleta azul, com o amarelo só onde há luz acesa. |
| `config.php.example` | Modelo da configuração. |

## De onde vêm os dados

O dashboard não acede diretamente à base de dados. O `dados.php` faz três pedidos ao servidor, enviando a chave de leitura no cabeçalho `X-Chave`:

| Pedido da página | API do servidor | Para quê |
|---|---|---|
| `dados.php?o=nos` | `nos.php` | País, fuso horário e tipo de sensor de cada casa |
| `dados.php` (estado) | `ultimas.php?por_divisao=1` | Última leitura de cada divisão |
| `dados.php?o=historico` | `historico.php` | Leituras das últimas 24 horas de uma divisão (até 10 000) |

A chave fica só no servidor do dashboard: o browser nunca a vê.

## Configuração

1. Copiar `config.php.example` para `config.php`. Este ficheiro não vai para o repositório.
2. Preencher `url_base` com o endereço do servidor (sem barra no fim) e `chave` com a chave de leitura.
3. Em `utilizadores`, trocar o valor de exemplo pelo hash da palavra-passe, gerado com `php -r "echo password_hash('PALAVRA_PASSE', PASSWORD_DEFAULT);"`.
4. Em `codigos_casas`, definir um código para cada casa. É o código que o instalador entrega ao cliente para ele criar a conta em `registo.php`.
5. Pôr `exemplo` a `false` para ver os dados reais. No modelo vem a `true`, que mostra dados inventados e serve para testar sem servidor.
6. Para testar no PC: `php -S localhost:8000 -t dashboard`, a partir da pasta do repositório.

A disposição das divisões dentro de cada casa está em `PLANTAS`, no início do `painel.js`. As divisões que não estão lá são arrumadas automaticamente.

## Tecnologia

- PHP no servidor, para fazer os pedidos à API.
- HTML, CSS e JavaScript na página, sem frameworks. As casas são desenhadas em SVG.
- Chart.js para o gráfico, carregado a partir de uma CDN.
- Tipos de letra Fraunces e Atkinson Hyperlegible (Google Fonts).

## Ainda falta

- A escolha do período do histórico (RF15): por agora, só as últimas 24 horas.
- O consumo medido da maquete (nó 5): por agora é estimado pela intensidade do LED, como nos nós 2, 3 e 4.
- A meteorologia e os alertas. As previsões da IA esperam pelo endpoint `previsoes.php` no servidor.
- A disposição real das divisões das casas 1, 3 e 4 em `PLANTAS`.

## Estado

Em desenvolvimento. A primeira versão foi apresentada com o protótipo, a 30 de novembro de 2026.