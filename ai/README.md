# Componente de IA — SmartLight AI

## Objetivo

Prever o consumo energético da iluminação para o dia civil local
seguinte, preservando a identificação da instalação e da divisão
ou do conjunto de circuitos efetivamente medido.

A referência funcional utilizada na preparação é uma emissão
às 20h locais. O dia alvo é delimitado pelas duas meias-noites
locais seguintes, podendo conter 23, 24 ou 25 intervalos horários.

A comparação entre o baseline histórico, a Regressão Linear e o Random
Forest usa o erro absoluto médio (MAE) em mWh, com separação temporal
entre treino, validação e teste.

## Estado atual

Em 01/01/2027, a **Fase 2 está em desenvolvimento**. Após as validações
temporais V1 e V2, o **Random Forest Regressor** foi selecionado como
candidato experimental para a sala do no1. O ajuste final usou 774
observações. No [ensaio temporal ampliado](docs/engenharia_software.md#ensaio-temporal-ampliado-do-no1),
o Random Forest obteve um **MAE de 2,28570113 mWh** no teste reservado
de **07 a 13/12/2026**. Os três métodos produziram 168 previsões cada.
A comparação abrangeu 162 horas com alvo completo (96,43%).

O modelo está guardado localmente em `ai/models/`. A diferença máxima
entre as 168 previsões antes e depois da recuperação foi de **0,0 mWh**.
Esta comparação verifica a persistência. O MAE mede o erro face aos
alvos observados.

Uma nova sessão reproduziu as 168 previsões sem novo treino. O Random
Forest v1 usa apenas a hora local e a energia média da mesma hora na
janela histórica de sete dias. A experiência com meteorologia do passo 5
foi implementada em memória e verificada com dados sintéticos.

No passo 6.1, a [validação meteorológica real](docs/engenharia_software.md#validação-meteorológica-real)
confirmou a compatibilidade das aquisições ECMWF dos cinco nós com
o seletor. O ganho preditivo da meteorologia continua por medir.

No passo 6.2, a IA passou a [simular o envio](docs/engenharia_software.md#envio-simulado)
de previsões fictícias em memória. O servidor já dispõe de `previsoes.php`.
No passo 6.3, o diagnóstico da geração operacional mostrou que o gerador
local classificava como retrospetivo um cálculo concluído às 20h00m01s.
O corte dos sensores às 19h55 também não dispensava a confirmação da
configuração histórica até à emissão das 20h.
Nos passos 6.4 a 6.6, o [ensaio integrado](#ensaio-operacional-em-memória)
ligou a configuração ativa à geração diária, à conversão em Wh e ao
transporte simulado para no1/sala/v1. Os testes usaram dados sintéticos
e um estimador fictício. A execução diária com a instalação real, a
publicação autenticada pela IA e a validação no dashboard estão pendentes.

### Conclusão do primeiro ensaio técnico

O primeiro ensaio técnico, concluído em 16/12/2026, usou a corrente
medida na sala do no1 com tensão assumida de 3,3 V.
O [teste reservado](docs/engenharia_software.md#protocolo-do-teste-reservado)
correspondeu à emissão de 06/11/2026 às 20h UTC para o dia-alvo
07/11/2026. Os três métodos foram avaliados nos mesmos 24 intervalos,
com cobertura de 100% e sem exclusões.

| Método | MAE (mWh) |
|---|---:|
| Baseline | 0,57281774 |
| Regressão Linear | 0,61298583 |
| Random Forest Regressor | 0,51841690 |

O baseline apresentou o menor MAE na validação e o Random Forest
apresentou o menor MAE neste teste. A comparação de dois dias foi
insuficiente para concluir que um dos métodos se generaliza melhor.

Os [resultados experimentais da Fase 2](docs/engenharia_software.md#resultados-experimentais-da-fase-2)
detalham a cobertura do no3 e a comparação dos métodos no no1.

### Fase 1 — Infraestrutura e preparação dos dados

A Fase 1 foi encerrada em 02/12/2026 no âmbito validado.
As verificações seguintes documentam a evolução desta fase.

- Ambiente Python e dependências configurados.
- Amostra JSON de 50 leituras do no3 preservada.
- Exportação TSV recebida com 118 492 registos de no1, no2 e no3.
- Pipeline inicial aplicado às 33 190 leituras do no3 do histórico de 24–30/10/2026.
- Importação TSV com seleção do nó e conversão dos tipos.
- Preparação compatível com hora ausente e luminosidade nula.
- Análise de nulos, intervalos e possíveis interrupções.
- Agregação por hora UTC e divisão: 142 resumos do histórico do no3.
- Meteorologia histórica da Open-Meteo obtida manualmente em JSON.
- 168 horas meteorológicas preparadas para 24–30/10/2026.
- Cruzamento local com os 142 resumos horários do no3.
- Cálculo energético horário implementado e executado para o no1.
- Processadas 5 734 leituras da sala do no1 relativas a 02/11/2026.
- Produzidos 24 resumos energéticos horários.
- Aquisição meteorológica pela API implementada em módulos próprios, distinguindo meteorologia histórica de previsões para o dia seguinte.
- Cruzamentos com meteorologia histórica verificados nos nós no1 e no3.
- 178 testes automáticos aprovados na execução de 09/11/2026.
- Aquisição do histórico SmartLight por nó e período, com autenticação
  pelo cabeçalho X-Chave e paginação.
- Validação reutilizável do histórico: estrutura, timestamps, duplicados, intervalos e cobertura temporal.
- 215 testes automáticos aprovados na execução de 11/11/2026.
- Estimativa energética por PWM implementada e verificada no no3, com potência de referência assumida e explicitamente identificada.
- Validação de recebido_ts e identificação de disponibilidade desconhecida
  nos históricos antigos.
- Seleção de leituras disponíveis na emissão e recálculo da energia
  nos segmentos selecionados, sem unir lacunas.
- Seleção de previsões meteorológicas por nó, dia alvo, corte e idade.
- Preparação de entradas por hora futura e associação posterior dos alvos.
- Verificação de configurações históricas explicitamente fornecidas.
- Caso integrado do no3 com 24 entradas e 24 alvos disponíveis
  para 18/11/2026, preservando a configuração e a origem estimada.
- Verificações adicionais das entradas do no1 e das duas divisões do no2.
- Função específica para o total da iluminação do no5; integração
  desse âmbito no dataset ainda pendente.

## Organização

Na pasta `ai/`, o código e os testes de previsão estão separados dos
módulos de aquisição e preparação de dados.

- `data/raw/` e `data/processed/` guardam os dados originais e preparados localmente.
- `src/` contém os módulos Python. Em `src/previsao/` há oito módulos
  funcionais, além de `__init__.py`. Abrangem o baseline, o treino, a
  avaliação, a experiência com meteorologia, a persistência, a geração
  em memória, a conversão para JSON e o envio simulado.
- `tests/test_previsao/` contém dez ficheiros de testes. A verificação da
  configuração ativa tem testes próprios em `tests/test_verificar_configuracao_operacional.py`.
- `models/` contém o artefacto local do Random Forest e está fora do Git.
- `outputs/` destina-se a resultados, métricas e gráficos.
- `requirements.txt` identifica as dependências do ambiente.

Manter os dados reais, as credenciais, o ambiente virtual, o artefacto
binário e o respetivo SHA-256 fora do Git.

## Executar

Executar na raiz do repositório, com `ai/.venv` ativo.
Os exemplos que usam dados reais exigem os respetivos ficheiros locais.

Os exemplos seguintes preservam os caminhos e períodos utilizados
nas verificações anteriores. Alguns comandos iniciais usam fontes
predefinidas do no3.

Nos módulos que recusam substituir ficheiros, uma nova exportação
exige um destino ainda inexistente. Não apagar resultados anteriores
apenas para repetir um exemplo.

Os comandos de aquisição contactam serviços externos quando executados.
A sua existência não implica agendamento automático.

Importar o histórico do no3 e mostrar as contagens:

```powershell
python -m ai.src.importar_leituras
```

Preparar a amostra JSON e gerar o CSV de leituras:

```powershell
python ai/src/preparar_dados.py
```

Analisar o histórico TSV:

```powershell
python -m ai.src.analisar_qualidade
```

Analisar a amostra JSON:

```powershell
python -m ai.src.analisar_qualidade --amostra
```

Gerar os resumos horários do histórico TSV:

```powershell
python -m ai.src.agregar_por_hora
```

Gerar os resumos horários da amostra JSON:

```powershell
python -m ai.src.agregar_por_hora --amostra
```

Acrescentar --detalhes ao comando de agregação para apresentar
cada resumo horário no terminal.

Preparar a meteorologia horária do JSON local:

```powershell
python -m ai.src.preparar_meteorologia
```

Cruzar o histórico do no3 com a meteorologia:

```powershell
python -m ai.src.cruzar_meteorologia
```

O cruzamento lê os ficheiros originais e reutiliza as funções de
preparação em memória. Não depende da execução prévia dos comandos
que exportam os CSV intermédios.

Calcular energia horária a partir da corrente medida do no1:

```powershell
python -m ai.src.calcular_energia
```

A tensão assumida e o limite entre leituras são configuráveis:

```powershell
python -m ai.src.calcular_energia --tensao 3.3 --limite-intervalo 30
```

### Adquirir um histórico do servidor

```powershell
python -m ai.src.adquirir_historico --no no1 --inicio 2026-11-01 --fim 2026-11-08
```

As datas representam dias completos em UTC, incluindo o dia final.

A chave de leitura ou administração é solicitada de forma oculta.
Opcionalmente, pode ser obtida da variável de ambiente
SMARTLIGHT_API_CHAVE. Não deve ser escrita no código ou versionada.

A autenticação utiliza o cabeçalho X-Chave, sem incluir a chave no URL.
Espaços exteriores da chave são removidos.

O script percorre as páginas, valida o conjunto e guarda o JSON
em ai/data/raw/. Preserva os metadados do nó e os valores das leituras.
Recusa substituir ficheiros existentes ou guardar em destinos
que não estejam ignorados pelo Git.

O parâmetro --destino permite escolher outro ficheiro dentro
de ai/data/raw/. O parâmetro --limite controla as leituras por página.

### Validar um histórico local

```powershell
python -m ai.src.validar_historico --origem ai/data/raw/no1_historico_2026-11-01_2026-11-08.json --no no1
```

Apresenta contagens, valores nulos, intervalos por divisão e cobertura
temporal segundo um limite provisório de 30 segundos.
O limite pode ser alterado através de --limite-intervalo.

Não modifica o ficheiro original nem cria ficheiros de saída.
A cobertura temporal não equivale à cobertura energética.

Apresenta também recebido_ts ausente, nulo ou disponível,
as diferenças entre receção e medição e as chegadas inconsistentes.

Históricos sem recebido_ts continuam aceites para análise histórica,
mas a disponibilidade passada das leituras permanece desconhecida.

Este comando não aplica o filtro de disponibilidade para uma emissão.

### Limitações da aquisição

A paginação utiliza OFFSET. Alterações no histórico durante a consulta
podem afetar a consistência das páginas; o cliente não garante uma
fotografia imutável da base de dados.

Se ocorrer uma falha, a aquisição é interrompida. Não existe ainda
retoma automática nem repetição automática dos pedidos.

adquirir_historico.py e validar_historico.py não consultam a Open-Meteo.
A aquisição meteorológica utiliza módulos próprios.

O conjunto meteorológico inicial de outubro pertence ao no3.
As aquisições posteriores devem preservar a identificação do nó,
da localização e do período, sem reutilização automática entre instalações.

### Analisar a cobertura energética

```powershell
python -m ai.src.analisar_cobertura_energia --origem ai/data/raw/no1_historico_2026-11-01_2026-11-08.json --no no1 --detalhes
```

O módulo reutiliza a validação e o cálculo energético existentes.
Apresenta resultados por dia UTC e divisão, incluindo horas com
cobertura completa, parcial ou nula e contagens de correntes ausentes.

Exige um período de dias UTC completos. Não altera os dados,
não cria ficheiros nem preenche falhas.

Cobertura completa significa 3 600 segundos integrados segundo
as hipóteses utilizadas; não comprova a precisão física das medições.

### Preparar o alvo energético

```powershell
python -m ai.src.preparar_alvo_energia --origem ai/data/processed/no1_energia_2026-11-01_2026-11-08.csv --destino ai/data/processed/no1_alvo_energia_2026-11-01_2026-11-08.csv --no no1
```

Seleciona horas com 3 600 segundos integrados e energia válida.
Preserva energia zero quando a cobertura é completa.

Valida identificação, timestamps, duplicados, unidades, cobertura
e consistência das hipóteses de cálculo por divisão.

Horas parciais ou sem cobertura são excluídas, mantendo as lacunas.
Não preenche dados nem acrescenta meteorologia.
O CSV original é preservado e o destino não pode existir.

Antes da execução, confirmar que o destino está ignorado pelo Git.
Este módulo exige um destino dentro de ai/data/processed,
mas não verifica automaticamente as regras do Git.

A saída contém apenas o alvo energético selecionado,
não o conjunto completo de treino.

### Estimar energia por PWM

```powershell
python -m ai.src.estimar_energia_pwm --origem ai/data/raw/no3_historico_2026-11-10_2026-11-10.json --destino ai/data/processed/no3_energia_estimada_2026-11-10.csv --no no3 --divisao sala --potencia-referencia-mw 17.9 --limite-intervalo 30
```

A potência de referência é obrigatória e representa a potência
assumida a 100% de PWM, em mW.

O módulo estima potência proporcional a led_pct e integra pelos
intervalos reais, usando trapézios e divisão nas fronteiras horárias UTC.

Os resultados têm origem estimativa_pwm_potencia_assumida.
Não são criadas medições de corrente nem preenchidas falhas.
O ficheiro original é preservado e o destino não pode existir.
Confirmar que o destino está ignorado pelo Git antes da execução.

A referência de 17,9 mW foi assumida para esta execução do no3;
não constitui uma calibração desta instalação.

preparar_alvo_energia.py aceita energia obtida de corrente medida
com tensão assumida e estimativa por PWM.

Preserva a origem energética e a referência aplicável.
Os campos de referência não aplicáveis ficam vazios.
A seleção não transforma uma estimativa numa medição física.

### Utilizar os módulos de previsão

Os oito módulos de `ai.src.previsao` expõem funções Python.
O gerador e o conversor também podem ser usados no terminal.

- **`baseline.py`** — `prever_baseline(entradas, *entradas_adicionais)`
  usa entradas verificadas da Fase 1, sem alvos futuros. Seleciona a
  ocorrência completa mais recente da mesma hora local e indica a cobertura.
- **`treinar_modelos.py`** — `treinar_regressao_linear(linhas, corte_treino)`
  e `treinar_random_forest(linhas, corte_treino)` recebem linhas históricas
  com alvos associados. Ambas usam `preparar_treino` para selecionar as
  observações elegíveis e os preditores.
- **`avaliar_modelos.py`** — `produzir_previsoes(entradas, linear, floresta)`
  recebe as entradas da nova emissão sem alvos e os dois resultados de
  treino. Calcula também o baseline. Só depois de obter os alvos se chama
  `avaliar_modelos(resultado, alvos)` para comparar o MAE de cada método
  nos seus pares válidos e nos intervalos comuns aos três.
- **`experiencia_meteorologia.py`** — `ajustar_pares(linhas, corte)`
  ajusta a Regressão Linear e o Random Forest com e sem meteorologia
  aos mesmos intervalos. `prever_pares(entradas, ajustes)` produz as
  quatro séries e o baseline antes de associar os alvos. Passar os
  pares `(resultado, alvos)` a `resumir_experiencia(emissoes)` para obter
  o MAE, a cobertura, as exclusões e os ganhos globais e por hora local.
  `resumir_referencia(emissoes)` recebe os resultados dos três métodos
  originais de `produzir_previsoes` e os respetivos alvos, sem exigir ECMWF.
- **`persistencia.py`** — `guardar_rf(treino, *, configuracao_sha256)`
  grava o ajuste experimental do no1 sem substituir ficheiros e devolve
  o caminho e o SHA-256 do artefacto. `carregar_rf(sha256_esperado, *, configuracao_sha256)`
  verifica a integridade antes do carregamento e devolve o dicionário
  validado com o modelo e os metadados.
  A seleção explícita usa `selecao=SelecaoRF(...)` nas duas funções.
- **`gerar_previsoes.py`** — indicar `--no`, `--divisao` e `--versao` em
  conjunto ou omitir os três para usar no1/sala/v1. Consultar as opções
  com `python -m ai.src.previsao.gerar_previsoes --help`. O consumo
  conjunto do no5 fica fora da seleção por divisão.
- **`converter_previsoes.py`** — `converter_previsoes(dia)` aceita uma
  simulação local ou reprodução retrospetiva e devolve JSON com a energia
  em Wh segundo a [proposta de contrato](docs/contrato_previsoes.md) `proposta-0.1`.
  No terminal, `python -m ai.src.previsao.converter_previsoes` lê o JSON
  do gerador pela entrada padrão. Usar `--ficticio` para dados simulados.
- **`enviar_previsoes.py`** — `simular_envio(dia, *, transporte)` exige um
  `TransporteSimulado` e aceita apenas `simulacao_local`. Para um dia
  sintético, prepara o `POST /previsoes.php` exclusivamente em memória,
  com chave fictícia e o JSON em Wh de `converter_previsoes(dia, ficticio=True)`.
  Faz uma única chamada ao transporte. Só aceita uma confirmação simulada
  HTTP 200 com `guardada` ou `repetida` e o mesmo `id_emissao`. A resposta
  `repetida` confirma a existência do identificador. O servidor não compara
  os conteúdos das duas emissões.

**Carregar apenas artefactos `joblib` de origem confiável.** Conservar
o SHA-256 da gravação separadamente. A persistência usa `joblib==1.6.0`,
já incluído em `ai/requirements.txt`. A recuperação exige a configuração
histórica correspondente e as versões exatas de Python, NumPy, pandas,
scikit-learn, SciPy e joblib registadas no artefacto.

### Ensaio operacional em memória

Usar apenas dados sintéticos, um estimador fictício e um relógio
controlado. As funções seguintes são interfaces Python. O comando de
[teste da integração](#comandos-de-teste) simula o carregamento do modelo.
Os identificadores RF-IA-20 (configuração) e RF-IA-21 (geração) são
provisórios. O envio para a API (RF-IA-10) está parcialmente implementado.

1. **Configuração (6.4).** `verificar_configuracao_operacional` confere a
   identidade física do registo histórico, da declaração ativa e do modelo.
   Verifica a continuidade quando há pontos que dependem do período
   histórico. Na sobreposição, cada ponto conta uma vez.
2. **Geração (6.5).** `gerar_previsoes_operacionais(historicos, registo, ativa, *, sha256_esperado, idade_maxima, tolerancia)`
   determina o dia em `Europe/Lisbon`. O corte é às 19h55 e a emissão
   nominal às 20h. O início e o fim do cálculo são registados à parte.
   O treino conserva `confirmacao_retrospetiva` e a emissão usa
   `configuracao_operacional`.
3. **Conversão e envio (6.6).** `converter_exemplo_operacional(dia, *, tolerancia)`
   produz exclusivamente um exemplo fictício em Wh, identificado pela
   emissão nominal. `simular_envio_operacional(dia, *, tolerancia, transporte)`
   exige um `TransporteSimulado` e verifica a hora antes da entrega.
   Preserva as horas indisponíveis com `null` e motivo. Um dia sem
   previsões disponíveis pode ser convertido para inspeção e fica
   bloqueado para envio.

No passo 6.6.1-A, o conversor passou a verificar a plausibilidade temporal
do total e dos subtotais histórico e ativo (REV-01). A reconstrução da
auditoria exigiria os instantes originais das leituras. O gerador e o
conversor exigem que o modelo tenha sido criado entre o corte de treino
e a emissão, inclusive (REV-02). No fim do cálculo, o gerador revalida
os tipos, a revisão, o estado, a identidade e a vigência da declaração
recebida e compara-a com a cópia inicial (REV-03).

O ensaio usou uma tolerância experimental de cinco minutos. O resultado
mantém `publicacao_autorizada=False`. As interfaces locais anteriores
continuam a recusar diretamente a natureza `operacional`.

### Resultados horários para análise local

Em `avaliar_modelos.py`, `exportar_resultados_horarios(avaliacao)` devolve
o CSV em memória. Aceita uma avaliação ou uma lista de avaliações.
O argumento `experiencia` identifica o ensaio. A gravação exige um
`destino` novo em `ai/outputs/`, ignorado pelo Git e fora do índice.

Cada linha identifica um método e um intervalo UTC. A previsão, o alvo
e o erro absoluto estão em mWh. O CSV usa UTF-8, vírgula e ponto decimal.
Preservar zeros e deixar as ausências em branco. A reprodução retrospetiva do
Random Forest v1 para no1/sala, de 07/12/2026, foi gravada e verificada em
`ai/outputs/no1_sala_rf_reproducao_2026-12-07.csv`.
As 24 previsões convertidas para Wh coincidiram com os valores do CSV
divididos por 1 000. Apenas 20 tinham alvo válido para avaliar o erro.
O JSON contém as previsões e os seus metadados, sem alvos nem erros.
A reprodução foi local. A secção sobre a [integração com o servidor](docs/engenharia_software.md#integração-com-o-servidor)
descreve o envio em Wh e a consulta de previsões por nó e divisão.

## Entrada e saída

Caminhos relativos à raiz do repositório:

| Entrada | Operação | Saída |
|---|---|---|
| ai/data/raw/no3_amostra.json | Preparação da amostra | ai/data/processed/no3_preparado.csv |
| ai/data/raw/no3_amostra.json | Agregação com --amostra | ai/data/processed/no3_por_hora.csv |
| ai/data/raw/leituras.tsv | Agregação do histórico do no3 | ai/data/processed/no3_historico_por_hora.csv |
| ai/data/raw/no1_historico_2026-11-02.json | Cálculo energético horário do no1 | ai/data/processed/no1_energia_2026-11-02.csv |

A importação e a análise de qualidade apresentam resultados no
terminal, sem criar ficheiros.

A função preparar valida algumas regras dos dados, rejeita duplicados
por (no_id, divisao, ts), ordena as leituras e acrescenta data_utc.
É reutilizada pela análise e pela agregação.

Os originais são preservados. A saída do histórico é separada da amostra.

Alguns scripts iniciais substituem os seus CSV de saída.
calcular_energia.py passou a recusar destinos existentes.
Os restantes módulos devem ser consultados individualmente:
não existe uma regra única de substituição para todos os comandos.

O campo hora é opcional. Quando não existe na entrada, fica None.
O instante UTC é sempre calculado a partir de ts.

NULL e células vazias nos campos de luminosidade do TSV são convertidos
para None. No CSV, None é representado por uma célula vazia.

Os caminhos meteorológicos seguintes correspondem à validação inicial do no3 de outubro e são preservados como exemplos históricos.

O caso integrado posterior do no3 produziu, em ai/data/processed/:

- no3_entradas_emissao_2026-11-17_configurada.csv;
- no3_alvos_2026-11-18_configurados.csv;
- no3_entradas_com_alvos_emissao_2026-11-17_configurada.csv.

Representam 24 entradas para o dia alvo 18/11 e a associação
posterior de 24 alvos disponíveis, com configuração identificada.

As entradas originais foram preservadas.
O CSV associado contém alvos e informação de controlo, pelo que
não deve ser utilizado integralmente como matriz de preditores.

Os dados reais permanecem locais e fora do Git.

Meteorologia original:
- ai/data/raw/no3_meteo_2026-10-24_2026-10-30.json

Meteorologia horária preparada:
- ai/data/processed/no3_meteo_2026-10-24_2026-10-30_horario.csv

Histórico cruzado:
- ai/data/processed/no3_historico_com_meteorologia.csv

O cruzamento utiliza leituras.tsv e o JSON meteorológico.
Os dados diários permanecem no JSON original e ainda não são validados
nem utilizados no cruzamento.

Os módulos da Fase 1 indicados abaixo podem ser consultados
com --help, sem adquirir dados nem exportar resultados:

```powershell
# Aquisição de meteorologia histórica por localização do nó.
python -m ai.src.adquirir_meteorologia --help

# Cruzamento dos alvos com meteorologia histórica.
python -m ai.src.cruzar_alvo_meteorologia --help

# Aquisição e seleção de previsões meteorológicas.
python -m ai.src.adquirir_previsao_meteorologica --help
python -m ai.src.selecionar_previsao_meteorologica --help

# Disponibilidade dos sensores e recálculo da energia histórica.
python -m ai.src.selecionar_leituras_disponiveis --help
python -m ai.src.preparar_energia_disponivel --help

# Associação das fontes e preparação das entradas futuras.
python -m ai.src.preparar_contexto_emissao --help
python -m ai.src.preparar_dataset_entradas --help

# Associação dos alvos depois da ocorrência das horas.
python -m ai.src.associar_alvos_energia --help

# Verificação da configuração nas entradas e nos alvos.
python -m ai.src.verificar_configuracao_historica entradas --help
python -m ai.src.verificar_configuracao_historica alvos --help
```

A preparação utiliza inicialmente:

- Margem dos sensores de cinco minutos.
- Margem meteorológica de cinco minutos, independente da dos sensores.
- Idade máxima da aquisição meteorológica de 12 horas relativamente
  à emissão.
- Janela histórica de sete dias.
- Limite de integração entre leituras de 30 segundos.

Estes parâmetros são configuráveis e provisórios.

As entradas históricas exigem:

    ts <= recebido_ts <= corte

A energia é recalculada após a seleção, preservando segmentos e lacunas.
Uma hora completa exige 3 600 segundos integrados.

A janela histórica termina na fronteira horária anterior ou coincidente
com o corte dos sensores. A janela inicial corresponde a 168 horas
decorridas; o dia alvo, por sua vez, respeita as meias-noites locais
e pode conter 23, 24 ou 25 horas.

A previsão meteorológica deve pertencer ao mesmo nó e dia alvo,
respeitar o corte inclusivo e a idade máxima.
A idade refere-se à aquisição, não à execução do modelo meteorológico.
Meteorologia histórica não substitui previsões indisponíveis.

No modo padrão da Forecast API da Open-Meteo, o seletor exige
`selecao_modelo="padrao_da_api"` e rejeita pedidos que incluam
`models` ou `run`. Com estas regras, o seletor aceitou a
recolha automática do no1 de 22/12 para o dia 23/12. A opção `--ecmwf`
de `selecionar_previsao_meteorologica` restringe a seleção à execução
das 06h UTC do ECMWF IFS na Single Runs API. Em Python, usar
`ecmwf=True` em `selecionar`, `associar` ou `preparar`.

O seletor assinalou a recuperação de 10/12 para 11/12 como retrospetiva.
As 14h UTC são uma estimativa. Essa recuperação fica fora das entradas
diárias e da comparação com e sem meteorologia. No conjunto do no1,
a recuperação de 27/12 também ficou excluída, preservando a lacuna
da aquisição automática desse dia.

Com `ecmwf=True`, o seletor aceitou cinco documentos de aquisição
automática, um por nó, relativos à execução de 29/12/2026 às 06h UTC
para o dia-alvo 30/12/2026.
A disponibilidade comprovada corresponde ao fim de cada consulta,
entre as 12h07m37s e as 12h07m43s UTC. Os 120 intervalos meteorológicos
não constituem 120 pares de avaliação energética. Esta verificação
não envolveu leituras energéticas, treino ou cálculo do MAE.

Para o passo 5, usar `preparar_entradas(..., ecmwf=True)` com a
configuração histórica verificada. Só é elegível a aquisição automática
do ECMWF IFS das 06h UTC do dia da emissão. A disponibilidade deve
ficar entre 12 horas e cinco minutos antes das 20h locais, inclusive.
As variantes meteorológicas acrescentam `meteo_cloud_cover` e
`meteo_shortwave_radiation`. Preservam zeros e excluem dados ausentes
ou inválidos. Um ganho meteorológico positivo indica menor MAE nos
intervalos comuns às cinco séries. O modelo v1 permanece inalterado.

Os alvos futuros são associados posteriormente e não recebem
o corte da emissão aplicado às entradas.
Os campos `alvo_*` e `qa_*` ficam fora dos preditores.

## Limitações atuais

- O envio simulado não contacta a API. Não verifica autenticação real, gravação no servidor nem leitura pelo dashboard.
- Em `gerar_previsoes`, a criação do modelo ou o fim do cálculo após as 20h da emissão implica reprodução retrospetiva. O registo histórico tem de abranger a emissão e os pontos de apoio.
- O responsável do no1 confirmou a ausência de alterações físicas ou de
  firmware de 16/12/2026 até à comunicação de 29/12. Na
  [confirmação posterior](docs/engenharia_software.md#confirmações-entretanto-obtidas),
  indicou que a configuração atual pode ser considerada ativa até
  comunicar uma alteração. Os períodos históricos permanecem inalterados.
- O passo 6.7 fica reservado à criação e validação da declaração operacional
  real e à verificação da continuidade. A idade máxima continua obrigatória.
  Os prazos de validade e tolerância estão por definir. A assinatura física
  não deteta alterações de firmware.
- O treino inicial usou apenas 18 observações da sala do no1. As previsões negativas da Regressão Linear entraram no cálculo do MAE sem truncamento, tanto na validação como no teste.
- A seleção experimental aplica-se à sala do no1. A generalização para outras instalações continua por avaliar e a aprovação operacional está pendente.
- A semana de 07 a 13/12/2026 já foi observada e não pode servir como teste inédito de novas experiências.
- A amostra JSON de 50 leituras do no3 destina-se a validar o processamento.
- No histórico digital do no3, luz_pct é nulo.
- Os valores nulos são preservados, ficando vazios no CSV.
- led_pct indica a intensidade comandada ao LED, não energia medida.
- O cálculo baseado em corrente foi verificado no no1 com tensão assumida de 3,3 V. No no5, a corrente abrange conjuntamente os dois LEDs e exige identificação explícita do âmbito total.
- O resultado representa o circuito de iluminação, incluindo LED e resistência.
- A integração por trapézios assume variação linear da potência entre leituras consecutivas.
- O limite de 30 segundos é uma hipótese provisória e configurável.
- Intervalos superiores ao limite ou com corrente ausente, negativa ou não finita são excluídos e contabilizados.
- A cobertura energética corresponde aos segundos efetivamente integrados.
- Os períodos exteriores à primeira e à última leitura ficam sem estimativa.
- A média de aproximadamente 70 ms do INA219 pode produzir efeitos transitórios após alterações do PWM, segundo o responsável pelo firmware.
- As correntes medidas são preservadas, incluindo valores positivos quando led_pct é zero.
- A estimativa por PWM está implementada, foi verificada no no3 e utilizada na preparação das entradas do no2. As referências de 17,9 mW no no3 e 18,5 mW por LED no no2 são assumidas, sem calibração individual.
- O cruzamento meteorológico inicial é local, histórico e específico do no3. Os módulos posteriores permitem aquisição por nó e seleção de previsões meteorológicas elegíveis.
- No fluxo meteorológico inicial, a associação da localização ao no3 foi manual. Nas aquisições posteriores, a localização fornecida deve corresponder à instalação e ao período analisado.
- Meteorologia histórica não representa uma previsão disponível antecipadamente. O conjunto cruzado destina-se à análise do passado.
- A regularidade da aquisição diária ECMWF agendada para as 17h32 UTC permanece por confirmar.
- As variáveis da secção diária do JSON meteorológico inicial ainda não foram validadas nem integradas.
- Cruzar uma hora parcial do ESP32 com meteorologia não completa as leituras em falta.
- As médias horárias não são ponderadas pelo tempo.
- Horas sem leituras não são preenchidas.
- Um resumo horário não comprova que a hora está completa.
- A proporção de leituras com presença não representa o tempo exato de ocupação.
- Os testes verificam regras do código, não a precisão dos sensores.
- Os comandos iniciais de análise e agregação continuam orientados para os exemplos do no3. Os módulos posteriores recebem nó e divisão quando aplicável; a validação real varia por instalação.
- Intervalos superiores a 30 segundos geram alertas configuráveis, mas não confirmam perda de dados.
- A análise cobre apenas os intervalos internos dos dados disponíveis.
- O histórico inicial do no3 abrange 24 a 30 de outubro de 2026, com dias parciais.
- luz_raw tem 2 519 valores ausentes no histórico do no3. Esta contagem não descreve as aquisições posteriores de novembro.
- hora ausente no TSV não significa ausência de timestamp.
- numero_leituras_luz_raw conta valores disponíveis, não medições fisicamente validadas.
- A validação física permanece parcial e varia por campo e módulo. A verificação da configuração histórica não descobre automaticamente avarias ou mudanças de unidades. O tratamento de correntes inválidas não implica validação completa dos restantes sensores.
- Não se devem misturar luminosidade digital, valores analógicos e lux.
- Históricos sem recebido_ts não comprovam disponibilidade numa emissão.
- O caso integrado do no3 tem histórico de entrada limitado, apesar de possuir 24 alvos disponíveis.
- No no4, já foram comunicadas a divisão ativa (cozinha) e a configuração física. Faltam o período de estabilidade e a potência de referência.
- No no5, calcular_total_iluminacao utiliza a corrente conjunta transportada no registo da sala; não calcula energia individual de cada divisão.
- A tensão do no5 é assumida como 3,3 V. O corte provisório de qualidade de 30/11 às 22h UTC não representa uma alteração física.
- A interpretação de led_pct no firmware final do no5 continua por confirmar; o cálculo pela corrente conjunta não depende dele.
- A integração do total do no5 no dataset permanece pendente. Não foi autorizada a mistura com os históricos residenciais.

## Implementação e testes

O projeto segue o Modelo em V. A [Engenharia de Software](docs/engenharia_software.md)
relaciona os requisitos com os testes e as verificações manuais.

No passo 6.6.1-A, passaram **1 214 testes e 52 subtestes** em **20,09 s**.
Os **175 testes** de geração e integração operacionais passaram em
**9,92 s** e estão incluídos nos 1 214.

Em 01/01/2027, o passo 6.6 registou **1 182 testes e 52 subtestes**
aprovados em **19,54 s**. A suite inclui os 92 testes da integração.
Os passos 6.4 e 6.5 tinham registado, respetivamente, **1 039** e
**1 090 testes**, ambos com 52 subtestes adicionais.

No [ensaio semanal sintético](docs/engenharia_software.md#ensaio-semanal-sintético),
40 321 pontos de apoio e medição permitiram verificar os 24 intervalos
de 31/12/2026. A soma de 79,2 mWh correspondeu a 0,0792 Wh.
O ensaio verifica o processamento e a conversão. A precisão preditiva
do Random Forest foi avaliada separadamente no teste reservado.

No passo 6.2, a suite completa registou **970 testes e 52 subtestes**
aprovados em **13,51 s**. Os **56 testes** de `test_enviar_previsoes.py`
passaram em **3,09 s** e estão incluídos nos 970. Os subtestes contam-se
à parte.

Em 28/12/2026, passaram **914 testes e 52 subtestes** na suite completa.
Os **46 testes específicos** da experiência com meteorologia estão
incluídos nos 914 e usaram dados sintéticos. A verificação manual do
passo 6.1 e os testes T61 a T66 do servidor ficam fora desta contagem.

Antes do passo 5, passaram **868 testes e 52 subtestes** na execução local.
Os 868 incluem os 832 anteriores, os 32 testes do conversor e quatro
novos testes do modo padrão da Forecast API.

Em 27/12/2026, passaram **113 testes** de seleção meteorológica,
contexto da emissão e entradas numa cópia de trabalho isolada.
O conjunto inclui 20 casos sintéticos do ECMWF.

Em 26/12/2026, passaram **812 testes e 52 subtestes** em 13,77 s.
Os 58 testes de avaliação e exportação passaram em 12,44 s e estão
incluídos nos 812. O ponto anterior de 804 testes e 52 subtestes
encerrou a ressalva sobre `revisao_artefacto`.

Na verificação inicial da persistência passaram **778 testes**
(573 da Fase 1 e 205 da Fase 2) e **12 subtestes aprovados**. Os subtestes
contam-se separadamente.

### Comandos de teste

```powershell
# Seleção meteorológica, contexto da emissão e entradas
python -m pytest ai/tests/test_selecionar_previsao_meteorologica.py ai/tests/test_preparar_contexto_emissao.py ai/tests/test_preparar_dataset_entradas.py -q

# Módulos da Fase 2, individualmente
python -m pytest ai/tests/test_previsao/test_baseline.py -q
python -m pytest ai/tests/test_previsao/test_treinar_modelos.py -q
python -m pytest ai/tests/test_previsao/test_avaliar_modelos.py -q
python -m pytest ai/tests/test_previsao/test_experiencia_meteorologia.py -q
python -m pytest ai/tests/test_previsao/test_persistencia.py -q
python -m pytest ai/tests/test_previsao/test_gerar_previsoes.py -q
python -m pytest ai/tests/test_previsao/test_converter_previsoes.py -q
python -m pytest ai/tests/test_previsao/test_enviar_previsoes.py -q

# Configuração, geração e integração sintética dos passos 6.4 a 6.6
python -m pytest ai/tests/test_verificar_configuracao_operacional.py -q
python -m pytest ai/tests/test_previsao/test_geracao_operacional.py -q
python -m pytest ai/tests/test_previsao/test_integracao_previsoes_operacionais.py -q

# Fase 2
python -m pytest ai/tests/test_previsao -q

# Suite completa da componente de IA
python -m pytest ai/tests -q
```

### Fase 2 — Previsão, avaliação e persistência

A tabela conserva as contagens da persistência inicial de 17/12/2026.

| Módulo | Testes | Regras verificadas |
|---|---:|---|
| Baseline | 59 | Referência histórica, cobertura e dias de 23, 24 ou 25 horas |
| Treino | 87 (74 anteriores + 13 novos) | Cortes, preditores e ajuste da Regressão Linear e do Random Forest |
| Avaliação | 50 | Previsão sem alvos futuros, MAE individual e comum, exclusões e valores negativos |
| Persistência | 9 | Gravação protegida, integridade, compatibilidade e equivalência após recuperação |

Antes da persistência, a Fase 2 tinha 196 testes aprovados em 4,49 segundos
e a suite completa tinha 769 em 8,36 segundos.

### Fase 1 — Verificações e contagens históricas

Os testes iniciais da Fase 1 abrangem as seguintes verificações.

- Preservação dos dados originais e de luz_pct nulo.
- Conversão do timestamp para UTC.
- Ordenação cronológica.
- Rejeição de duplicados.
- Rejeição de determinados valores inválidos.
- Rejeição de campos em falta e de uma lista vazia.
- Resumo de qualidade e contagem de nulos.
- Separação dos intervalos por divisão.
- Tratamento de grupos com uma única leitura.
- Fronteira dos alertas: 30 segundos sem alerta e 31 com alerta.
- Configuração do limite e rejeição de limites inválidos.
- Preservação da entrada durante a análise.

Os 573 testes da Fase 1 distribuem-se por 22 grupos, incluindo os
casos parametrizados.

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

Os testes adicionais verificam seleção do nó, conversão de tipos,
NULL e células vazias, estrutura do TSV, UTF-8 com BOM,
hora opcional e contagem de luz_raw disponível.

A seleção das fontes nos comandos e a geração do CSV do histórico
foram também verificadas manualmente.
Os testes meteorológicos verificam unidades, tipos, limites,
preservação de nulos, UTC e sequência horária.

Os testes do cruzamento verificam alinhamento temporal, passagem
da meia-noite, preservação das entradas e rejeição de duplicados,
horas necessárias em falta e nós diferentes de no3.

Os testes posteriores abrangem também:

- Aquisição paginada e autenticação.
- recebido_ts e compatibilidade com históricos antigos.
- Disponibilidade das leituras e motivos de exclusão.
- Integração por segmentos e cobertura recalculada.
- Seleção meteorológica por nó, dia alvo, corte e idade.
- Contexto de emissão e preparação das entradas futuras.
- Associação posterior dos alvos, preservando as entradas.
- Verificação das configurações históricas fornecidas.
- Proteção da exportação energética contra substituição.
- Cálculo do total da iluminação sem inventar medições individuais.

As consultas reais são verificações manuais de integração.
Os testes não comprovam calibração física, suficiência estatística
ou capacidade de generalização dos modelos.

Os testes energéticos verificam conversão de unidades, preservação
da entrada, integração por trapézios, divisão nas fronteiras horárias,
conservação da energia, configuração e fronteira do limite temporal,
exclusão de intervalos com corrente inválida, corrente zero,
leitura isolada, separação de divisões e rejeição de duplicados
e respostas com mais páginas.

## Próximas etapas

1. Confirmar a regularidade e a cobertura das aquisições ECMWF das
   17h32 UTC. Reservar dias inéditos para medir o ganho da meteorologia
   face a cada modelo de base e comparar as cinco séries nas mesmas horas.
2. Avaliar a generalização com novos períodos de teste e outras
   instalações, respeitando a configuração de cada nó.
3. Numa experiência posterior, estudar a presença histórica pela duração
   do sinal ativo dividida pelo tempo efetivamente observado e elegível.
4. Definir critérios de aprovação e uma política de não negatividade.
   Após validar a declaração ativa e acordar os prazos, verificar
   a geração diária com o modelo guardado, sem publicação.
   Reservar o treino automático para uma etapa posterior.
5. Validar o dimensionamento do contentor Docker previsto para a IA,
   implementar o envio autenticado para `previsoes.php` e confirmar
   que o dashboard apresenta a emissão e os intervalos esperados.
