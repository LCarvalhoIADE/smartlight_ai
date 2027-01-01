# Engenharia de Software — Componente de IA

## 1. Objetivo e âmbito

Preparar as leituras dos nós e prever a energia horária da iluminação
para o dia civil local seguinte. A preparação admite previsões
meteorológicas elegíveis. A experiência inicial com os três métodos
no no1 usou apenas a hora local e o histórico energético.

Responsável pela IA: Diego Silva.

Esta componente inclui a preparação dos dados, o treino, a avaliação,
a persistência do Random Forest, a geração em memória, a exportação horária,
a conversão para JSON e o envio simulado.
O servidor já dispõe de `previsoes.php`. A publicação de previsões reais
pela IA e a validação no dashboard continuam pendentes. O servidor,
a base de dados e o dashboard permanecem sob responsabilidade dos
respetivos elementos do grupo.

Os identificadores deste documento são provisórios e devem ser
alinhados com os requisitos gerais do projeto.

### Horizonte funcional e fases do desenvolvimento

Cada previsão identifica o nó e a divisão ou o conjunto de circuitos
abrangido pela medição.

O baseline e a previsão conjunta exigem uma emissão às 20h locais.
O agendamento operacional das previsões energéticas continua pendente.

O período previsto começa à meia-noite local seguinte à emissão
e termina na meia-noite local posterior. Pode conter 23, 24 ou
25 intervalos horários devido às mudanças de hora legal.

Os instantes são representados internamente em UTC.
O calendário, a emissão e o dia alvo respeitam o fuso de cada nó.

A **Fase 1 encerrou em 02/12/2026** no âmbito validado. Abrangeu
aquisição, validação, preparação energética, meteorologia,
disponibilidade temporal, configurações históricas, preparação
das entradas e associação posterior dos alvos.

Em **01/01/2027**, a **Fase 2 está em desenvolvimento**. Ao primeiro
ensaio técnico do baseline histórico, da Regressão Linear e do Random
Forest seguiu-se uma avaliação temporal com várias emissões da sala do
no1. A secção 5 distingue as validações V1 e V2, a seleção experimental
do Random Forest, o ajuste final, o teste de 07 a 13/12/2026 e a
verificação da persistência. A avaliação preditiva usa o erro absoluto
médio (MAE) em mWh. O passo 6.1 verificou a compatibilidade das
previsões meteorológicas reais dos cinco nós com o seletor. O ganho
preditivo da meteorologia continua por medir.
O passo 6.2 verificou o [envio simulado](#envio-simulado) de previsões
energéticas com dados sintéticos e respostas em memória.
O diagnóstico da geração operacional no passo 6.3 identificou a
necessidade de separar a emissão nominal da conclusão do cálculo e a
confirmação histórica da configuração ativa.
Nos passos 6.4 a 6.6, o [ensaio semanal sintético](#ensaio-semanal-sintético)
ligou a verificação da configuração ativa à geração do dia seguinte,
à conversão para Wh e à confirmação simulada. A natureza `operacional`
identifica as regras temporais aplicadas pelo gerador. A aprovação
para uso na instalação e a autorização de publicação continuam pendentes.

A geração de entradas e alvos não comprova suficiência estatística
para treino nem calibração física das medições e estimativas.

Quando uma medição elétrica abrange várias divisões, o resultado
deve preservar esse âmbito. No no5, a corrente conjunta corresponde
ao total da iluminação da sala e do quarto, não ao consumo
individual da sala onde o valor é transportado.

## 2. Requisitos funcionais

| ID | Requisito | Estado |
|---|---|---|
| RF-IA-01 | Ler leituras de JSON local ou TSV com seleção do nó | Implementado |
| RF-IA-02 | Validar campos obrigatórios e regras de valores | Implementado parcialmente |
| RF-IA-03 | Rejeitar duplicados por no_id, divisao e ts | Implementado |
| RF-IA-04 | Ordenar leituras e acrescentar data_utc | Implementado |
| RF-IA-05 | Exportar as leituras preparadas para CSV | Implementado |
| RF-IA-06 | Sinalizar possíveis interrupções e produzir resumos horários | Implementado para o no3; não comprova cobertura completa |
| RF-IA-07 | Obter meteorologia e associá-la por localização e hora | Preparação e cruzamento iniciais do no3 preservados; aquisição por nó e cruzamento com alvos posteriormente implementados; distinguir meteorologia histórica de previsão disponível na emissão |
| RF-IA-08 | Comparar referência histórica da mesma hora local, Regressão Linear e Random Forest | Três métodos implementados. Random Forest selecionado como candidato experimental antes do teste final do no1 |
| RF-IA-09 | Avaliar previsões com MAE e separação temporal | Primeiro ensaio e avaliação ampliada concluídos, com validações V1 e V2 e teste final de 07 a 13/12/2026 |
| RF-IA-10 | Enviar previsões para a API do projeto | Parcialmente implementado. Conversão para Wh e envio simulado verificados para exemplos locais e operacionais. Faltam a publicação autenticada em `previsoes.php`, a consulta da emissão e a validação no dashboard |
| RF-IA-11 | Calcular energia por hora UTC a partir de corrente medida, tensão assumida e intervalos reais, registando cobertura e âmbito elétrico | Implementado e verificado com no1; função específica acrescentada para o total da iluminação do no5 |
| RF-IA-12 | Adquirir histórico por nó e período através da API, com autenticação X-Chave, paginação e gravação local protegida | Implementado; utilizado nas aquisições dos diferentes nós |
| RF-IA-13 | Validar o histórico da API e apresentar intervalos, cobertura temporal e informação de receção por divisão | Implementado; compatível com históricos antigos sem recebido_ts |
| RF-IA-14 | Estimar energia por PWM, com potência de referência explícita por divisão | Implementado; resultados identificados como estimativas |
| RF-IA-15 | Selecionar alvos horários com energia válida e cobertura completa | Implementado para corrente medida com tensão assumida e estimativa por PWM |
| RF-IA-16 | Selecionar previsões meteorológicas do mesmo nó e dia alvo, disponíveis até ao corte | Seleção padrão verificada. O seletor aceitou as cinco aquisições automáticas ECMWF de 29/12 e excluiu as recuperações retrospetivas. Regularidade diária por confirmar |
| RF-IA-17 | Selecionar leituras históricas disponíveis na emissão e recalcular a energia respeitando as lacunas | Implementado |
| RF-IA-18 | Preparar entradas por hora futura e associar alvos apenas posteriormente | Implementado; caso integrado verificado no no3 |
| RF-IA-19 | Verificar a configuração histórica aplicável aos pontos utilizados | Implementado para configurações explicitamente fornecidas |
| RF-IA-20 | Verificar a identidade física, a vigência da declaração ativa e a continuidade com a configuração histórica | Implementado em memória para no1/sala/v1. Verificado com declarações sintéticas |
| RF-IA-21 | Gerar o calendário do dia seguinte com corte dos sensores, emissão nominal e tempos de processamento distintos | Implementado em memória para no1/sala/v1. Verificado com relógio controlado e estimador fictício. Execução diária real pendente |

A revisão documental do passo 6.6.1-A (REV-07) liga RF-IA-20 e RF-IA-21
ao diagnóstico da geração operacional do passo 6.3. Estes identificadores
são provisórios até ao alinhamento com os requisitos gerais do projeto.

RF-IA-02 exige oito campos comuns ao JSON e ao TSV.
hora é opcional; luz_raw e luz_pct podem ser nulos.

A preparação verifica o nó esperado, a divisão, o timestamp,
a presença e os limites das percentagens.

O importador TSV verifica a estrutura e converte os tipos,
rejeitando luminosidade não numérica ou não finita.
Valores negativos são preservados na importação para análise posterior.

A validação continua parcial: as regras físicas de luz_raw,
os valores permitidos de modo e a interpretação de hora ainda
não estão completamente validados.

### Disponibilidade e configuração histórica

A validação estrutural de um histórico não equivale à comprovação
de que as suas leituras estavam disponíveis numa emissão passada.

O campo ts identifica o instante da medição.
O campo recebido_ts identifica a primeira inserção no servidor,
em segundos Unix UTC, segundo confirmação do responsável pelo servidor.
Os duplicados mantêm o instante original de inserção.

Históricos sem recebido_ts continuam aceites para análise histórica.
A disponibilidade dessas leituras permanece desconhecida;
não se preenche recebido_ts a partir de ts.

Na seleção das entradas, exige-se:

ts <= recebido_ts <= corte

Os motivos de exclusão são apresentados e o histórico original
é preservado.

A configuração histórica é fornecida explicitamente, com identificação,
período, sensores, âmbito elétrico e referências energéticas.
A sua verificação não descobre automaticamente alterações de hardware
nem comprova calibração.

Os alvos futuros são tratados separadamente.
O corte da emissão aplicado às entradas não é aplicado aos alvos
utilizados posteriormente na avaliação.

## 3. Requisitos não funcionais

| ID | Tema | Critério |
|---|---|---|
| RNF-IA-01 | Privacidade | Manter dados reais, credenciais, ambiente virtual, modelo binário e respetivo SHA-256 fora do Git |
| RNF-IA-02 | Integridade | Preservar os originais e a entrada da função `preparar`. Impedir a substituição do modelo e verificar a sua integridade antes do carregamento |
| RNF-IA-03 | Reprodutibilidade | Registar dependências e comandos, preservar a configuração e a ordem dos preditores e verificar as previsões após recuperação |
| RNF-IA-04 | Manutenção | Separar código, testes, dados e resultados |
| RNF-IA-05 | Testabilidade | Verificar preparação, previsão, treino, avaliação, persistência, conversão e envio simulado com testes automáticos e dados fictícios |
| RNF-IA-06 | Avaliação | Separar treino, validação e teste por ordem temporal, evitando informação futura |
| RNF-IA-07 | Robustez | Tratar falhas de rede e respostas inválidas nas aquisições e integrações |

Os critérios de desempenho, disponibilidade e MAE aceitável
ainda precisam de ser definidos e justificados.

### Aplicação dos critérios na Fase 1

A aquisição do histórico utiliza o cabeçalho X-Chave.
A chave é solicitada de forma oculta ou obtida da variável de ambiente
prevista pelo módulo. Não é incluída no URL nem no código versionado.

Os testes automáticos das aquisições utilizam respostas fictícias.
As consultas reais são verificações manuais de integração,
documentadas separadamente.

A paginação do histórico utiliza OFFSET. Alterações na base de dados
durante a consulta podem afetar a consistência das páginas.
Não existe garantia de uma fotografia imutável do histórico.

O módulo de aquisição do histórico não implementa retoma
nem repetição automática dos pedidos.

A preservação das fontes deve ser distinguida da proteção dos destinos.
Alguns scripts iniciais substituem os seus CSV de saída.
Os módulos posteriores introduziram proteção contra substituição
nos respetivos fluxos. O comportamento é documentado por módulo.

A contagem de testes aprovados não comprova precisão física,
qualidade preditiva ou aptidão automática do dataset para treino.

## 4. Arquitetura atual

Entrada local:
- ai/data/raw/no3_amostra.json

Preparação:
- ai/src/preparar_dados.py
- Valida e ordena as leituras, acrescentando data_utc.
- Produz ai/data/processed/no3_preparado.csv.
- O CSV é substituído em cada execução.

Análise de qualidade:
- ai/src/analisar_qualidade.py
- Reutiliza a função preparar.
- Apresenta totais, período em UTC, nulos e intervalos por nó e divisão.
- Sinaliza intervalos superiores a 30 segundos, com limite configurável.
- Apresenta os resultados no terminal, sem gerar outro ficheiro.

Testes:
- ai/tests/test_preparar_dados.py
- ai/tests/test_analisar_qualidade.py

Agregação horária:
- ai/src/agregar_por_hora.py
- Reutiliza a validação da função preparar.
- Agrupa por nó, divisão e hora UTC.
- Calcula contagens, proporção de presença e médias de LED e luminosidade.
- Preserva luminosidade nula quando não existem valores disponíveis.
- Por defeito, produz ai/data/processed/no3_historico_por_hora.csv.
- Com --amostra, produz ai/data/processed/no3_por_hora.csv.

A proporção de presença corresponde à proporção de leituras com
presença, não diretamente à duração de ocupação.

As médias desta agregação não são ponderadas pelo tempo entre
leituras. Não substituem a integração energética com intervalos reais.

A contagem de leituras, isoladamente, não comprova cobertura completa,
sobretudo quando a cadência de recolha varia.

Testes da agregação:
- ai/tests/test_agregar_por_hora.py

Histórico local:
- ai/data/raw/leituras.tsv
- Importado por ai/src/importar_leituras.py.
- O importador permite selecionar o nó.
- Os comandos de análise e agregação selecionam atualmente no3.
- A análise e a agregação usam TSV por defeito e JSON com --amostra.
- A agregação do histórico produz:
  ai/data/processed/no3_historico_por_hora.csv.
- A agregação com --amostra mantém:
  ai/data/processed/no3_por_hora.csv.
- numero_leituras_luz_raw indica quantos valores não nulos existem
  em cada grupo, sem garantir validade física.

Testes do importador:
- ai/tests/test_importar_leituras.py

Todos os scripts preservam os ficheiros originais.
O main de preparar_dados.py continua a exportar apenas a amostra JSON.
Preparação meteorológica:
- ai/src/preparar_meteorologia.py
- Lê o JSON local obtido manualmente da Open-Meteo.
- Verifica unidades, tipos, limites e sequência horária em UTC.
- Preserva valores nulos e os timestamps da fonte.
- Produz ai/data/processed/no3_meteo_2026-10-24_2026-10-30_horario.csv.
- A execução atual verifica o período específico de 24–30/10/2026.
- Não processa a componente diária.

Cruzamento meteorológico:
- ai/src/cruzar_meteorologia.py
- Reutiliza importação, agregação e preparação meteorológica em memória.
- Utiliza as variáveis instantâneas no início da hora do resumo.
- Utiliza precipitação e radiação do timestamp seguinte, que descrevem
  a hora anterior da fonte.
- Regista meteo_instante_utc e meteo_fim_intervalo_utc para rastreabilidade.
- Rejeita horas necessárias em falta, duplicados e nós diferentes de no3.
- Preserva resumos parciais e valores nulos.
- Produz ai/data/processed/no3_historico_com_meteorologia.csv.

Testes:
- ai/tests/test_preparar_meteorologia.py
- ai/tests/test_cruzar_meteorologia.py

Os módulos iniciais preparar_meteorologia.py e cruzar_meteorologia.py
não fazem pedidos de rede. Na validação inicial, a associação
da localização ao no3 foi manual.

Posteriormente foram acrescentados módulos de aquisição meteorológica
por nó, descritos na evolução da arquitetura abaixo.
A meteorologia inicial de outubro continua associada ao no3
e não deve ser reutilizada automaticamente para outras instalações.

Cálculo energético horário

- Módulo `ai/src/calcular_energia.py`.
- Testes em `ai/tests/test_calcular_energia.py`.
- Entrada local `ai/data/raw/no1_historico_2026-11-02.json`.
- Saída local `ai/data/processed/no1_energia_2026-11-02.csv`.
- Calcula potência em mW multiplicando corrente em mA pela tensão em V.
- Integra a potência pelo método dos trapézios.
- Divide os intervalos nas fronteiras horárias UTC, interpolando
  a potência nas extremidades de cada segmento.
- Exporta energia em mWh e Wh, segundos integrados e excluídos,
  proporção de cobertura, tensão assumida e limite utilizado.
- Preserva o ficheiro de entrada e os valores de corrente.
- Na versão inicial, o CSV de saída era substituído.
- A versão posteriormente testada recusa substituir um destino existente,
  exige um CSV dentro de ai/data/processed e utiliza criação exclusiva.
- Esta alteração preserva os resultados anteriores sem modificar
  o método de integração.

### Evolução da arquitetura durante a Fase 1

Os módulos seguintes complementam a preparação inicial.
Não eliminam os exemplos, os resultados históricos ou as limitações
dos módulos anteriormente descritos.

#### Aquisição e validação do histórico

- adquirir_historico.py recebe nó e intervalo de dias UTC.
- Percorre as páginas da API e preserva os metadados e as leituras.
- validar_historico.py verifica estrutura, identificação, duplicados,
  timestamps, período e continuidade temporal por divisão.
- A validação caracteriza recebido_ts ausente, nulo ou disponível
  e assinala chegadas anteriores à medição.
- Não aplica, por si só, a seleção para uma emissão.
- Cobertura temporal não equivale a cobertura energética.

#### Estimativa, cobertura e seleção energética

- estimar_energia_pwm.py processa uma divisão explícita.
- Utiliza potencia_referencia_mW × led_pct / 100.
- Não cria medições de corrente nem altera corrente_ma.
- A potência de referência é assumida e fica registada no resultado.
- analisar_cobertura_energia.py apresenta cobertura diária e horária.
- preparar_alvo_energia.py seleciona horas com 3 600 segundos integrados
  e energia válida, preservando zero quando existe cobertura completa.
- Horas parciais ou sem cobertura não são preenchidas.
- As referências não aplicáveis permanecem vazias.

As origens energéticas são identificadas por:

- corrente_medida_tensao_assumida;
- estimativa_pwm_potencia_assumida.

#### Meteorologia histórica e prevista

- adquirir_meteorologia.py permite obter meteorologia histórica
  utilizando a localização associada ao nó.
- cruzar_alvo_meteorologia.py associa os alvos horários à meteorologia
  histórica, preservando identificação, origem energética e lacunas.
- adquirir_previsao_meteorologica.py preserva uma aquisição de previsão
  para o dia civil seguinte no fuso do nó.
- selecionar_previsao_meteorologica.py verifica a elegibilidade
  para uma emissão, considerando nó, dia alvo, corte e idade.
- Uma aquisição posterior ao corte não é utilizada retrospetivamente.
- Meteorologia histórica não substitui previsões em falta.

Os alinhamentos temporais das variáveis meteorológicas continuam
a respeitar o significado dos timestamps da fonte.

No modo padrão, o seletor aceitou `automatica_no1.json` da Forecast
API (`padrao_da_api`) para a emissão de 22/12/2026
às 20h UTC e o dia-alvo 23/12 em `Europe/Lisbon`. A disponibilidade
declarada às 17:30:03.447177 UTC ficou dentro da janela de 08h00 a
19h55 UTC. Foram aceites 25 instantes para 24 intervalos. Uma amostra
não comprova a continuidade diária.

Com `--ecmwf`, o seletor verifica a execução `ecmwf_ifs` das 06h UTC
do dia anterior ao dia-alvo na Single Runs API. Verifica também o
horizonte até à meia-noite final, necessária para a precipitação e a
radiação da última hora. Em Python, `ecmwf=True` propaga a opção de
`preparar` para `associar` e `selecionar`, sem misturar as duas fontes.

- **Recuperação.** Em `recuperado_no1.json`, a execução de 10/12/2026
  às 06h UTC destinava-se a 11/12. O atraso assumido de oito horas
  explica as 14h UTC nos campos de consulta e disponibilidade. O seletor
  regista a amostra em `retrospetivas` e exclui-a das aquisições elegíveis.
- **Recolha diária ECMWF.** O seletor exige
  `tipo_aquisicao="automatica"`, início e fim reais da consulta, sem
  `atraso_assumido_horas`. A disponibilidade coincide com o fim da
  consulta e deve respeitar a janela de elegibilidade. A
  [validação meteorológica real](#validação-meteorológica-real)
  confirmou a compatibilidade do formato nos cinco nós.

Segundo o planeamento do grupo de 18/12/2026, só as previsões guardadas
na recolha diária e disponíveis até ao corte entram na experiência com
meteorologia. O gerador do Random Forest v1 mantém os dois preditores
originais. A opção do seletor não altera o modelo nem a aquisição.

#### Disponibilidade das entradas históricas

- selecionar_leituras_disponiveis.py aplica a regra de disponibilidade
  e apresenta os motivos das exclusões.
- Leituras sem recebido_ts conhecido não são consideradas
  comprovadamente disponíveis.
- preparar_energia_disponivel.py reutiliza os cálculos energéticos
  sobre os segmentos selecionados.
- Os segmentos são integrados separadamente para não unir lacunas.
- A cobertura é recalculada após a seleção.
- Uma hora parcial não passa a completa por terminar no corte.

#### Contexto e construção das entradas

- preparar_contexto_emissao.py associa o histórico energético
  disponível à previsão meteorológica elegível.
- preparar_dataset_entradas.py produz uma linha por hora futura
  da divisão para o dia civil seguinte.
- A janela histórica inicial é de sete dias, configurável.
- Na implementação atual, a janela termina na fronteira horária
  anterior ou coincidente com o corte dos sensores.
- As entradas incluem calendário, características do histórico,
  contagens e informação meteorológica disponível.
- Ausências são preservadas; não se inventam valores para horas em falta.
- Não são utilizadas presença real ou intensidade efetiva futuras
  dos LEDs como informação conhecida na emissão.
- A geração das linhas não declara automaticamente aptidão para treino.

#### Associação posterior dos alvos

- associar_alvos_energia.py associa os alvos depois da ocorrência
  das respetivas horas.
- Preserva o CSV original de entradas.
- Mantém os alvos indisponíveis distintos de energia zero.
- Não aplica aos alvos o corte temporal da emissão.
- Permite exportar alvos separados e um CSV associado.

Os campos `alvo_*` não devem ser utilizados como preditores.

#### Verificação da configuração histórica

- verificar_configuracao_historica.py verifica a configuração
  explicitamente fornecida para o nó, divisão e período.
- Considera os pontos de apoio necessários aos cálculos.
- Preserva a identificação da configuração nos resultados.
- A confirmação retrospetiva não é apresentada como informação
  conhecida no instante da emissão.
- Os campos `qa_*` servem para controlo e ficam fora dos preditores.
- Esta verificação não comprova calibração nem substitui
  a confirmação das alterações físicas pelos responsáveis.

#### Âmbito agregado da iluminação do no5

A função calcular_total_iluminacao, acrescentada a calcular_energia.py,
reutiliza a integração para a corrente conjunta dos dois LEDs.

- A origem da corrente é o registo da sala.
- O âmbito do resultado é total_iluminacao.
- Não atribui essa corrente exclusivamente à sala.
- Não divide artificialmente a corrente entre sala e quarto.
- Utiliza tensão assumida de 3,3 V.
- O corte provisório de qualidade é 30/11/2026 às 22h UTC.
- Leituras anteriores ao corte não são utilizadas para completar
  artificialmente a fronteira inicial deste recorte.
- O corte de qualidade não representa uma alteração física do circuito.

Esta função ainda não constitui integração completa do âmbito
agregado no dataset final nem autorização para misturar a maquete
com os históricos residenciais.
O cálculo agregado foi verificado através da função específica.
Não se deve executar o fluxo habitual por divisão e interpretar
automaticamente o resultado da sala como energia individual.

O campo led_pct não é necessário para integrar a corrente conjunta.
A correspondência entre percentagem lógica e PWM elétrico invertido
continua por confirmar no firmware final antes de utilizar led_pct
como variável validada do no5.

### Previsão e avaliação na Fase 2

A Fase 2 reúne oito módulos funcionais em `ai/src/previsao/` e dez
ficheiros de testes em `ai/tests/test_previsao/`. A verificação da
configuração operacional tem módulo e testes próprios fora destas pastas.
O gerador e o conversor aceitam comandos locais no terminal. A Fase 1
fornece entradas verificadas sem alvos futuros para a previsão e linhas
com alvos associados para o treino. O cálculo decorre em memória.
Apenas `persistencia.py` grava e recupera o Random Forest local.
A aquisição de dados e a publicação real na API ficam fora destes módulos.

#### Referência histórica em `baseline.py`

`prever_baseline(entradas, *entradas_adicionais)` recebe o resultado
de `preparar_entradas()` após a verificação da configuração histórica.
O dicionário inclui `linhas`, `resumos_historicos_janela` e
`pontos_verificados`. A função rejeita linhas com campos `alvo_*`.

O baseline valida a emissão às 20h locais, o calendário do dia seguinte,
a janela e o corte dos sensores. Pode reunir resumos de fontes independentes
compatíveis quanto à emissão, nó, divisão, configuração, janela e referência
energética. Rejeita horas sobrepostas dentro da janela e mantém as lacunas.

Para cada intervalo, seleciona a ocorrência completa mais recente da
mesma hora local. Devolve `previsoes` com o estado, a energia em mWh,
a hora e a fonte da referência ou o motivo da indisponibilidade.
Devolve também `cobertura` e `total_diario_mWh`. Se faltar uma previsão,
o total fica a `None`. Um valor histórico de zero é válido.

#### Preparação e ajuste em `treinar_modelos.py`

As três funções aceitam `linhas` com alvos associados, um `corte_treino`
com fuso horário e, opcionalmente, uma seleção dos preditores autorizados.

- `preparar_treino(linhas, corte_treino, features=FEATURES_CANDIDATAS)`
  verifica o contexto físico e energético e rejeita intervalos duplicados.
  Só admite alvos completos, terminados e avaliados até ao corte, inclusive.
  Exclui observações sem valor do alvo ou de algum preditor solicitado.
  Identifica as colunas constantes apenas nas observações de treino elegíveis.
  Devolve a matriz `X`, a série `y` com `alvo_energia_mWh`, os preditores
  selecionados e constantes, o contexto, o corte, os intervalos por ordem
  temporal e o diagnóstico das exclusões.
- `treinar_regressao_linear(linhas, corte_treino, features=FEATURES_CANDIDATAS)`
  ajusta `LinearRegression` e inclui `intercecao` e `coeficientes` no resultado.
- `treinar_random_forest(linhas, corte_treino, features=FEATURES_CANDIDATAS)`
  ajusta `RandomForestRegressor` com configuração fixa e inclui
  `parametros` e `versoes_dependencias` no resultado.

Ambas as funções de treino chamam `preparar_treino` e devolvem um
dicionário com o estimador ajustado em `modelo`, a sua identificação,
o alvo, a unidade, a ordem dos preditores e os metadados de treino.

#### Previsão conjunta e métricas em `avaliar_modelos.py`

1. `produzir_previsoes(entradas, linear, floresta)` recebe uma única
   estrutura de entradas verificadas, sem campos `alvo_*`, e os dois
   dicionários de treino. Exige coincidência dos preditores e da sua
   ordem, do contexto, dos intervalos de treino e do corte. Rejeita
   sobreposição com o treino e cortes de treino posteriores ao corte
   dos sensores da emissão. Chama `prever_baseline(entradas)` e aplica
   os estimadores sem novo ajuste. Em cada intervalo de `previsoes`,
   o campo `metodos` inclui `baseline`, `regressao_linear` e
   `random_forest_regressor`, com estado, energia prevista em mWh
   e motivo de indisponibilidade quando aplicável.
2. `avaliar_modelos(resultado, alvos)` recebe esse resultado e uma lista
   ou tuplo de alvos posteriores. Associa-os por nó, divisão, início e fim
   UTC, verifica a compatibilidade energética e rejeita duplicados ou
   alvos exteriores ao calendário. Devolve `metricas` por método,
   `detalhes` por intervalo, `alvos_validos`, `intervalos_comuns`,
   `cobertura_comum` e `intervalos_fora_comparacao`.

O corte de avaliação aplica-se na preparação dos alvos fornecidos
à função. `avaliar_modelos` verifica que um alvo completo foi avaliado
a partir do fim do intervalo, mas não recebe um argumento de corte.

#### Passo 5 — Experiência controlada com meteorologia

`experiencia_meteorologia.py` compara cinco séries em memória. O baseline
mantém a referência histórica. Para a Regressão Linear e o Random Forest,
a variante de base usa `hora_local` e `energia_media_mesma_hora_mWh`.
A variante meteorológica acrescenta `meteo_cloud_cover` (%) no início
do intervalo e `meteo_shortwave_radiation` (W/m²) no fim, referente à
hora anterior. O ensaio é independente do Random Forest v1 guardado.

1. **Preparar as entradas.** `preparar_entradas(..., ecmwf=True)` verifica
   a configuração histórica e reutiliza o seletor da Fase 1. Com o índice
   selecionado, `preparar_dataset_entradas.preparar` identifica o modelo,
   o tipo de aquisição e a execução nos campos `qa_meteo_modelo`,
   `qa_meteo_aquisicao` e `qa_meteo_run_utc`. Sem seleção, ficam a `None`.
   Estes campos servem para controlo e acompanham as previsões.
2. **Fixar a amostra de treino.** `ajustar_pares(linhas, corte)` recebe
   linhas com alvos históricos associados. `preparar_treino` seleciona
   uma única vez os intervalos com entradas elegíveis e alvos completos
   terminados e avaliados até ao corte. Os quatro ajustes partilham os
   mesmos alvos, intervalos UTC, configuração, origem energética e corte.
   Os dois Random Forest usam os mesmos hiperparâmetros. As constantes
   são determinadas apenas no treino. O ajuste é recusado se ambos os
   preditores meteorológicos forem constantes ou se nenhum preditor
   de base variar.
3. **Prever antes de associar os alvos.** `prever_pares(entradas, ajustes)`
   exige entradas sem campos `alvo_*` e recusa sobreposições com o treino.
   Uma falha meteorológica torna as duas variantes meteorológicas
   indisponíveis para o intervalo. Os três métodos originais mantêm
   a sua própria cobertura. Os limites UTC distinguem as horas repetidas
   nos dias de mudança de hora legal.
4. **Avaliar.** Só depois da previsão se associam os alvos de cada emissão.
   `resumir_experiencia(emissoes)` recebe uma sequência de pares
   `(resultado, alvos)`. Para avaliar os três métodos originais sem
   depender de aquisições ECMWF, `resumir_referencia(emissoes)` recebe
   pares com a saída de `produzir_previsoes` e os alvos correspondentes.
   Ambos devolvem `global`, `por_hora_local` e `detalhes` por intervalo UTC.

A emissão ocorre às 20h locais. Os cortes dos sensores e da meteorologia
antecedem a emissão em cinco minutos. Só é elegível a aquisição automática
`ecmwf_ifs` das 06h UTC do dia da emissão, disponível entre a emissão menos
12 horas e o corte, inclusive. Ficam excluídas a seleção padrão, a
meteorologia histórica, as recuperações com disponibilidade estimada
e as aquisições tardias ou demasiado antigas. Exigem-se os dois valores
finitos, nebulosidade entre 0 e 100% e radiação não negativa. Preservam-se
os zeros e as lacunas, sem imputação. Cada comparação respeita um único
nó, divisão e contexto físico e energético. O agregado do no5 fica de fora.

#### Exportação horária para análise

`exportar_resultados_horarios` reutiliza os detalhes da avaliação sem
recalcular o MAE. `_avaliar_intervalos` associa por nó, divisão e limites
UTC, distinguindo horas locais repetidas. O CSV preserva os valores em
mWh, incluindo zero e previsões negativas finitas da avaliação bruta.

| Campo | Interpretação |
|---|---|
| `estado_previsao` | Disponibilidade da previsão, mesmo sem alvo válido |
| `par_valido` | Apenas os pares válidos têm erro absoluto |
| `motivo_alvo` e `motivo_exclusao` | Justificação das ausências e exclusões |
| `comparacao_comum` | Inclusão ou exclusão da comparação dos três métodos. Vazio quando não há comparação. |

A reprodução retrospetiva do no1/sala usou a emissão de 06/12/2026 às
20h UTC, com corte às 19h55 UTC. O Random Forest guardado produziu as
previsões antes de se associarem os alvos de 07/12. O instante de
avaliação foi 15/12 às 19h55 UTC. Foram verificados 40 048 pontos
de apoio das entradas e 5 723 dos alvos, sem novo ajuste.

O CSV em memória tinha 21 campos e 24 linhas de dados. As 24 previsões
disponíveis (100%) totalizaram 40,50695251709833 mWh previstos. Houve
20 pares válidos (83,33%). Às 04h UTC, o alvo de 0 mWh era válido.
Às 07h, 11h, 12h e 13h UTC, o CSV preservou as previsões. O alvo e o
erro ficaram em branco por `cobertura_parcial`. A comparação comum
ficou vazia porque esta reprodução só incluiu o Random Forest.

A gravação exige criação exclusiva, destino sem redirecionamento em
`ai/outputs/`, fora do índice e ignorado pelo Git. O CSV da reprodução
retrospetiva do Random Forest v1 foi gravado em
`ai/outputs/no1_sala_rf_reproducao_2026-12-07.csv`. As consultas
`git ls-files --error-unmatch` e `git check-ignore -q` devolveram 1 e 0,
respetivamente. O ficheiro coincide com o CSV em memória.
A saída destina-se
à análise local. A integração operacional continua pendente.

#### Persistência local em `persistencia.py`

`SelecaoRF` identifica nó, divisão, revisão, configuração histórica e fuso.
O perfil no1/sala/v1 conserva o ficheiro original. As outras revisões
usam `ai/models/<no>/<divisao>/<versao>/modelo.joblib` e exigem
`revisao_artefacto` compatível. O no5 exige tratamento do total da iluminação.
A seleção de outra instalação exige os seus próprios dados e modelo.

O formato `smartlight_rf_v1` inclui o estimador ajustado, os
metadados autorizados, os identificadores dos intervalos de treino e
o instante real de criação em UTC, distinto do corte histórico.
Os históricos, as matrizes de treino e os valores dos alvos ficam
fora dos campos exportados.

- `guardar_rf(treino, *, configuracao_sha256=None, selecao=None)` recebe o resultado do
  treino e a assinatura original ou a seleção explícita.
  Valida o conteúdo, serializa-o em memória com `joblib` e devolve o
  caminho e o SHA-256 dos bytes gravados.
- `carregar_rf(sha256_esperado, *, configuracao_sha256=None, selecao=None)` compara o
  SHA-256 dos bytes lidos com o valor guardado separadamente na gravação.
  Só depois chama `joblib.load` sobre esses mesmos bytes. Valida o
  conteúdo recuperado e devolve um dicionário com o estimador em
  `modelo` e os metadados da experiência.

O SHA-256 do ficheiro verifica a integridade do artefacto. O argumento
`configuracao_sha256` identifica a configuração histórica esperada
para o nó e a divisão. **Carregar exclusivamente artefactos `joblib`
de origem confiável.** A desserialização pode executar código e a
verificação de integridade, por si só, não garante a origem.

| Proteção | Verificação implementada |
|---|---|
| Caminho e Git | A seleção determina o caminho e o módulo rejeita redirecionamentos. Antes de gravar, exige que `git ls-files` confirme a ausência no índice e que `git check-ignore` confirme a exclusão. |
| Recusa de sobrescrita | Recusa um destino existente. O modo exclusivo `xb` impede a substituição mesmo que outro processo crie o ficheiro entretanto. |
| Contexto e preparação | Confere o identificador e a assinatura da configuração histórica, o contexto elétrico, o fuso, o corte e as regras de preparação do ensaio. |
| Estimador e preditores | Confere o tipo `RandomForestRegressor`, os parâmetros, as 100 árvores e a ordem dos preditores nos metadados e em `feature_names_in_`. |
| Separação temporal | O perfil original exige 774 intervalos horários UTC distintos do no1/sala, distribuídos pelos 33 dias de 03/11 a 05/12/2026. Rejeita intervalos da semana de teste. |
| Compatibilidade | Confere as versões das seis dependências de execução descritas na secção 7 e trata `InconsistentVersionWarning` como erro durante a recuperação. |

#### Configuração operacional e continuidade

No passo 6.3, o coordenador observou que, para uma emissão das 20h,
o gerador local devolvia `simulacao_local` às 19h55 e às 20h00 e
`reproducao_retrospetiva` às 20h00m01s. Recusava ainda um registo
histórico confirmado só até às 19h55. O corte limita as leituras
disponíveis, mas a configuração tem de cobrir a emissão. O diagnóstico
motivou uma verificação operacional própria e o registo separado dos
tempos de processamento, preservando a reprodução retrospetiva.

No passo 6.4, `verificar_configuracao_historica.py` passou a expor
`pontos_necessarios`. A verificação histórica e a operacional usam os
mesmos instantes elegíveis, incluindo os apoios exteriores necessários
à integração. Uma leitura excluída interrompe o segmento da divisão.
O limite de integração do perfil no1/sala/v1 é de 30 segundos.

Em `verificar_configuracao_operacional.py`, a função
`verificar_configuracao_operacional(historico, registo, ativa, contexto_modelo, emissao_utc, *, idade_maxima)`
devolve uma auditoria da emissão (RF-IA-20).

- **Identidade.** O histórico, o registo, a declaração e o contexto do
  modelo têm de corresponder à mesma instalação. Confere o identificador
  e a assinatura da configuração, o nó, a divisão, o fuso, a origem por
  corrente medida e a tensão assumida de 3,3 V. Uma alteração relevante
  do firmware exige reavaliação mesmo que a assinatura se mantenha.
- **Vigência.** Exige estado ativo, revisão inteira positiva, responsável,
  início de vigência e última verificação até à emissão. A idade máxima
  é uma duração positiva explícita. A expiração, a desativação ou uma
  reavaliação de firmware pendente impedem a utilização.
- **Continuidade.** Os pontos anteriores ao primeiro segundo inteiro
  ativo dependem do período histórico. Nesse caso, qualquer segundo sem
  cobertura entre os períodos impede a emissão. Na sobreposição prevalece
  a declaração ativa, sem dupla contagem. Se esta cobrir todos os pontos,
  dispensa-se a ligação a um período anterior. As datas do registo
  histórico permanecem inalteradas.

#### Geração diária em memória

No passo 6.5, `gerar_previsoes_operacionais` em `gerar_previsoes.py`
passou a determinar a emissão pelo relógio em `Europe/Lisbon` (RF-IA-21).
O chamador fornece os históricos, o registo, a declaração ativa, o
SHA-256 esperado do artefacto, a idade máxima e a tolerância. O gerador
seleciona no1/sala/v1 e reutiliza a recuperação protegida. Nos testes,
um estimador fictício substitui o modelo no ponto de carregamento.

| Instante ou período | Regra |
|---|---|
| `corte_sensores_utc` | 19h55 locais. Só entram leituras com `ts <= recebido_ts <= corte_sensores_utc` |
| Janela de energia | 168 horas UTC até à última fronteira horária completa, preservando zeros e lacunas, sem imputação |
| `emissao_utc` | 20h locais. O modelo já tem de existir e o corte de treino tem de respeitar o corte dos sensores |
| `inicio_processamento_utc` e `gerado_em_utc` | A emissão precede ou coincide com o início. A conclusão ocorre entre o início e o limite da tolerância, inclusive |
| `data_alvo_local` | Dia civil seguinte com 23, 24 ou 25 intervalos UTC distintos entre meias-noites locais |

A tolerância é um `timedelta` positivo inferior a quatro horas para que
o processamento termine antes do dia-alvo. Nos ensaios, o limite foi de
cinco minutos. Um início às 20h00m01s e uma conclusão às 20h00m42s
respeitam a emissão nominal das 20h.

No passo 6.6.1-A, duas correções reforçaram a geração operacional.

- **REV-02.** Antes de prever, o gerador aplica a mesma regra que o
  conversor. Exige `corte_treino_utc <= modelo_criado_em_utc <= emissao_utc`
  e `corte_treino_utc <= corte_sensores_utc`.
- **REV-03.** O gerador guarda uma cópia inicial da declaração. Na
  conclusão, revalida os tipos, a revisão, o estado, a vigência e a
  identidade da declaração recebida e compara-a com a cópia. A revisão
  exige um inteiro positivo, mesmo quando a igualdade de Python aceita
  `3 == 3.0` ou `1 == True`. A seleção dos pontos da auditoria ocorre
  uma só vez.

O treino conserva `confirmacao_retrospetiva`. As entradas energéticas
recebem `configuracao_operacional` e a revisão da declaração. O resultado
separa `tipo_verificacao_treino` de `verificacao_operacional`, com as
contagens de pontos históricos, ativos e totais. Os dois percursos de
geração partilham `_calcular_dia` e mantêm os dois preditores do v1.
O percurso local conserva as suas classificações originais. A geração
operacional sinaliza previsões negativas ou não finitas como indisponíveis
e só calcula o total diário quando todas as horas estão disponíveis.

#### Envio simulado

No passo 6.2, `enviar_previsoes.py` implementou a parte local de
RF-IA-10. A função `simular_envio(dia, *, transporte)` exige um
`TransporteSimulado`. A função de teste fornecida ao transporte recebe
o pedido em memória e devolve o código HTTP e o corpo em bytes.
O módulo não inclui cliente HTTP nem lê credenciais.

1. **Entrada.** Usar um dia sintético com `natureza="simulacao_local"`.
   A função recusa reproduções retrospetivas e qualquer outra natureza
   antes de chamar o transporte. Reutiliza `converter_previsoes(dia, ficticio=True)`
   para validar o âmbito por divisão, o calendário e a energia. O conversor
   faz a única conversão de mWh para Wh. O pedido conserva os bytes UTF-8
   do JSON, o prefixo `EXEMPLO:`, a indicação `exemplo.ficticio`, os zeros
   e as horas indisponíveis com `null` e motivo, sem alvos nem erros.
2. **Pedido.** O `POST /previsoes.php` é preparado exclusivamente em
   memória, com `Content-Type` e `Accept` iguais a `application/json` e
   `X-Chave` fictícia. O corpo admite até 200 000 bytes. Os limites em
   UTF-8 são 32 bytes para `versao_contrato`, `no_id` e `divisao`, 40
   para `fuso`, 190 para `id_emissao` e 100 para `motivo_indisponibilidade`.
3. **Confirmação.** Só se aceita HTTP 200 com um objeto JSON de dois
   campos únicos. O `id_emissao` tem de coincidir exatamente com o enviado
   e o `estado` tem de ser `guardada` ou `repetida`. O resultado conserva
   a natureza simulada, o código HTTP, o estado e o identificador.
   O limite de 4 096 bytes para a resposta é uma proteção local.

O transporte só é chamado após a validação do pedido. Se a função de
teste devolver um redirecionamento, outro código HTTP diferente de 200
ou uma confirmação vazia, demasiado grande ou ambígua, a simulação falha.
Também trata falhas de transporte sem repetir o pedido nem divulgar
cabeçalhos ou respostas nas mensagens de erro. O tempo limite de
10 segundos e a proibição de redirecionamentos são parâmetros do pedido.
O ensaio não mede tempos de rede nem valida credenciais reais.

#### Conversão e envio do exemplo operacional

No passo 6.6, duas funções Python ligam RF-IA-20 e RF-IA-21 à parte
simulada de RF-IA-10. As interfaces anteriores `converter_previsoes` e
`simular_envio` continuam a recusar diretamente a natureza `operacional`.

1. `converter_exemplo_operacional(dia, *, tolerancia)` exige que
   `publicacao_autorizada` e `verificacao_operacional.autoriza_publicacao`
   sejam ambos o booleano `False`. Recusa datas de publicação. Confere
   a proveniência do treino e da emissão, o perfil `smartlight_rf_v1`,
   a revisão, as contagens, os cortes, a janela e os instantes.
   O calendário UTC distingue as duas ocorrências da hora repetida.
2. A conversão comum divide os mWh por 1 000 uma única vez, sem
   arredondamento. O JSON `proposta-0.1` usa UTC com `Z`, Wh, a versão
   da implementação (`1.0`) e a referência de 3,3 V. Mantém
   `exemplo.ficticio=true` e usa o instante nominal no identificador,
   por exemplo `EXEMPLO:operacional:no1:sala:2026-12-30T20:00:00Z`.
   Omite o total diário opcional, as assinaturas, os dados de treino,
   os históricos, o responsável, a auditoria interna, os tempos de
   processamento, os alvos, os erros e as credenciais.
3. `simular_envio_operacional(dia, *, tolerancia, transporte)` reutiliza
   a preparação do pedido e a interpretação da confirmação do passo 6.2.
   Confere o marcador fictício e a correspondência do identificador,
   do instante e do dia-alvo no corpo UTF-8. Exige pelo menos uma
   previsão disponível. Preserva todos os intervalos de um dia parcial.
   Um dia totalmente indisponível pode ser inspecionado em memória.
4. Imediatamente antes de chamar o `TransporteSimulado`, o relógio tem
   de indicar um instante entre a conclusão do cálculo e o fim da
   tolerância da emissão. A resposta válida identifica
   `natureza="simulacao_operacional"` e `publicacao_autorizada=False`.
   O estado `repetida` confirma apenas a existência do identificador.

**REV-01 — Plausibilidade das contagens no passo 6.6.1-A.** O conversor
exige contagens inteiras não negativas, total positivo e soma exata.
Calcula os limites por divisão em tempo e espaço constantes, sem assumir
uma frequência de amostragem. Para a janela UTC `[I, F)` de 168 horas,
com extremos em segundos Unix inteiros, aplicam-se as seguintes regras.

- Há 604 799 segundos estritamente interiores, de `I + 1` a `F - 1`.
  Cada um pode contribuir uma vez.
- Um par consecutivo `(a, b)` do mesmo segmento só contribui se
  `b - a <= 30`, `a < F` e `b > I`. No início conta o ponto em `I` ou
  um único apoio anterior, no mínimo em `I - 29`. Um ponto em `I`
  impediria o par exterior de atravessar a fronteira.
- No fim pode contar um único apoio entre `F` e o menor de `F + 29` e
  o corte dos sensores. Um apoio exterior exige um ponto interior
  do mesmo segmento. O máximo conjunto é **604 801 pontos**.
- O primeiro segundo ativo é o arredondamento da ativação para cima.
  Cada subtotal admite os segundos interiores da respetiva parte e,
  por fronteira, até um ponto se houver um instante possível nessa
  parte. Uma fronteira comum aos dois máximos conta uma só vez no total.

Estes limites detetam repartições impossíveis. Para reconstruir a
auditoria seria preciso voltar a selecionar as leituras pelos instantes
de medição e receção, respeitando as interrupções. O JSON de intercâmbio
continua sem leituras nem auditoria interna.

## 5. Modelo em V e rastreabilidade

O grupo adotou o Modelo em V. Os requisitos da componente são
relacionados com testes das funções, testes de integração entre
módulos e verificações manuais com dados reais.

O teste inicial entre importação e preparação foi posteriormente
complementado por verificações de disponibilidade, cálculo energético,
contexto de emissão, construção das entradas, associação dos alvos
e configuração histórica.

Na Fase 2, os testes com dados sintéticos verificam as regras do
baseline, a preparação do treino, a comparação dos três métodos,
as variantes meteorológicas, a geração, a persistência, a exportação,
a conversão para JSON e o envio simulado.
Os testes de persistência e exportação simulam o Git em pastas temporárias.
A verificação local das 168 previsões com o modelo recuperado é uma
experiência separada.
A avaliação retrospetiva com dados reais mede o erro nos intervalos
elegíveis. A validação física dos sensores continua separada.

| Requisito | Verificação | Resultado registado |
|---|---|---|
| RF-IA-01 | Testes de importação TSV e execução com JSON e histórico real do no3 | Testes e execuções aprovados |
| RF-IA-02 | Oito casos de valores inválidos, campo em falta e lista vazia | Testes aprovados |
| RF-IA-03 | Rejeição de duplicados na preparação e na análise | Testes aprovados |
| RF-IA-04 | Ordenação e conversão para UTC | Testes aprovados |
| RF-IA-05 | Execução do script e geração do CSV | Verificação manual |
| RF-IA-06 | Resumo de qualidade, intervalos, fronteira do alerta, configuração do limite, médias horárias, separação por hora/dia/divisão e tratamento de nulos | Testes aprovados; análise de qualidade e agregação horária implementadas |
| RF-IA-07 | 31 testes de preparação, 15 de cruzamento inicial, 29 de aquisição histórica e 24 de cruzamento com alvos | Testes aprovados; cruzamentos históricos reais demonstrados no no1 e no3 |
| RF-IA-08 | `prever_baseline`, preparação comum em `treinar_modelos.py` e comparação por emissão em `produzir_previsoes` | Baseline verificado no no3. Primeiro ensaio do no1 e escolha do candidato após V1 e V2 |
| RF-IA-09 | `avaliar_modelos` distingue previsões disponíveis, pares válidos, intervalos comuns e previsões negativas | 24 intervalos comuns por dia no primeiro ensaio. MAE do Random Forest no teste final de dezembro registado abaixo |
| RF-IA-10 | `test_converter_previsoes.py` verifica o JSON em Wh. `test_enviar_previsoes.py` compara os bytes e as confirmações. `test_integracao_previsoes_operacionais.py` verifica também o bloqueio antes do transporte (REV-01). [T61 a T66](#integração-com-o-servidor) verificam o servidor em separado | Parcialmente implementado. 56 testes de envio local no passo 6.2 e 92 de integração no passo 6.6. Falta validar a publicação real desde a IA até ao dashboard |
| RF-IA-11 | 37 testes do módulo energético, incluindo integração, proteção da exportação e âmbito total | Execução real com no1 e verificação do recorte agregado do no5; calibração não comprovada |
| RF-IA-12 | 22 casos automáticos de aquisição e execução real com 5 734 leituras em seis páginas | Testes aprovados e JSON guardado |
| RF-IA-13 | 36 testes de validação, incluindo recebido_ts, e execução com históricos reais | Testes aprovados; históricos antigos permanecem com disponibilidade desconhecida |
| RF-IA-14 | 19 testes de estimativa por PWM e execução com dados do no3 | Testes aprovados; potência assumida, sem calibração individual |
| RF-IA-15 | 38 testes de preparação do alvo e seis de análise da cobertura | Seleção verificada com energia baseada em corrente e estimativa por PWM |
| RF-IA-16 | 28 testes de aquisição e 64 de seleção, incluindo 20 casos ECMWF. [Verificação manual do passo 6.1](#validação-meteorológica-real) | Caso real do no3. No no1, seleção da recolha padrão de 22/12 e exclusão da recuperação de 10/12 do uso diário. Cinco documentos ECMWF aceites para 30/12 |
| RF-IA-17 | 44 testes de seleção de leituras e 33 de preparação da energia disponível | Testes aprovados; cobertura recalculada após seleção |
| RF-IA-18 | 29 testes do contexto, 24 das entradas e 29 da associação posterior | Caso integrado do no3 com 24 entradas e 24 alvos disponíveis |
| RF-IA-19 | 21 testes da configuração histórica e verificações com no1, no2 e no3 | Configurações explicitamente verificadas; sem comprovação de calibração |
| RF-IA-20 | `test_verificar_configuracao_operacional.py` verifica a ligação ao perfil v1, a vigência, os apoios e as transições. A integração verifica os subtotais (REV-01) e a geração revalida a declaração (REV-03) | 69 testes aprovados no passo 6.4. Confirmação do responsável recebida. Declaração real e verificação técnica pendentes |
| RF-IA-21 | `test_geracao_operacional.py` verifica o relógio, os cortes, as leituras elegíveis, a criação do modelo antes da previsão (REV-02) e a declaração à conclusão (REV-03) | 51 testes aprovados no passo 6.5 com estimador fictício. Geração automática com o modelo real pendente |
| RF-IA-17 a RF-IA-21 e RF-IA-10 | [Ensaio semanal](#ensaio-semanal-sintético) desde a seleção das leituras até à confirmação do transporte simulado | 24 intervalos conferidos individualmente. Publicação bloqueada |
| RF-IA-08, RF-IA-09, RF-IA-16, RF-IA-18 e RF-IA-19 | Passo 5 em `test_experiencia_meteorologia.py`, da seleção ECMWF e verificação da configuração à avaliação nos intervalos comuns | 46 testes sintéticos aprovados. O ganho em dados reais continua por medir |
| RNF-IA-01 | `guardar_rf` limita os campos exportados e verifica a proteção do destino pelo Git | Testes de rejeição de destinos desprotegidos e de exclusão de históricos e alvos |
| RNF-IA-02 | Preservação da entrada em `preparar` e `analisar`, criação exclusiva em `guardar_rf` e SHA-256 antes de `joblib.load` | Testes aprovados, incluindo recusa de sobrescrita e de ficheiro alterado antes da desserialização |
| RNF-IA-03 | Repetibilidade do ajuste e validação das versões, configuração e ordem dos preditores em `carregar_rf` | Equivalência das 168 previsões após recuperação. Ambiente na secção 7 |
| RNF-IA-05 | Testes de funções e integração entre os módulos de previsão com dados sintéticos | Resultados por ficheiro abaixo |
| RNF-IA-06 | `preparar_treino` aplica o corte, `produzir_previsoes` rejeita alvos futuros e sobreposições e `persistencia.py` valida os intervalos de treino | Protocolo inicial na secção 10 e teste automático de rejeição de um intervalo da semana reservada de dezembro |
| RNF-IA-01 e RNF-IA-07 | Simulação de falhas de transporte, tempo excedido, códigos 403 e 422, redirecionamentos e JSON com campos duplicados | Erros controlados sem expor chaves ou respostas e sem repetição automática do pedido |

### Testes automáticos da Fase 1

As contagens seguintes referem-se ao encerramento de 02/12/2026.

- 27 de importação TSV.
- 16 no ficheiro de preparação.
- 13 de análise de qualidade.
- 12 de agregação horária.
- 31 de preparação meteorológica.
- 15 de cruzamento meteorológico.
- 37 de cálculo energético, incluindo proteção da exportação e cálculo do total da iluminação.
- 36 de validação do histórico da API, incluindo recebido_ts.
- 22 de aquisição do histórico.
- 6 de análise da cobertura energética.
- 38 de preparação do alvo energético.
- 19 de estimativa energética por PWM.
- 29 de aquisição de meteorologia histórica.
- 24 de cruzamento dos alvos com meteorologia histórica.
- 28 de aquisição de previsões meteorológicas.
- 40 de seleção de previsões meteorológicas.
- 44 de seleção das leituras disponíveis na emissão.
- 33 de preparação da energia histórica disponível.
- 29 de preparação do contexto de emissão.
- 24 de preparação do dataset de entradas.
- 29 de associação posterior dos alvos energéticos.
- 21 de verificação da configuração histórica.

No encerramento da Fase 1, os 22 ficheiros totalizaram 573 testes aprovados, incluindo
os casos parametrizados.

### Testes automáticos da Fase 2 e total da componente

A tabela conserva as contagens históricas de 17/12/2026.

| Ficheiro em `ai/tests/test_previsao/` | Testes aprovados | Verificações |
|---|---:|---|
| `test_baseline.py` | 59 | Janela, fontes independentes, referência elegível, mudanças de hora e total diário |
| `test_treinar_modelos.py` | 87 | Seleção de observações e preditores, cortes, compatibilidade, ajuste e reprodutibilidade |
| `test_avaliar_modelos.py` | 50 | Previsão conjunta, associação por intervalo, MAE, coberturas, exclusões e negativos |
| `test_persistencia.py` | 9 | Gravação e recuperação, proteção Git, integridade, compatibilidade e exclusão da semana de teste |

Na verificação inicial da persistência, a Fase 2 totalizou
**205 testes aprovados** (59 + 87 + 50 + 9). Com os 573 da Fase 1,
a suite completa totalizou **778 testes aprovados**. Os **12 subtestes
aprovados** integram dois dos nove testes de persistência. Três cobrem
respostas do Git e nove cobrem alterações de metadados. Contam-se
separadamente, sem aumentar o total da suite.

Antes da persistência, os 87 testes de treino já incluíam os 74
anteriores e os 13 acrescentados para Random Forest. Nessa etapa,
a Fase 2 reuniu 196 testes em 4,49 segundos e a suite completa
769 testes em 8,36 segundos. As contagens de cada etapa são históricas.

#### Verificações posteriores

- `test_recusa_artefacto_novo_sem_revisao` confirmou a rejeição de um
  artefacto sintético sem `revisao_artefacto` mesmo com o SHA-256 correto.
  A ressalva ficou encerrada com 804 testes e 52 subtestes aprovados.
- Em 26/12/2026, os 50 casos anteriores e os oito novos casos de
  exportação passaram em 12,44 s. Os testes `test_csv_*` verificam
  os valores, as exclusões, a hora repetida, a preservação das entradas
  e a recusa de sobrescrita e de destinos desprotegidos.
- A suite completa teve **812 testes e 52 subtestes aprovados** em
  13,77 s. Os 58 testes de avaliação e exportação integram os 812.
- Em 27/12/2026, numa cópia de trabalho isolada, passaram os 60 testes
  do seletor, 29 do contexto e 24 das entradas, num total de **113**.
  Os 20 novos casos sintéticos incluem a separação de fontes, a
  preservação dos originais, dias de 23 e 25 horas, dados tardios,
  metadados incoerentes e a exclusão de recuperações das entradas diárias.
- Após as alterações meteorológicas, passaram 832 testes e 52 subtestes.
  Em 28/12/2026, a execução local confirmou **864 testes e 52 subtestes**.
  Os 32 testes de `test_converter_previsoes.py` verificam o calendário,
  os zeros, as indisponibilidades, a conversão e a rejeição de incoerências.
- Após a correção do modo padrão, passaram **868 testes e 52 subtestes**.
  Os quatro novos casos confirmam que uma recolha mais recente não
  substitui uma válida se faltar `selecao_modelo`, se o valor diferir
  de `padrao_da_api` ou se o pedido incluir `models` ou `run`.
- Em 28/12/2026, os **46 testes específicos** do passo 5 passaram em
  4,50 s. A suite completa confirmou **914 testes e 52 subtestes** em
  12,66 s. Os 46 já integram os 914. Os casos cobrem os limites de
  disponibilidade, as exclusões, os zeros, as mudanças de hora, as
  duplicações UTC, a separação temporal, os ganhos de ambos os sinais
  e a integração com a preparação da Fase 1. Os ajustes usaram apenas
  dados sintéticos em memória.
- No passo 6.2, os **56 testes específicos** de `test_enviar_previsoes.py`
  passaram em **3,09 s**. Na suite completa, passaram
  **970 testes e 52 subtestes** em **13,51 s**. Os 56 estão incluídos nos 970
  (914 anteriores + 56 novos). Os subtestes contam-se separadamente.
  Os testes fixaram o relógio do gerador e simularam o transporte.
  Verificaram dias de 23, 24 e 25 horas, a preservação da entrada,
  os limites em bytes com acentos, as recusas antes do transporte e
  duas emissões com o mesmo identificador e conteúdos diferentes.

#### Verificação dos passos 6.4 a 6.6.1-A

| Passo | Testes específicos | Testes relacionados | Suite completa | Subtestes da suite |
|---|---:|---:|---:|---:|
| 6.4 — Configuração operacional | 69 em 10,87 s | 118 em 1,63 s | 1 039 em 14,53 s | 52 |
| 6.5 — Geração em memória | 51 em 5,83 s | 175 e 24 subtestes em 4,88 s | 1 090 em 16,26 s | 52 |
| 6.6 — Integração simulada | 92 em 6,66 s | 139 em 5,99 s | **1 182 em 19,54 s** | **52** |
| 6.6.1-A — Correções técnicas | 175 em 9,92 s (geração e integração) | Sem execução separada | **1 214 em 20,09 s** | **52** |

Todas as execuções do quadro foram aprovadas. A partir dos 970 testes
do passo 6.2, os acréscimos foram 69, 51, 92 e 32. A suite de cada etapa
já inclui os testes específicos e relacionados. Os subtestes são
contabilizados separadamente. No passo 6.6, os 139 relacionados abrangem
a geração operacional, a conversão local e o envio simulado anterior.
Os novos testes bloqueiam a comunicação externa e o acesso ao artefacto.
Verificam também a rejeição de metadados adulterados antes da entrega,
os limites do relógio e as respostas `guardada` e `repetida` para o
mesmo identificador com conteúdos diferentes.

Antes das correções do passo 6.6.1-A, passaram 158 dos 175 testes
específicos. Das 17 falhas, 15 correspondiam a aceitações indevidas.
Nos outros dois casos, a suspensão e a troca de identidade já causavam
uma recusa genérica. Após as correções, os 175 passaram.

- **REV-01.** Com leituras sintéticas das 18h00 às 19h00 de 15 em 15 s,
  ativação às 19h00, última verificação às 19h55 e emissão às 20h00,
  o conversor aceitou 240 históricos e um ativo. Mantendo o total de
  241 pontos, recusou as repartições 239 + 2 e 0 + 241 antes de chamar
  o transporte. Os testes cobrem ainda ativações fracionárias, apoios
  nos limites de 30 s, segmentos interrompidos e o máximo semanal.
- **REV-02.** O gerador só chamou o estimador fictício quando a criação
  do modelo ocorreu entre o corte de treino e a emissão. Os testes
  incluem os dois extremos, um instante interior e um de cada lado
  do intervalo.
- **REV-03.** Os testes recusaram as trocas de revisão de `3` para
  `3.0`, de `1` para `True` e de `3` para `4`, bem como a suspensão,
  a troca de identidade e a expiração durante o cálculo. A declaração
  válida e inalterada passou sem nova seleção dos pontos.

#### Ensaio semanal sintético

O caso do passo 6.5 foi repetido até à confirmação simulada no passo
6.6 e confirmado após as correções do passo 6.6.1-A.
A janela de 168 horas decorreu de 23/12/2026 às 19h UTC
até 30/12/2026 às 19h UTC, com o fim exclusivo e o apoio da fronteira.
O histórico sintético usou corrente constante de 1 mA, tensão assumida
de 3,3 V e intervalos de 15 segundos. O estimador fictício devolveu a
energia média da mesma hora recebida nas entradas.

| Verificação | Resultado |
|---|---|
| Continuidade da configuração | 18 480 pontos históricos e 21 841 ativos, num total de 40 321 pontos para 40 320 intervalos de amostragem |
| Emissão e calendário | Emissão nominal de 30/12 às 20h UTC para 31/12/2026, com 24 de 24 previsões disponíveis |
| Correspondência horária | Cada intervalo conservou os seus limites UTC. Cada valor transmitido correspondeu ao valor original dividido por 1 000, aproximadamente 3,3 mWh ou 0,0033 Wh |
| Soma das 24 horas | Aproximadamente 79,2 mWh ou 0,0792 Wh, calculados na verificação sem acrescentar o total ao JSON |
| Entrega | Uma chamada em memória, resposta simulada HTTP 200 com `guardada` e identificador coincidente. Nenhuma publicação |

Na medição isolada do passo 6.5, a geração demorou 1,3675 s e a
preparação dos dados com a geração demorou 1,3907 s. O pico de memória
do processo foi de 203,43 MiB, incluindo bibliotecas. Estes valores
referem-se à geração local com o estimador fictício, antes da integração
do passo 6.6. O ensaio verifica o cálculo e o intercâmbio. O MAE do
Random Forest real pertence ao [teste reservado de dezembro](#teste-reservado-de-07-a-13122026).

#### Comandos de verificação

Os comandos utilizados no passo 6.2 partiram da raiz do repositório
em PowerShell, primeiro para o envio simulado e depois para a suite.

```powershell
& .\ai\.venv\Scripts\python.exe -B -m pytest ai/tests/test_previsao/test_enviar_previsoes.py -q --tb=short -p no:cacheprovider
& .\ai\.venv\Scripts\python.exe -B -m pytest ai/tests -q --tb=short -p no:cacheprovider
```

No passo 6.6, os testes de integração, os relacionados e a suite
completa foram executados por esta ordem na mesma pasta.

```powershell
& .\ai\.venv\Scripts\python.exe -B -m pytest ai/tests/test_previsao/test_integracao_previsoes_operacionais.py -q --tb=short -p no:cacheprovider
& .\ai\.venv\Scripts\python.exe -B -m pytest ai/tests/test_previsao/test_geracao_operacional.py ai/tests/test_previsao/test_converter_previsoes.py ai/tests/test_previsao/test_enviar_previsoes.py -q --tb=short -p no:cacheprovider
& .\ai\.venv\Scripts\python.exe -B -m pytest ai/tests -q --tb=short -p no:cacheprovider
```

No passo 6.6.1-A, o comando seguinte foi executado antes e depois
das correções. Seguiu-se o mesmo comando da suite completa do passo 6.6.

```powershell
& .\ai\.venv\Scripts\python.exe -B -m pytest ai/tests/test_previsao/test_geracao_operacional.py ai/tests/test_previsao/test_integracao_previsoes_operacionais.py -q --tb=short -p no:cacheprovider
```

O [README](../README.md#comandos-de-teste) contém os comandos por módulo
e por conjunto de testes. Para a suite completa com rastreio abreviado,
usar a raiz do repositório como diretório de trabalho.

```powershell
python -m pytest ai/tests -q --tb=short
```

O modo detalhado apresenta os casos individualmente.

```powershell
python -m pytest ai/tests -v
```

### Verificações históricas

Os resultados seguintes descrevem cada etapa no momento em que foi
realizada. As contagens antigas de testes e os resultados das amostras
são preservados como evidência histórica, não como estado atual.

Validação manual da análise de qualidade:
- 50 leituras do nó no3, divisão sala.
- Período: 2026-10-26T23:18:09+00:00 a 2026-10-26T23:30:31+00:00.
- Intervalos entre leituras: 15–16 segundos.
- 50 valores nulos em luz_pct, esperados com o sensor digital.
- Zero intervalos superiores a 30 segundos.

A ausência de alertas aplica-se apenas à amostra analisada.
Não demonstra que todo o histórico do servidor está completo.

Na etapa inicial descrita nesta verificação, existia um teste
de integração local entre importação e preparação.

Posteriormente foram acrescentados testes com respostas externas
fictícias e verificações manuais de aquisição real, descritos nas
etapas seguintes.

A precisão física dos sensores e a qualidade das previsões energéticas
não são demonstradas por estes resultados. A aceitação operacional
do sistema completo continua dependente dos contratos e critérios
acordados pelo grupo.

Validação manual da agregação:
- 50 leituras originaram um resumo para 2026-10-26T23:00:00+00:00.
- Intervalo entre primeira e última leitura: 742 segundos.
- Proporção de leituras com presença: 44%.
- Intensidade LED média: 44%.
- Luminosidade percentual média: sem dados.

Estes resultados descrevem a amostra de 50 leituras do no3,
não uma hora completa. Nesta validação histórica do no3,
não foi calculado consumo energético.

O cálculo energético posterior do no1 está documentado
na verificação de 08/11/2026.

### Validação manual do histórico do no3 em 01/11/2026

- 33 190 leituras importadas e preparadas.
- Início UTC: 2026-10-24T14:48:44+00:00.
- Fim UTC: 2026-10-30T11:10:17+00:00.
- 2 519 valores nulos em luz_raw.
- 33 190 valores nulos em luz_pct.
- hora nula nas 33 190 leituras porque não existe no TSV.
- Quatro intervalos superiores a 30 segundos:
  226, 31, 93 e 47 segundos, por ordem cronológica.
- 142 resumos horários produzidos.
- 30 671 leituras com luz_raw disponível.
- CSV do histórico confirmado como ignorado pelo Git.
- Análise da amostra JSON também executada com sucesso.

Os 142 resumos representam horas com alguma leitura.
Não representam 142 horas completas nem cobertura contínua.

### Validação manual da meteorologia e do cruzamento em 01/11/2026

- JSON meteorológico em GMT, com desvio UTC de zero segundos.
- 168 horas entre 2026-10-24T00:00:00+00:00
  e 2026-10-30T23:00:00+00:00.
- Dez variáveis horárias, sem valores nulos nesta resposta.
- 142 resumos do ESP32 originaram 142 linhas cruzadas.
- Primeira hora cruzada: 2026-10-24T14:00:00+00:00.
- Última hora cruzada: 2026-10-30T11:00:00+00:00.
- CSV meteorológico e CSV cruzado confirmados como ignorados pelo Git.
- Suite completa: 114 testes aprovados.

Esta execução não valida a precisão física da meteorologia,
a qualidade de previsões energéticas ou uma integração automática
com serviços externos.

No dia 27/10/2026, o nó `no3` apresentou intervalos de 15, 16 e 20 segundos durante a hora iniciada às 18h UTC.

Nas duas horas seguintes, foram registadas 180 leituras por hora, com intervalos internos de 20 a 21 segundos.

Por este motivo, uma contagem inferior à mediana de 238 leituras por hora, por si só, é insuficiente para classificar uma hora como incompleta.

Os resumos horários foram mantidos. A causa da alteração da frequência de recolha continua por confirmar.

### Verificação energética em 08/11/2026

Foi processado o histórico da sala do no1 de 02/11/2026.

- 5 734 leituras recebidas, com mais=false na primeira página da consulta.
- Zero duplicados por nó, divisão e timestamp.
- Zero correntes ausentes ou negativas.
- Intervalos entre leituras de 15 a 16 segundos.
- Primeira leitura em 2026-11-02T00:00:14+00:00.
- Última leitura em 2026-11-02T23:59:59+00:00.
- Tensão assumida de 3,3 V.
- Limite configurado de 30 segundos.
- 24 resumos horários.
- 86 385 segundos integrados.
- Zero segundos excluídos entre as leituras.
- 15 segundos exteriores ao período observado.
- Energia calculada de aproximadamente 12,151608 mWh,
  equivalente a 0,012151608 Wh.
- 15 testes do módulo aprovados.
- Suite completa com 129 testes aprovados.

A execução verifica o processamento do histórico disponível.
A precisão física depende do INA219, da tensão assumida e das
hipóteses da integração.

Segundo Luís, o firmware ajusta o PWM, regista led_pct e lê
a corrente no mesmo ciclo. A média de aproximadamente 70 ms
do INA219 pode introduzir efeitos transitórios após mudanças
do PWM. As medições foram preservadas no cálculo.

### Verificação da aquisição e validação em 09/11/2026

- Suite completa: 172 testes aprovados.
- Aquisição automática do no1 para 02/11/2026 através de X-Chave.
- 5 734 leituras recolhidas em seis páginas, com limite de 1 000.
- Zero duplicados e zero leituras fora do período.
- Intervalos de 15–16 segundos, sem intervalos superiores a 30 segundos.
- Zero valores nulos nos campos analisados.
- 86 385 segundos em intervalos aceites e 15 segundos exteriores.
- Cobertura temporal de 99,9826%.
- JSON confirmado como ignorado pelo Git.

O histórico alargado de 01–08/11/2026, adquirido anteriormente
com PowerShell, foi também validado:

- 45 555 leituras, sem duplicados ou timestamps fora do período.
- 11 intervalos superiores a 30 segundos; máximo de 1 831 segundos.
- 2 976 leituras com corrente ausente.
- Cobertura temporal de 99,4663%.

O módulo energético produziu 192 resumos horários:

- 642 894 segundos integrados.
- 48 295 segundos excluídos entre leituras.
- 11 segundos exteriores ao período observado.
- Cobertura energética de aproximadamente 93,01% dos oito dias.
- Energia nos intervalos integrados: 112,316004 mWh.

A energia calculada não representa necessariamente o consumo total
dos oito dias. Não foram preenchidos períodos ausentes com zero.

Os testes automáticos da aquisição utilizam respostas fictícias.
A consulta real ao servidor constitui uma verificação manual
de integração, distinta desses testes.

### Comparação preliminar com o T20

O resultado de aproximadamente 12,0 mWh referido para o T20
do Luís difere dos 12,151608 mWh calculados pelo módulo Python.
Tomando 12,0 mWh como referência, a diferença é aproximadamente
0,151608 mWh, ou 1,26%.

Esta comparação é provisória: é necessário confirmar se ambos
os resultados utilizam o mesmo período, divisão e conjunto de leituras.

O módulo Python utiliza corrente medida, tensão assumida de 3,3 V,
intervalos reais entre timestamps e integração pelo método dos
trapézios. Preserva também correntes positivas quando led_pct é zero.

As possíveis diferenças de metodologia a verificar incluem:
- Corrente medida ou estimativa baseada no PWM.
- Intervalos reais ou duração fixa por leitura.
- Método de integração.
- Tratamento das correntes com o LED comandado para zero.
- Limites temporais e arredondamentos.

Sem consultar o cálculo do T20, não é possível atribuir a diferença
a uma causa específica nem concluir qual resultado é mais preciso.

### Análise da cobertura energética em 09/11/2026

Módulo: ai/src/analisar_cobertura_energia.py.
Testes: ai/tests/test_analisar_cobertura_energia.py.

- Seis testes do módulo aprovados; suite completa com 178 testes.
- Histórico analisado: no1, sala, de 01 a 08/11/2026.
- 176 horas com cobertura energética completa.
- Três horas com cobertura parcial.
- 13 horas sem cobertura energética.
- As 2 976 correntes ausentes concentram-se em 01/11.
- Cobertura energética de 01/11: 44,1019%.
- Dias 02–07/11: cobertura de 100% segundo as regras de integração.
- Dia 08/11: cobertura de 99,9884%, com dez segundos finais sem intervalo.

O histórico alargado permite integrar intervalos que atravessam
a meia-noite, utilizando leituras dos dias adjacentes. Isto explica
a cobertura de 100% em 02/11, superior à obtida com o ficheiro
isolado desse dia, sem extrapolar nem preencher falhas.

Os testes verificam preservação da entrada, distinção entre energia
zero e ausente, classificação da cobertura, separação de divisões
e dias, contabilização temporal e rejeição de períodos UTC incompletos.

Nesta etapa ainda não tinha sido definido o critério de seleção
energética, introduzido posteriormente na preparação dos alvos.
Os resultados não demonstram a precisão de um modelo preditivo.

### Preparação do alvo energético em 10/11/2026

Módulo: ai/src/preparar_alvo_energia.py.
Testes: ai/tests/test_preparar_alvo_energia.py.

- 18 testes do módulo aprovados.
- Suite completa com 196 testes aprovados.
- Entrada: 192 resumos horários do no1, de 01 a 08/11/2026.
- 176 horas aceites.
- Três horas excluídas por cobertura parcial.
- 13 horas excluídas por ausência de cobertura energética.
- CSV de saída confirmado como ignorado pelo Git.

O critério inicial exige 3 600 segundos integrados e energia válida.
Energia zero com cobertura completa é aceite.
As lacunas e os timestamps são preservados.

A cobertura completa não garante precisão física.
A seleção pode favorecer períodos com melhor qualidade de recolha;
esse efeito deverá ser considerado na avaliação dos modelos.

Não foram acrescentadas variáveis meteorológicas nem treinados modelos.
O resultado constitui o alvo energético, não o conjunto completo de treino.

### Estimativa energética do no3 em 11/11/2026

Módulo: ai/src/estimar_energia_pwm.py.
Testes: ai/tests/test_estimar_energia_pwm.py.

- 19 testes do módulo aprovados.
- Suite completa com 215 testes aprovados.
- Histórico: no3, sala, dia 10/11/2026.
- Potência de referência assumida: 17,9 mW a 100% de PWM.
- Limite provisório entre leituras: 30 segundos.
- 24 resumos horários.
- 86 387 segundos integrados.
- Zero segundos excluídos entre leituras.
- 13 segundos finais sem estimativa.
- Energia estimada nos intervalos integrados: 81,758250 mWh.
- CSV confirmado como ignorado pelo Git.

A potência é assumida proporcional a led_pct.
A integração utiliza trapézios e reparte os intervalos pelas horas UTC.

A referência provém do circuito do no1 e não foi calibrada no no3.
Os resultados são identificados como estimativa_pwm_potencia_assumida,
distinguindo-os dos obtidos de corrente medida.

Os testes verificam o comportamento matemático e estrutural do módulo;
não validam a precisão física da potência assumida.

Nesta execução, a preparação de alvos estimados ainda não estava
implementada; a sua verificação consta da etapa seguinte.
Não foram utilizados dados meteorológicos nem treinados modelos.

### Seleção de alvos estimados em 11/11/2026

- 38 testes do seletor aprovados.
- Suite completa com 235 testes aprovados.
- Entrada: 24 resumos estimados do no3, sala, de 10/11/2026.
- 23 horas aceites e uma hora parcial excluída.
- Origem preservada: estimativa_pwm_potencia_assumida.
- Potência de referência assumida: 17,9 mW.
- tensao_assumida_v permanece vazia.
- CSV confirmado como ignorado pelo Git.

Os alvos anteriormente gerados para o no1 não foram substituídos.
A seleção não transforma estimativas em medições físicas.
Não foi acrescentada meteorologia nem iniciado treino de modelos.

### Consolidação das verificações posteriores a 11/11/2026

Esta consolidação reúne resultados anteriormente comunicados.
Não corresponde a uma nova execução dos testes ou das aquisições.

#### Meteorologia histórica

Foram adquiridos ficheiros meteorológicos identificados por nó.
A meteorologia inicial de outubro permanece associada ao no3.

O cruzamento dos alvos com meteorologia histórica produziu:

- no1, de 01 a 08/11: 176 linhas.
- no3, dia 10/11: 23 linhas.

Estes resultados verificam associação histórica. Não demonstram
que essa meteorologia estivesse disponível numa emissão passada.

#### Previsões meteorológicas e disponibilidade

A aquisição do no3 recebida em 16/11 às 20:58:58.325749 UTC
foi rejeitada para a emissão desse dia às 20h.

A aquisição recebida em 17/11 às 15:27:44.133775 UTC
foi selecionada para a emissão às 20h, com dia alvo local 18/11.

A janela elegível apresentada pelo seletor foi de 08:00 a 19:55 UTC,
inclusive, segundo os parâmetros provisórios adotados.

Não foi utilizada meteorologia histórica como substituição.

#### Disponibilidade das leituras do no3

O histórico original de 10/11 continha 5 702 leituras sem recebido_ts.
A sua disponibilidade era desconhecida.

A nova aquisição do mesmo dia preservou o ficheiro anterior e
apresentou recebido_ts nas 5 702 leituras, com diferenças entre
receção e medição de zero a quatro segundos.

Para a emissão de 10/11 às 20h UTC e corte às 19:55:

- 4 731 leituras foram selecionadas.
- 971 foram excluídas por chegada posterior ao corte.
- A energia disponível apresentou 19 horas completas e uma parcial.
- A hora das 19h tinha 3 287 segundos integrados e não foi
  disponibilizada como uma hora energética completa.

#### Caso integrado do no3

Foi reconstruído um caso de emissão em 17/11 às 20h locais,
com dia alvo 18/11 e previsão meteorológica elegível.

A janela histórica utilizada foi:

[2026-11-10T19:00:00Z, 2026-11-17T19:00:00Z)

O histórico fornecido produziu:

- 168 posições horárias.
- Quatro horas completas, uma parcial e 163 sem cobertura.
- Cobertura energética aproximada de 2,9740%.
- 24 entradas futuras, com ausências preservadas.
- Potência assumida de 17,9 mW.

Esta cobertura descreve os ficheiros fornecidos ao processamento;
não demonstra que o nó tenha estado desligado nas restantes horas.

Foram posteriormente associados 24 alvos disponíveis para 18/11.
O instante de avaliação foi 19/11/2026 às 19:47:22.335596 UTC.

A configuração no3_sala_digital_pir_led_v1 foi verificada
retrospetivamente, abrangendo 1 190 pontos de apoio das entradas
e 5 719 dos alvos.

Foram produzidos e preservados:

- no3_entradas_emissao_2026-11-17_configurada.csv;
- no3_alvos_2026-11-18_configurados.csv;
- no3_entradas_com_alvos_emissao_2026-11-17_configurada.csv.

O caso verifica o encadeamento dos módulos. Não constitui treino,
previsão energética emitida em produção ou comprovação de suficiência
estatística.

#### Verificação adicional do no1

O histórico de 02–08/11 foi novamente adquirido com recebido_ts:

- 40 049 leituras da sala.
- Sem duplicados, correntes ausentes ou leituras fora do período.
- Intervalos de 15–16 segundos.
- 604 776 segundos em intervalos aceites e 24 exteriores.
- Cobertura temporal aproximada de 99,9960%.
- Diferenças entre receção e medição de zero a 31 segundos.

Foi utilizada a configuração no1_sala_bh1750_ld2410c_ina219_v1,
com tensão assumida de 3,3 V e estabilidade física reportada
para 02–08/11.

A verificação das entradas apresentou 24 linhas e
33 138 pontos de apoio, sem criação de ficheiros nessa execução.

Este resultado não comprova, por si só, a disponibilidade de previsão
meteorológica elegível nem uma avaliação preditiva completa.

#### Verificação adicional do no2

O histórico de 10/11 apresentou:

- 11 520 leituras: 5 760 do corredor e 5 760 do quarto.
- Sem duplicados ou leituras fora do período.
- Intervalos de 15–16 segundos.
- recebido_ts disponível, com diferenças de zero a dois segundos.
- Corrente ausente nas duas divisões.

Foram verificadas configurações separadas para corredor e quarto,
com potência assumida de 18,5 mW por LED.

Cada execução apresentou 24 entradas e 4 321 pontos de apoio,
sem criar ficheiros.

A referência energética não foi calibrada no no2.
O LDR é partilhado e não representa duas medições ambientais
independentes.

#### Verificação do total da iluminação do no5

A função específica utiliza a corrente conjunta dos dois LEDs,
transportada no registo da sala, e tensão assumida de 3,3 V.

Na aquisição de 30/11, após o corte provisório das 22h:

- Existiam 312 leituras por divisão.
- led_pct era zero nas duas divisões.
- As 312 correntes disponíveis na sala eram zero.
- A hora das 22h tinha 3 593 segundos integrados.
- A hora das 23h tinha 1 089 segundos integrados.
- Não existiam horas energeticamente completas nesse recorte.

A energia zero nos intervalos integrados não permite concluir
que o consumo do dia inteiro foi zero.

A aquisição de 01/12 apresentou 10 708 leituras,
5 354 por divisão, entre 00:00:05 e 22:23:26 UTC.

Foram verificados intervalos de 15–16 segundos, sem intervalos
superiores a 30 segundos, e diferenças entre receção e medição
de zero a 15 segundos.

A cobertura temporal foi de aproximadamente 93,2882%.
Não foi apresentado um resultado energético dessa aquisição.

A integração do âmbito total no dataset continua pendente.
Não foi autorizada a mistura com os históricos residenciais.

### Resultados experimentais da Fase 2

Até 15/12/2026, o Diego comunicou os resultados do baseline com dois
históricos do no3 e da validação conjunta dos três métodos no no1.
O teste do dia-alvo 07/11/2026 concluiu o primeiro ensaio técnico,
registado em 16/12/2026. A [avaliação temporal ampliada](#ensaio-temporal-ampliado-do-no1)
tem um ajuste e um período de teste próprios.

#### Baseline do no3 com dois históricos

Para a sala do no3 (`Europe/Lisbon`), a emissão de 17/11/2026 às
20h locais tinha como dia alvo 18/11/2026. Ambas as experiências
usaram a janela de sete dias do caso integrado da Fase 1, a estimativa
por PWM com potência assumida de 17,9 mW e os mesmos 24 alvos completos.

| Indicador | Experiência original | Experiência ampliada |
|---|---:|---:|
| Horas históricas completas | 4 | 22 |
| Horas históricas parciais | 1 | 2 |
| Horas históricas sem cobertura | 163 | 144 |
| Cobertura energética histórica | 2,9740% | 14,2827% |
| Previsões disponíveis | 4 | 22 |
| Cobertura da avaliação | 16,67% | 91,67% |
| MAE nos pares válidos (mWh) | 4,947817 | 1,713940 |
| MAE nos quatro intervalos comuns (mWh) | 4,947817 | 4,947817 |

Na ampliação, contaram-se 4 521 leituras no interior da janela e
4 522 pontos verificados. A diferença deve-se ao ponto de apoio de
17/11 às 19h00m10s UTC, incluído na verificação da configuração
apesar de a janela terminar às 19h00 UTC.

A ampliação aumentou a cobertura da avaliação. O MAE diminuiu ao passar
de quatro para 22 pares válidos, mas manteve-se em 4,947817 mWh nos
quatro intervalos comuns. A mudança do conjunto de horas avaliadas
impede atribuir a descida do MAE a uma melhoria preditiva.

#### Inventário do no1

O histórico da sala continha 40 049 leituras com `recebido_ts` e
`corrente_ma`. Das seis emissões reconstruídas, cinco permitiram
concluir a associação dos alvos. Obtiveram-se 120 alvos completos
e 114 pares válidos com o baseline. A emissão de 07/11/2026 para
08/11/2026 foi rejeitada porque a configuração histórica confirmada
não abrangia todo o período necessário.

#### Primeiro ensaio técnico do no1 — treino e separação temporal

A experiência técnica usou a corrente medida na sala com tensão
assumida de 3,3 V, sem meteorologia.

| Etapa | Emissão | Dia alvo | Corte ou estado |
|---|---|---|---|
| Treino | 02/11/2026 | 03/11/2026 | Alvos de treino até 04/11/2026 às 19h55 UTC |
| Validação | 04/11/2026 | 05/11/2026 | Avaliação com corte em 06/11/2026 às 19h55 UTC |
| Teste reservado | 06/11/2026 | 07/11/2026 | Avaliação concluída com corte em 08/11/2026 às 19h55 UTC, segundo o protocolo da secção 10 |

Das 24 entradas de treino, os dois modelos usaram as mesmas
18 observações. As seis restantes foram excluídas por falta de
um valor preditor (`feature_ausente`). O alvo foi `alvo_energia_mWh`.
As colunas `energia_ultima_hora_mWh` e `n_horas_mesma_hora` eram
constantes nessas observações e foram excluídas. O campo `mes`
permaneceu no dataset, fora dos preditores.

| Ordem | Preditor utilizado | Coeficiente da Regressão Linear | Importância no Random Forest |
|---:|---|---:|---:|
| 1 | `hora_local` | -0,0175971148 | 17,5982% |
| 2 | `energia_media_mesma_hora_mWh` | 0,3309885426 | 82,4018% |

A **Regressão Linear** teve interceção de 0,2629216188 e a matriz
de treino teve posto 2.

O **Random Forest Regressor** usou `n_estimators=100`, `max_depth=3`,
`min_samples_leaf=2`, `random_state=42` e `n_jobs=1`. Foram treinadas
100 árvores, com média de 4,46 folhas por árvore. As importâncias
observadas descrevem este ajuste e não demonstram causalidade.

#### Validação conjunta do no1 em 05/11/2026

Os 24 intervalos tinham alvos válidos e previsões dos três métodos.
As coberturas das previsões, da avaliação e da comparação comum
foram de 100%, sem exclusões.
Por isso, o MAE individual e o comum coincidiram para cada método.

| Método | MAE individual (mWh) | MAE comum (mWh) | Previsões negativas |
|---|---:|---:|---:|
| Baseline | 0,05524648 | 0,05524648 | 0 |
| Regressão Linear | 0,20330146 | 0,20330146 | 4 |
| Random Forest | 0,23699843 | 0,23699843 | 0 |

O mínimo previsto pela Regressão Linear foi de -0,13766294 mWh.
Os quatro valores negativos entraram em ambos os cálculos do MAE
sem truncamento. O baseline apresentou o menor MAE neste dia.
Um único dia de validação é insuficiente para concluir que um método
é superior em geral ou que os resultados se generalizam.

#### Avaliação do teste reservado do no1 em 07/11/2026

Seguiu-se o [protocolo aprovado](#protocolo-do-teste-reservado).
Mantiveram-se os modelos ajustados às mesmas 18 observações de treino,
os dois preditores selecionados e os hiperparâmetros definidos no treino.
Não houve reajuste com os dados de validação.

- Emissão de referência — 06/11/2026 às 20h UTC.
- Corte dos sensores — 06/11/2026 às 19h55 UTC.
- Dia-alvo — 07/11/2026.
- Avaliação posterior — 08/11/2026 às 19h55 UTC.
- Origem energética — corrente medida com tensão assumida de 3,3 V.
- Meteorologia prevista — indisponível e fora dos preditores.

Das 168 horas da janela histórica, 114 tinham cobertura completa,
uma tinha cobertura parcial e 53 ficaram sem cobertura. A cobertura
energética histórica foi de 68,4501%.

Foram verificados 27 418 pontos de apoio das entradas e 5 722 pontos
relativos aos alvos. As previsões foram produzidas antes da associação
dos alvos.

| Método | Pares válidos | MAE individual e comum (mWh) | Negativas | Mínimo previsto (mWh) |
|---|---:|---:|---:|---:|
| Baseline | 24 | 0,57281774 | 0 | 0,00279583 |
| Regressão Linear | 24 | 0,61298583 | 4 | -0,13859212 |
| Random Forest Regressor | 24 | 0,51841690 | 0 | 0,01836784 |

As coberturas das previsões, da avaliação e da comparação comum
foram de 100%, sem exclusões.
As quatro previsões negativas da Regressão Linear foram preservadas
e incluídas no cálculo do MAE, sem truncamento.

#### Comparação entre validação e teste

| Método | MAE validação 05/11 (mWh) | MAE teste 07/11 (mWh) |
|---|---:|---:|
| Baseline | 0,05524648 | 0,57281774 |
| Regressão Linear | 0,20330146 | 0,61298583 |
| Random Forest Regressor | 0,23699843 | 0,51841690 |

A ordenação dos métodos variou entre os dois dias avaliados. O baseline
apresentou o menor MAE na validação e o Random Forest apresentou o menor
MAE no teste. Os resultados não permitem atribuir as diferenças ao dia
da semana.

Uma única emissão de teste neste primeiro ensaio foi insuficiente para
concluir que um método é superior em geral ou adequado à utilização operacional.
O dia 07/11/2026 já foi observado e não poderá voltar a ser apresentado
como teste inédito numa experiência posterior.

### Ensaio temporal ampliado do no1

#### Ampliação dos históricos

O primeiro inventário da sala do no1 abrangia 02 a 08/11/2026.
A ampliação permitiu avaliar várias emissões e separar os dias de
validação da semana reservada de dezembro. Para cada emissão contam
apenas as leituras disponíveis até ao respetivo corte. O histórico
elegível para os preditores e o conjunto de alvos usados no ajuste
têm limites temporais distintos.

#### Validações temporais V1 e V2

O relatório de 17/12/2026 regista duas validações anteriores à escolha
do candidato. A V1 é distinta da validação de 05/11 do primeiro ensaio.
As datas referem-se a 2026. O corte do ajuste foi às 19h55 UTC.

| Etapa | Dias-alvo de treino | Corte | Dias-alvo de validação | Pares comuns / horas previstas | Cobertura comum |
|---|---|---|---|---:|---:|
| V1 | 03/11 a 20/11 | 21/11 | 22/11 a 28/11 | 167 / 168 | 99,40% |
| V2 | 03/11 a 27/11 | 28/11 | 29/11 a 05/12 | 166 / 168 | 98,81% |

O MAE em mWh foi calculado nos intervalos comuns aos três métodos.
Uma hora da V1 e duas da V2 ficaram de fora por cobertura parcial.

| Etapa | Baseline | Regressão Linear | Random Forest |
|---|---:|---:|---:|
| V1 | 1,92668879 | 1,53893405 | **1,39854885** |
| V2 | 2,58860022 | 1,92191151 | **1,85507432** |

#### Escolha do candidato antes do teste

Após as duas validações, o Random Forest Regressor foi selecionado
como candidato experimental para a sala do no1. A decisão antecedeu
a avaliação da semana de 07 a 13/12/2026.

#### Ajuste final com 774 observações

O ajuste do Random Forest usou **774 observações** de 33 dias-alvo,
de 03/11 a 05/12/2026, com corte em **06/12/2026 às 19h55 UTC**.
Os intervalos da semana de teste ficaram fora do treino. A configuração
seguinte corresponde ao perfil exigido por `persistencia.py`.

| Elemento | Configuração do ajuste final |
|---|---|
| Instalação | no1, sala, `Europe/Lisbon`, configuração `no1_sala_bh1750_ld2410c_ina219_v1` confirmada retrospetivamente |
| Energia | Corrente medida com tensão assumida de 3,3 V e limite de 30 segundos entre leituras |
| Preparação | `entradas_v1`, emissão às 20h locais, margem de cinco minutos e janela de sete dias. Apenas horas completas, sem imputação nem meteorologia |
| Preditores, por ordem | `hora_local`, `energia_media_mesma_hora_mWh` |
| Alvo | `alvo_energia_mWh`, em mWh |
| Estimador | `RandomForestRegressor` com os mesmos cinco hiperparâmetros fixos do primeiro ensaio |

#### Teste reservado de 07 a 13/12/2026

Cada método produziu 168 previsões. Seis horas com cobertura parcial
ficaram fora da avaliação. Nos 162 pares comuns (96,43%), o MAE foi
de 2,97052404 mWh para o baseline, 2,33215367 mWh para a Regressão
Linear e **2,28570113 mWh** para o Random Forest. Os resultados de
17/12/2026 correspondem ao ensaio sem meteorologia. A semana já foi
observada e a reprodução posterior de 07/12 não constitui novo teste.

#### Persistência e recuperação do Random Forest

O ajuste final foi guardado localmente em
`ai/models/no1_sala_rf_corte_20261206T195500Z_v1.joblib` e recuperado
com as verificações de integridade e compatibilidade da secção 4.
O corte de treino identifica o ajuste guardado, independentemente
da data em que o ficheiro foi criado.

#### Equivalência das 168 previsões

Na verificação local comunicada pelo Diego, as **168 previsões**
do modelo recuperado coincidiram com as do modelo em memória para
as mesmas entradas. A diferença absoluta máxima foi de **0,0 mWh**.
Este valor mede a equivalência após a recuperação. Os alvos observados
intervêm apenas na avaliação preditiva, pelo que a equivalência, por
si só, não determina quantos pares entraram no MAE.

### Validação meteorológica real

O coordenador confirmou os resultados da verificação manual de dois
conjuntos de previsões enviados pelo responsável do servidor. O passo
6.1 incidiu apenas na componente meteorológica (RF-IA-16).

**Conjunto anterior do no1.** Dos 56 documentos JSON, 50 eram
recuperações retrospetivas do ECMWF e seis eram aquisições automáticas
da seleção padrão da Open-Meteo. Das recuperações, 43 correspondiam
a execuções de 02/11 a 14/12/2026 e sete a execuções de 22 a 28/12/2026.
A disponibilidade das recuperações foi estimada com um atraso assumido
de oito horas. Todas ficaram excluídas das entradas diárias e da
experiência meteorológica principal. A falha da aquisição automática
de 27/12 manteve-se registada.

**Aquisições automáticas dos cinco nós.** O seletor com `ecmwf=True`
aceitou um documento por nó da Single Runs API, com
`tipo_aquisicao="automatica"` e modelo `ecmwf_ifs`. A execução
meteorológica de **29/12/2026 às 06h UTC** destinava-se ao dia-alvo
**30/12/2026**. Em cada documento, `disponivel_desde_utc` corresponde
ao fim real da consulta. As cinco consultas terminaram entre as
**12h07m37s e as 12h07m43s UTC** de 29/12.

Para a emissão de referência das 20h locais de 29/12, os horários
em UTC dependem do fuso de cada nó.

| Nós | Fuso | Emissão de referência (UTC) | Corte meteorológico (UTC) |
|---|---|---|---|
| no1, no3, no4 e no5 | `Europe/Lisbon` | 20h00 | 19h55 |
| no2 | `Europe/Zurich` | 19h00 | 18h55 |

No no1 utilizou-se a referência anterior. Nos restantes nós verificou-se
a coerência interna dos documentos. Cada documento forneceu 25 instantes
para 24 intervalos horários. Nos **120 intervalos meteorológicos** dos
cinco nós, verificaram-se dez variáveis por intervalo, num total de
**1 200 valores**, preservando os **419 zeros**. Confirmou-se que a
nebulosidade corresponde ao início de cada intervalo e a radiação de
onda curta ao instante seguinte, que descreve a hora anterior.

A amostra confirma a compatibilidade do formato. A regularidade da
aquisição diária agendada para as 17h32 UTC permanece por confirmar.
Os 120 intervalos meteorológicos não representam 120 pares de avaliação
energética. Não foram utilizadas leituras energéticas reais nem houve
treino ou cálculo de métricas de previsão. O Random Forest v1 permaneceu
inalterado, com os preditores `hora_local` e `energia_media_mesma_hora_mWh`.
No no5, o âmbito energético continua a ser o total da iluminação
dos dois LEDs.

## 6. Decisões técnicas

- Usar ficheiros locais enquanto a integração definitiva não existe.
- Manter os dados reais fora do Git.
- Usar dados fictícios nos testes.
- Preservar luz_pct nulo; ausência de medição não equivale a zero.
- Acrescentar UTC para permitir cruzamento temporal entre fontes.
- Não interpretar led_pct como energia medida.
- Exigir alvos energéticos válidos e completos para o treino.
- Comparar os modelos com o baseline da mesma hora local.
- Usar como preditores apenas dados disponíveis no momento da emissão.
- Preservar luz_raw nulo e distinguir ausência de coluna de ausência de valor.
- Manter hora opcional e calcular data_utc a partir de ts.
- Separar os CSV da amostra e do histórico.
- Validar primeiro o no3 e depois integrar os restantes nós.
- Documentar anomalias sem assumir que as respetivas regras de tratamento já estão implementadas.
- Manter separados os timestamps originais da meteorologia e a hora
  do resumo do ESP32.
- Para o intervalo [10:00, 11:00), utilizar variáveis instantâneas
  das 10:00 e precipitação/radiação com timestamp das 11:00.
- Reservar o cruzamento com meteorologia histórica para análise do passado.
- Não interpretar radiação exterior em W/m² como luminosidade
  interior em lux nem como consumo elétrico.

### Referência histórica — proposta de 11/11/2026 e decisões posteriores

A proposta de 11/11/2026 separava a preparação dos dados na Fase 1
da implementação dos modelos na Fase 2. O baseline implementado exige
uma emissão às 20h locais para o dia civil seguinte completo. A adoção
desse horário em produção continua por formalizar com o grupo.

#### Regra do baseline

- Para cada intervalo previsto, utilizar a ocorrência histórica válida
  mais recente da mesma hora local disponível até ao corte. Pode ser
  anterior ao dia imediatamente precedente.
- Exigir cobertura energética completa segundo o critério inicial.
- Aplicar a margem configurável aprovada para atrasos de chegada dos dados.
- A margem não substitui recebido_ts nem comprova a disponibilidade
  de leituras cujo instante de chegada seja desconhecido.
- Na ausência de histórico elegível, assinalar previsão indisponível,
  sem substituir por zero.

#### Disponibilidade temporal

- Uma hora só é elegível se terminar até ao corte temporal,
  inclusive, definido pelo instante de emissão menos a margem.
- Todas as leituras necessárias ao cálculo dessa hora, incluindo
  a leitura que fecha o intervalo, têm de cumprir
  `ts <= recebido_ts <= corte`.
- O timestamp de medição não comprova quando a leitura chegou ao servidor.
- Na ausência de timestamps de receção ou de versões históricas dos dados,
  a disponibilidade passada não pode ser reconstruída com exatidão.
  A margem continua a ser uma hipótese sujeita a validação.

#### Parâmetros adotados na Fase 1

- Margem dos sensores: cinco minutos.
- Margem meteorológica: cinco minutos, independente da dos sensores.
- Idade máxima da aquisição meteorológica: 12 horas relativamente
  ao instante de emissão.
- Janela histórica inicial: sete dias.
- Limite entre leituras para integração: 30 segundos.

Estes parâmetros são configuráveis e provisórios.

A idade meteorológica é calculada a partir do instante de aquisição
registado; não comprova a idade da execução meteorológica de origem.

O seletor exige uma aquisição do mesmo nó e dia alvo, recebida
até ao corte, inclusive. Não substitui previsões indisponíveis
por meteorologia histórica.

#### Mudanças de hora

- Definir o dia previsto entre duas meias-noites locais consecutivas,
  utilizando o fuso horário do nó.
- Representar os intervalos internamente em UTC.
- Produzir 23, 24 ou 25 intervalos horários conforme a duração desse dia.
- Não criar a hora local inexistente na mudança para a hora de verão.
- Distinguir as horas locais repetidas pelo instante UTC e desvio horário.
- Produzir uma previsão para cada ocorrência da hora repetida.
  Ambas podem usar a mesma referência histórica. Quando a hora se
  repete no histórico, prevalece a ocorrência elegível mais recente
  em UTC. Os testes do baseline abrangem as duas mudanças de hora.

### Seleção dos preditores e avaliação temporal

Por omissão, o treino usa a lista de candidatos `FEATURES_CANDIDATAS`,
pela ordem `hora_local`, `energia_ultima_hora_mWh`,
`energia_media_mesma_hora_mWh` e `n_horas_mesma_hora`. Os dois preditores
meteorológicos só são autorizados por seleção explícita. A seleção
de colunas com variação e a ordem resultante são fixadas no treino.
Na previsão, cada estimador usa apenas os preditores selecionados.
Uma coluna obrigatória em falta é um erro de estrutura. Um valor
`None` nessa coluna torna a previsão do modelo indisponível para
o intervalo.

As previsões precedem a associação dos alvos. O MAE em mWh é a média
dos erros absolutos entre a previsão e o alvo horário. Cada método
tem um MAE individual sobre os seus pares válidos. A comparação
principal usa a interseção dos intervalos válidos dos três métodos
de referência ou das cinco séries na experiência meteorológica.
Sem pares no conjunto em causa, o respetivo MAE fica a `None`.

As três medidas de cobertura usam como denominador o total de intervalos
previstos no calendário do período analisado.

| Medida | Campo devolvido | Numerador |
|---|---|---|
| Cobertura das previsões | `cobertura_previsoes` | Previsões disponíveis do método, mesmo sem alvo válido |
| Cobertura da avaliação | `cobertura_avaliacao` | Pares válidos de previsão e alvo do método |
| Cobertura comum | `cobertura_comum` | Intervalos com pares válidos em todas as séries comparadas |

Uma previsão disponível sem alvo completo conta para a primeira medida
e fica fora do MAE. É possível prever todas as horas e avaliar apenas
parte delas.

A cobertura energética do histórico mede tempo integrado e é calculada
separadamente. Na avaliação experimental, as previsões negativas finitas
mantêm o seu valor no cálculo do erro quando o alvo é válido. Registam-se
o mínimo previsto, os negativos e os motivos das exclusões.

No passo 5, o MAE global usa diretamente os erros dos intervalos
válidos. Cada hora local tem também o seu próprio resumo. A hora
repetida contribui com dois intervalos distintos. Os ganhos em mWh
usam sempre os MAE da mesma interseção, global ou da hora em causa.

- `ganho_vs_baseline_mWh` é o MAE do baseline menos o MAE do método.
- `ganho_meteorologia_mWh` é o MAE sem meteorologia menos o MAE com
  meteorologia, separadamente para a Regressão Linear e o Random Forest.

Um ganho positivo indica redução do erro. Sem intervalos comuns,
os MAE comuns e os ganhos ficam a `None`. Os MAE individuais continuam
a usar os pares válidos de cada série.

### Seleção experimental e recuperação do modelo

A escolha do candidato precede o teste reservado. As horas do teste
ficam fora do ajuste final. Uma vez observados os resultados, qualquer
alteração aos preditores ou ao modelo exige um período inédito para
uma avaliação independente.

O artefacto real verificado corresponde ao ajuste experimental da
secção 5. Para verificar a recuperação, comparam-se as previsões do
estimador em memória e do estimador recuperado para as mesmas entradas.
Esta comparação é independente da associação de alvos necessária
para calcular o MAE preditivo.

### Configuração do no3 confirmada em 11/11/2026

- Divisão monitorizada: sala.
- Um LED ligado ao GPIO18, com resistência de 220 Ω em série
  e retorno ao GND.
- Sensor digital de luminosidade: GPIO26.
- Sensor PIR de presença: GPIO27.
- Sem sensor infravermelho de obstáculos instalado.
- Sem INA219 e sem corrente elétrica medida.
- Fuso horário: Europe/Lisbon.

O sensor digital fornece luz_raw. A ausência de luz_pct não representa
luminosidade zero. O PIR fornece a indicação de presença.

A confirmação inicial de 11/11, isoladamente, não estabelecia
todo o período histórico de validade.

Posteriormente foi fornecida uma confirmação retrospetiva utilizada
no ficheiro no3_configuracao_confirmada_2026-11-19.json,
com início em 10/11 às 00:00 UTC e limite confirmado em
19/11 às 19:46:51 UTC.

Esse limite não significa que tenha ocorrido uma alteração física
nesse instante. Identifica o âmbito temporal da confirmação utilizada.

Não foram alterados firmware ou GPIO nesta verificação.

### Hipóteses da estimativa energética do no3

Utilizar uma potência de referência configurável a 100% de PWM,
assumindo proporcionalidade com led_pct:

potencia_estimada_mW = potencia_referencia_mW × led_pct / 100

A referência inicial proposta é 17,9 mW, proveniente do circuito
de referência do no1. A sua aplicação ao no3 constitui uma hipótese
não calibrada nesta instalação.

Integrar a potência estimada usando os intervalos reais entre leituras,
preservando as regras de divisão horária e controlo de cobertura.

Identificar a origem como estimativa_pwm_potencia_assumida e conservar
a potência de referência utilizada nos resultados.

Não preencher corrente_ma com valores inventados nem apresentar
a energia estimada como energia obtida de corrente medida.

Implementada em estimar_energia_pwm.py e verificada em 11/11/2026.
A potência assumida continua sem calibração específica no no3.

## 7. Dependências e responsabilidades

### Ambiente experimental comunicado

| Componente | Versão |
|---|---|
| Python | 3.14.5 |
| NumPy | 2.5.4 |
| pandas | 3.1.0 |
| scikit-learn | 1.9.1 |
| SciPy | 1.18.1 |
| joblib | 1.6.0 |
| pytest | 9.1.1 |

O resultado de `treinar_random_forest` regista as versões de Python,
NumPy, pandas e scikit-learn. O formato de persistência acrescenta
as versões de SciPy e joblib, ambas especificadas em `ai/requirements.txt`.
A recuperação exige igualdade das seis versões com as do ambiente
local. Uma atualização de qualquer uma delas pode impedir o carregamento.
A versão de pytest identifica apenas o ambiente de testes.

### Responsabilidades e integração

| Responsável | Informação ou entrega necessária |
|---|---|
| Luís — servidor | Histórico por nó e período, autenticação, significado dos horários, receção e consulta de previsões |
| Ricardo — base de dados | Estrutura e unidades dos dados energéticos e das previsões |
| Grupo — hardware | Medições ou estimativas calibradas de consumo e registo das mudanças de sensores |
| Francisco — dashboard | Horizonte das previsões e dados necessários para apresentação |
| Diego — IA | Preparação, baseline, treino, avaliação temporal, persistência experimental, verificação da configuração, geração em memória, testes, conversão dos resultados e envio simulado |

A aquisição do histórico pela IA já utiliza a API, sem ligação direta
ao MySQL. A persistência local conserva o modelo ajustado.

A [proposta de contrato](contrato_previsoes.md)
usa `intervalos[].energia_prevista` em Wh. Para o Random Forest por
divisão, `converter_previsoes.py` divide `previsoes[].energia_prevista_mWh`
por 1 000. Valida a sequência UTC de 23, 24 ou 25 horas, preserva o zero
e indica previsões indisponíveis com `null` e o respetivo motivo.
O JSON omite o total diário opcional. O painel só deve apresentar o total
quando todas as horas do dia tiverem previsão disponível.

Em 28/12/2026, a reprodução retrospetiva do no1/sala para 07/12/2026
confirmou a correspondência das 24 previsões por intervalo UTC com o CSV.
A soma dos valores convertidos foi 0,04050695251709833 Wh. As quatro
lacunas dos alvos limitaram a avaliação a 20 pares. O JSON não inclui
alvos nem erros. A revisão `v1` identifica o artefacto guardado e
`modelo.versao` identifica a implementação (`1.0`). O modelo e o CSV
ficaram inalterados. Falta validar o envio à API e a leitura pelo painel.

Em 27/12/2026, um ensaio em memória ligou a saída do gerador com valores
fictícios à função `desenharPrevisao`, com a resposta da API e o gráfico
simulados. Em dias de 23, 24 e 25 horas, a conversão preservou os zeros
e os valores em mWh apresentados. Um intervalo marcado como indisponível
suprimiu o total. O ensaio identificou dois cuidados para a integração.

- Verificar o calendário UTC completo antes de publicar. Se faltar uma
  linha inteira num dia de 24 horas, o painel pode somar as outras 23
  e mostrar um total incompleto. Manter a linha com estado indisponível.
- Distinguir as duas ocorrências da 01h na mudança de hora em Lisboa.
  O painel manteve os dois intervalos, ambos com a legenda `01:00`.

Luís já disponibilizou uma exportação TSV com 118 492 registos
para análise local.

#### Integração com o servidor

O coordenador confirmou a implementação de `previsoes.php` na branch
`main`, revisão `be5d1c98767d9825835766d12ff26b32584299d3`.

- **Envio.** O `POST` recebe a emissão em JSON com energia em Wh e
  exige a chave de administrador no cabeçalho `X-Chave`. Em caso de
  sucesso, a resposta HTTP 200 contém `id_emissao` e o campo `estado`
  com o valor `guardada` ou `repetida`. O servidor conserva o histórico
  das emissões distintas. Repetir um `id_emissao` mantém a emissão
  original sem a duplicar. O servidor não compara os conteúdos das
  duas emissões. A resposta `repetida` confirma apenas a existência
  do identificador.
- **Consulta.** O `GET` por `no_id` e `divisao` aceita a chave de leitura
  ou de administrador. O servidor seleciona a data-alvo mais recente
  e devolve a última emissão para essa data.

Em 29/12/2026, o responsável do servidor registou os
[testes T61 a T66](https://github.com/LCarvalhoIADE/smartlight_ai/blob/be5d1c98767d9825835766d12ff26b32584299d3/backend/TESTES.md#L68-L73).

| Testes do servidor | Resultado observado |
|---|---|
| T61 | O `POST` com a chave de leitura foi recusado (403). |
| T62 e T63 | O servidor guardou uma emissão de teste com 24 intervalos e reconheceu a repetição (200 em ambos os pedidos). |
| T64 e T65 | O `GET` devolveu os 24 intervalos da emissão guardada e respondeu 404 para uma divisão sem previsão. |
| T66 | O servidor recusou uma energia prevista negativa (422). |

Estes testes verificam o endpoint com dados de teste. Nos passos 6.2
e 6.6, a IA simulou o pedido e a confirmação em memória. A revisão de
`backend/public/previsoes.php` e `database/schema.sql` confirmou o uso
de `INSERT IGNORE` com uma chave única em `id_emissao`. O servidor
não usa o marcador fictício para impedir a gravação. Os exemplos devem
permanecer no transporte simulado. Faltam verificar a geração com a
configuração real, o envio autenticado pela IA (RF-IA-10) e a leitura
no dashboard. Os testes do servidor e a verificação manual do passo 6.1
ficam fora da contagem dos testes automáticos da IA.

Está prevista a execução da IA num contentor Docker independente da
stack da API, com limite de memória e montagem de `ai/data/raw` apenas
para leitura. A implementação e a validação do dimensionamento deste
contentor ficam para uma etapa posterior.

### Confirmações entretanto obtidas

- Foram fornecidas localizações para no1, no2, no3 e no4.
  Cada aquisição deve continuar a ser verificada contra o nó
  e a localização pretendidos.
- A luminosidade das duas divisões do no2 provém de um LDR
  analógico partilhado.
- O Francisco confirmou dois LEDs amarelos, cada um com resistência
  de 220 ohms, e ausência de alterações físicas e de firmware
  entre 01 e 24/11.
- Para o no2, 22–27/10 foi identificado como período com presença
  não fiável na antiga sala; 27/10–01/11 corresponde a testes.
- A antiga sala passou a corredor em 01/11. Esta transição
  não deve ser interpretada automaticamente como uma instalação nova.
- O Luís confirmou instalação do INA219 e LD2410C em 01/11,
  aproximadamente às 13h. Foi adotado 02–08/11 como intervalo
  de estabilidade física reportada, sem inventar a hora da transição.
- Em 29/12/2026, o responsável do no1 confirmou que não houve alterações
  físicas nem de firmware desde 16/12 até ao momento dessa comunicação.
  A confirmação ficou registada sem alterar os ficheiros de configuração.
- Posteriormente, o responsável do no1 confirmou que a configuração
  física atual pode ser considerada ativa até comunicar uma alteração.
  Comprometeu-se a avisar antecipadamente de mudanças de hardware ou
  firmware que possam afetar as medições e a indicar a data de início
  das alterações que afetem recolhas já realizadas. Esta confirmação
  não fixa instantes exatos de ativação ou verificação, não prolonga os
  períodos históricos e não confere aprovação operacional ao modelo.
- A estrutura dos alvos energéticos já está implementada,
  com energia em mWh e Wh, cobertura, origem e referências.
- O no3 dispõe de entradas e alvos associados com configuração
  verificada retrospetivamente.
- No no4, já foram comunicadas a divisão ativa (cozinha) e a configuração física.
- No no5, a corrente conjunta dos dois LEDs representa o total da iluminação.

### Pendências efetivas

- Confirmar o período exato das mudanças históricas que ainda
  não estejam delimitadas, incluindo a transição de luminosidade
  do no1 de digital para lux.
- Completar regras físicas e unidades por configuração,
  quando ainda não demonstradas, e esclarecer luz_pct quando necessário.
- Manter o registo de mudanças de localização e hardware.
- Verificar os históricos do no1 a partir de 16/12 e a configuração
  aplicável aos pontos utilizados. No inventário local de 26/12, as
  leituras e a confirmação então disponível terminavam em 15/12/2026.
- No no4, confirmar o período de estabilidade e a potência de referência.
- No no5, confirmar a interpretação final de led_pct e validar
  a integração do âmbito total no dataset, se autorizada.
- Definir critérios de suficiência dos dados e de aceitação do MAE
  e da cobertura para utilização operacional.
- No passo 6.7, criar e validar a declaração operacional estruturada
  do no1 a partir da confirmação do responsável. Verificar tecnicamente
  a continuidade com o registo histórico para os pontos necessários.
  A idade máxima da verificação continua obrigatória. A sua duração e
  a tolerância operacional ainda carecem de acordo. Verificar também
  a sincronização do relógio.
- Verificar se o servidor aceita uma emissão operacional da IA e
  comparar o identificador, a data-alvo e os intervalos devolvidos
  pelo `GET` com os da emissão enviada e com o que aparece no dashboard.

Ficaram em aberto na revisão do passo 6.6.1 as seguintes questões.

- **REV-04.** Como assegurar a mesma tolerância na geração, conversão e
  entrega, dado que cada chamada recebe o seu próprio valor?
- **REV-05.** Como garantir o tempo limite e controlar o transporte
  real? A função simulada é de confiança e recebe o limite no pedido,
  sem interrupção automática da execução.
- **REV-06.** Como validar os campos de publicação por um esquema
  explícito? A verificação atual procura `publica` nos nomes dos campos
  adicionais do dia e da auditoria.
- **REV-08.** Como alinhar a proposta de contrato 0.1 com o servidor
  já implementado, incluindo a autenticação, as respostas e o tratamento
  de um `id_emissao` repetido?

A referência de 18,5 mW por LED no no2 é assumida,
baseada no teste de referência do no1, e não constitui calibração
dos LEDs amarelos do no2.

A referência de 17,9 mW do no3 permanece igualmente assumida.

## 8. Riscos e limitações

| Risco ou limitação | Tratamento previsto |
|---|---|
| Histórico curto e heterogéneo | Ampliar a recolha e avaliar a generalização por nó, configuração e período |
| Métodos com coberturas diferentes | Comparar o MAE nos intervalos comuns e reportar a cobertura e as exclusões de cada método |
| Previsões negativas | Preservar os valores na avaliação experimental e definir uma política de não negatividade para utilização operacional |
| Disponibilidade e precisão dos dados energéticos | Ampliar o histórico do no1, documentar a tensão assumida e validar as estimativas dos restantes nós |
| Falhas de recolha | Medir intervalos e sinalizar períodos incompletos |
| Regularidade das aquisições ECMWF | Confirmar a recolha diária das 17h32 UTC por nó e dia-alvo. Preservar as falhas sem as preencher com recuperações retrospetivas |
| Mudanças de sensores | Registar datas e distinguir os períodos de recolha |
| Diferenças de fusos horários | Uniformizar instantes em UTC |
| Uso de informação futura no treino ou avaliação | Respeitar os cortes históricos, produzir previsões antes da associação dos alvos e manter o teste reservado separado da validação |
| Reutilização de períodos já observados | Reservar novos dias de teste para experiências posteriores |
| Artefacto de origem desconhecida ou incompatível | Usar apenas ficheiros de origem confiável, verificar a integridade antes do carregamento e validar versões, contexto e preditores |
| Publicação de exemplos ou de emissões antigas | Restringir os exemplos a `TransporteSimulado`. Verificar as duas proibições de publicação, a natureza, a data-alvo, o identificador e a hora efetiva de entrega |
| Integração da IA com o servidor por validar | Verificar o envio real e a correspondência entre a emissão enviada, a consultada e a apresentada no dashboard, incluindo o caso `repetida` |

### Limitações do estado atual

- O primeiro ensaio do no1 usou 18 observações de treino, um dia de
  validação e um dia de teste. A ampliação manteve o âmbito da sala
  do no1. A generalização para outras instalações continua por avaliar.
- O ajuste guardado não usa meteorologia nem presença histórica como
  preditores. A equivalência das previsões após recuperação não demonstra
  adequação operacional.
- O gerador local classifica a emissão como `reproducao_retrospetiva`
  se a criação do modelo ou o fim do cálculo forem posteriores ao
  instante nominal. A outra classificação é `simulacao_local`. Nenhuma
  autoriza a publicação de previsões reais.
- No percurso local, o registo histórico tem de abranger a emissão
  das 20h e os pontos de apoio utilizados, mesmo com corte às 19h55.
  No percurso operacional, a confirmação retrospetiva permanece no
  treino e a declaração ativa é verificada na emissão e na conclusão.
- O conversor verifica a coerência da auditoria recebida. A saída do
  gerador não contém os históricos nem uma segunda assinatura independente
  que permita voltar a comprovar a identidade física. Uma alteração
  externa à declaração fornecida em memória exige nova consulta à fonte.
- A simulação exige uma função de teste de confiança. A natureza declarada
  pelo gerador não comprova por si só a origem sintética dos dados.
  A aprovação operacional, o treino automático, o envio real pela IA
  e a validação no dashboard continuam pendentes.
- Alvos completos não garantem entradas históricas suficientes.
- Uma potência assumida não equivale a uma potência calibrada.
- A confirmação retrospetiva de hardware é informação de controlo,
  não uma variável preditora.
- O filtro de disponibilidade depende da semântica de recebido_ts
  confirmada pelo responsável pelo servidor.
- A margem de segurança não recupera leituras perdidas.
- A integração por trapézios aproxima a evolução entre amostras;
  transições rápidas podem não estar totalmente representadas.
- A atualidade da aquisição meteorológica não comprova a idade
  da execução do modelo meteorológico.
- A validação do formato ECMWF nos cinco nós não demonstra um ganho
  preditivo. É necessário comparar as cinco séries nas mesmas horas
  com alvos energéticos válidos.
- O âmbito elétrico deve permanecer explícito: no no5, o valor
  transportado pela sala representa dois LEDs.
- O histórico da maquete não deve ser misturado automaticamente
  com os históricos residenciais.

### Relatos históricos e anomalias

Os relatos seguintes referem-se aos períodos indicados.
Não descrevem automaticamente o estado atual dos nós.

As confirmações posteriores do responsável pelo no2 delimitam
períodos de testes e instalação real; os relatos iniciais de
interrupção não significam que a recolha tenha cessado permanentemente.

Informações fornecidas pelo Luís para interpretação do histórico:

- Valores negativos de luminosidade indicam leituras inválidas.
- no1 mudou de luminosidade digital para lux em 24/10, aproximadamente
  à hora de almoço; o instante exato carece de confirmação.
- O PIR da sala do no2 mantinha a presença praticamente constante.
- no2 esteve parado entre 23 e 24/10 e deixou de recolher em 27/10.
- no1 esteve desligado em 29/10, aproximadamente entre 01:39 e 07:51.

Estas informações orientam a análise. O tratamento automático de todas
estas situações ainda não está implementado.

Ocorrência observada em 27/10/2026

Segundo o responsável pelo servidor, uma manutenção deixou a plataforma
indisponível entre as 18h33 e depois das 20h00. O fuso horário deste
relato ficou por confirmar. Os nós no1 e no3 guardaram as leituras em
memória e enviaram-nas após a reposição do serviço. O responsável
confirmou a continuidade dos registos na base de dados para ambos os nós.
O no2 estava desligado e ficou fora desta verificação.

No histórico do no3, as horas iniciadas às 19h e às 20h UTC contêm
180 leituras cada, com intervalos internos de 20 a 21 segundos.
Ambas foram mantidas na análise. A causa desta cadência ficou por confirmar.

No contexto do firmware descrito nesse relato, foi indicada uma fila
em RAM com capacidade para 5 760 leituras, apresentada como equivalente
a 24 horas à cadência de uma leitura a cada 15 segundos.

Essa equivalência não deve ser generalizada a todos os nós sem
confirmar o significado de cada elemento da fila e o número de
divisões enviadas por ciclo.

Um reinício ou corte de alimentação pode eliminar as leituras
ainda não enviadas que estejam apenas em RAM.

## 9. Gestão de configuração

Repositório: https://github.com/LCarvalhoIADE/smartlight_ai
Branch de trabalho: diego.

As alterações da IA devem ficar concentradas na pasta ai/.
Alterações à configuração partilhada devem ser explicadas
e revistas antes do commit.

Dados reais, caches e credenciais não devem entrar nos commits.
Os resultados dos testes devem acompanhar as alterações de código.

O artefacto `.joblib` do ensaio ampliado permanece em `ai/models/`,
num destino ignorado e fora do índice Git. Guardar o SHA-256 devolvido
na gravação num registo local separado e de confiança. Tanto o binário
como o valor concreto do SHA-256 ficam fora da documentação publicada.

Os ficheiros locais de configuração histórica utilizados nas verificações
identificam o nó, a divisão ou âmbito, o período confirmado,
os sensores e as referências energéticas.

Estes registos não são configurações de firmware e não alteram
a API ou a base de dados.

Os dados e configurações locais usados nas verificações foram mantidos
nos caminhos protegidos pelas regras do Git aplicáveis.
A documentação deve preservar a descrição das hipóteses e a fonte
das confirmações sem expor credenciais.

A preparação de commits e a publicação das alterações são realizadas
pelo responsável pelo repositório, após revisão.

## 10. Próximas etapas

### Fase 1 — Encerramento no âmbito validado em 02/12/2026

| Tarefa original | Estado consolidado |
|---|---|
| Consolidar a seleção dos alvos energéticos | Implementada e verificada para as duas origens energéticas |
| Generalizar o processamento por nó e divisão | Módulos reutilizáveis implementados; validação real depende das configurações e dados de cada nó |
| Alargar a estimativa por PWM | Verificada no no3 e utilizada na preparação das entradas do no2 com referência explícita |
| Integrar meteorologia por localização e período | Aquisição por nó implementada; cruzamentos históricos demonstrados no no1 e no3 |
| Preservar previsões meteorológicas e disponibilidade | Aquisição e seleção implementadas; caso real elegível e caso tardio verificados |
| Construir entradas e associar alvos posteriormente | Implementado; caso integrado demonstrado no no3 |
| Rever os critérios de conclusão | Fase encerrada com 573 testes aprovados e com os limites indicados abaixo |

A meteorologia inicial de outubro pertence ao no3.
As aquisições posteriores não ficam limitadas a esse nó.

#### Âmbito demonstrado por nó e pendências

- no3: caso integrado de entradas, alvos e configuração verificado.
- no1: histórico, energia e preparação das entradas com configuração
  verificados na Fase 1. A validação e o teste reservado constam da Fase 2.
- no2: histórico e preparação das entradas das duas divisões
  com configurações e potência assumida verificados.
- no4: cozinha e configuração física comunicadas. Faltam o período
  de estabilidade e a potência de referência.
- no5: cálculo agregado específico verificado; integração desse âmbito
  no dataset e eventual utilização conjunta ainda pendentes.

O encerramento da Fase 1 não implica validação integral dos cinco nós
nem autoriza automaticamente a utilização de todos os históricos no treino.

### Protocolo do teste reservado

O teste do primeiro ensaio do no1, com emissão em 06/11/2026 e dia-alvo
07/11/2026, foi **concluído** segundo o protocolo abaixo. A secção 5
regista os [resultados experimentais](#resultados-experimentais-da-fase-2).

1. Manter as mesmas 18 observações de treino, os preditores na ordem
   registada na secção 5 e os mesmos hiperparâmetros. Reutilizar os
   modelos ajustados. Reproduzir o treino original apenas se necessário
   para recuperar as instâncias, sem reajuste com os dados de validação.
2. Respeitar os cortes históricos e atualizar o histórico do baseline
   para a emissão de teste pelas mesmas regras de disponibilidade,
   janela, configuração e cobertura.
3. Produzir as previsões dos três métodos para a mesma emissão antes
   de associar os alvos. Só depois associar e verificar os alvos do teste.
4. Comparar o MAE dos três métodos nos intervalos comuns. Apresentar
   também o MAE e a cobertura individuais, a cobertura comum, as exclusões
   com os respetivos motivos e as previsões negativas sem truncamento.

O [ensaio temporal ampliado](#ensaio-temporal-ampliado-do-no1) teve um
ajuste próprio com 774 observações. Tanto o dia 07/11/2026 como a semana
de 07 a 13/12/2026 já foram observados e não podem voltar a ser usados
como testes inéditos.

### Trabalho posterior da Fase 2

1. Confirmar a regularidade e a cobertura das aquisições automáticas
   ECMWF das 17h32 UTC. Reservar dias inéditos para avaliar a experiência
   do passo 5 com dados reais, mantendo o modelo v1 separado. Registar
   a cobertura, as exclusões, o MAE e os ganhos globais e por hora local.
2. Avaliar a generalização com novos períodos de teste e outras
   instalações, respeitando a configuração e o âmbito elétrico de cada nó.
3. Numa experiência posterior, estudar a presença histórica como a duração
   do sinal ativo dividida pelo tempo efetivamente observado e elegível.
   A proporção de leituras com presença da agregação inicial não mede
   essa duração.
4. Definir os critérios de aprovação e a política de não negatividade.
   Após validar a declaração real e acordar os prazos, verificar a geração
   diária com o modelo guardado, sem publicação. Medir a duração e os recursos
   necessários no ambiente previsto. Reservar o treino automático para
   uma etapa posterior.
5. Validar o dimensionamento do contentor Docker previsto para a IA,
   implementar o envio autenticado para `previsoes.php` (RF-IA-10)
   e verificar a consulta e a apresentação das previsões no dashboard.
