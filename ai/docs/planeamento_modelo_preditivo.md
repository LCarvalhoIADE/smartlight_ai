# Planeamento do Modelo Preditivo — SmartLight AI

Data: 12/12/2026  
Estado: documento de planeamento para a Milestone 3  
Entrega prevista: 18/12/2026, segundo o levantamento da aula; confirmar no enunciado oficial.

## 1. Problema e objetivos

A componente de IA pretende fazer regressão do consumo energético da iluminação.

A referência funcional é uma emissão às 20h locais da instalação. O objetivo é prever o consumo por hora durante o dia civil local seguinte completo, preservando a identificação do nó e da divisão ou do conjunto de circuitos efetivamente medido.

Os instantes são tratados internamente em UTC. O dia-alvo é delimitado pelas meias-noites locais e pode conter 23, 24 ou 25 intervalos horários. Um total diário só será apresentado como completo quando todos os intervalos esperados tiverem previsões válidas.

A avaliação planeada compara:

- Baseline histórico documentado.
- Regressão Linear.
- Random Forest Regressor.

A métrica principal é o MAE, com separação temporal dos dados. RMSE poderá ser considerado como métrica complementar, mas não está aprovado como requisito.

## 2. Sensores e origem dos dados

As fontes previstas são os históricos da API SmartLight e as previsões horárias da Open-Meteo que tenham sido adquiridas e disponibilizadas antes da emissão. A meteorologia histórica não substitui uma previsão indisponível.

| Nó | Configuração e medições relevantes | Origem energética e limitações |
|---|---|---|
| no1 | Sala; BH1750, LD2410C e INA219; um LED vermelho com resistência de 220 Ω. A instalação do INA219 e do LD2410C foi reportada em 01/11/2026, aproximadamente às 13h; o período 02–08/11 foi indicado como estável. | Corrente medida com tensão de 3,3 V assumida. Não equivale a uma medição direta de energia. |
| no2 | Corredor e quarto; dois LEDs amarelos, cada um com resistência de 220 Ω; PIR no corredor, HC-SR04 no quarto e LDR analógico partilhado, fisicamente no quarto. | Sem INA219. Estimativa por PWM com referência assumida de 18,5 mW por LED, sem calibração individual no no2. |
| no3 | Sala; um LED, luminosidade digital e PIR. | Sem INA219. Estimativa por PWM com referência assumida de 17,9 mW, sem calibração individual. |
| no4 | Cozinha; PIR, LDR digital, um LED e resistência de 220 Ω. | Estimativa por PWM prevista. Permanecem por recuperar ou confirmar o período de estabilidade e a potência de referência assumida. |
| no5 | Sala e quarto da maquete; dois PIR, BH1750 partilhado, INA219 e dois LEDs com resistências individuais de 220 Ω. O INA219 mede a corrente conjunta dos dois circuitos. | Corrente medida com tensão de 3,3 V assumida. Representa o total da iluminação, não apenas a sala onde o valor é transportado. A integração no dataset e a utilização no treino continuam pendentes. |

A existência de dados ou de um módulo não aprova automaticamente um nó, período ou configuração para treino. A adequação deve ser analisada por nó, divisão ou âmbito, origem energética, configuração e cobertura.

## 3. Unidade de observação e estrutura do dataset

Uma linha de entrada corresponde a uma hora futura de uma divisão ou âmbito elétrico, associada a uma emissão. Os alvos energéticos só são associados posteriormente.

Os nomes abaixo são os encontrados em `preparar_dataset_entradas.py`, `preparar_alvo_energia.py`, `associar_alvos_energia.py` e `verificar_configuracao_historica.py`.

| Campo ou grupo | Tipo e unidade | Função |
|---|---|---|
| `no_id`, `divisao` | Texto | Identificação do nó e divisão no dataset atual. |
| `emissao_utc` | Timestamp ISO 8601 | Instante da emissão normalizado para UTC. |
| `fuso`, `data_alvo_local` | Texto: fuso IANA e data `AAAA-MM-DD` | Contexto local da previsão. |
| `inicio_hora_alvo_utc`, `fim_hora_alvo_utc` | Timestamps ISO 8601 | Limites do intervalo futuro. |
| `inicio_hora_alvo_local`, `hora_local`, `dia_semana`, `mes` | Timestamp local e inteiros | Variáveis de calendário disponíveis na emissão. |
| `energia_ultima_hora_mWh` | Número ou nulo, mWh | Energia da última hora histórica completa, em ordem cronológica. Não significa “última ocorrência da mesma hora local”. |
| `idade_ultima_hora_h` | Número ou nulo, horas | Idade da última hora histórica completa. |
| `energia_media_mesma_hora_mWh` | Número ou nulo, mWh | Média das horas completas da janela com a mesma hora local. É uma feature existente; não é a regra do baseline. |
| `n_horas_mesma_hora` | Inteiro | Quantidade de horas completas utilizadas nessa média. |
| `meteo_cloud_cover`, `meteo_relative_humidity_2m`, `meteo_cloud_cover_low`, `meteo_cloud_cover_mid`, `meteo_cloud_cover_high` | Número ou nulo, % | Features candidatas da previsão meteorológica. |
| `meteo_temperature_2m` | Número ou nulo, °C | Feature candidata da previsão meteorológica. |
| `meteo_precipitation` | Número ou nulo, mm | Feature candidata da previsão meteorológica. |
| `meteo_is_day` | Inteiro ou nulo, 0/1 | Indicador meteorológico de dia/noite. |
| `meteo_diffuse_radiation`, `meteo_shortwave_radiation` | Número ou nulo, W/m² | Features candidatas da previsão meteorológica. |

Os nomes meteorológicos derivam de `UNIDADES` em `preparar_meteorologia.py`. Para intervalos `[T, T+1h)`, variáveis instantâneas usam o timestamp `T`; precipitação e radiação, que descrevem a hora anterior no formato recebido, usam o timestamp `T+1h`.

Estas colunas existem no dataset, mas ainda não são um conjunto de preditores aprovado. Os estados, cortes, contagens de cobertura e referências energéticas são metadados de qualidade e rastreabilidade; não passam automaticamente a preditores.

### Target energético

O target interno proposto para o treino é `alvo_energia_mWh`, em mWh, associado depois da hora futura. O código também exporta `alvo_energia_Wh`.

Só utilizar targets cujo `alvo_estado` seja `disponivel`, com energia válida e cobertura energética completa. Energia zero com cobertura completa é válida. Energia ausente não equivale a zero.

A origem do target é identificada por:

- `corrente_medida_tensao_assumida`;
- `estimativa_pwm_potencia_assumida`.

A referência aplicável é preservada em `alvo_tensao_assumida_v` ou `alvo_potencia_referencia_mW`. Campos `alvo_*` e `qa_*` são labels ou metadados de rastreabilidade, nunca preditores.

Não utilizar como entrada presença, PWM ou luminosidade observados durante a hora futura.

## 4. Preparação e pré-processamento

A Fase 1 implementa módulos reutilizáveis para:

1. Validar históricos, timestamps, duplicados, valores e informação de receção.
2. Selecionar leituras com `ts <= recebido_ts <= corte`. Sem `recebido_ts` conhecido, a disponibilidade na emissão não fica comprovada.
3. Recalcular energia só sobre segmentos elegíveis, preservando lacunas. A integração usa trapézios e intervalos reais; uma hora completa exige 3 600 segundos integrados.
4. Selecionar previsões meteorológicas do mesmo nó e dia-alvo, adquiridas até ao corte e dentro da idade máxima configurada. Não substituir previsões por meteorologia histórica.
5. Verificar a configuração histórica explicitamente fornecida. A confirmação retrospetiva é rastreabilidade, não uma feature conhecida na emissão nem prova de calibração.
6. Preparar entradas e associar alvos posteriormente, sem aplicar aos alvos futuros o corte da emissão.

Os parâmetros iniciais são configuráveis e provisórios:
margem de cinco minutos para os sensores, margem independente
de cinco minutos para a meteorologia, idade máxima da aquisição
meteorológica de 12 horas relativamente à emissão e limite
de 30 segundos entre leituras para a integração energética.

A janela inicial é configurável e está definida como sete dias decorridos: 168 horas em UTC. Termina na fronteira horária anterior ou coincidente com o corte dos sensores. Não é uma janela de sete dias civis locais.

Valores ausentes são preservados. Se forem introduzidas imputação, normalização, codificação ou outras transformações aprendidas a partir dos dados, estas devem ser ajustadas apenas no treino e reutilizadas sem reajuste na validação, teste e previsão.

## 5. Métodos e regra do baseline

A regra documentada do baseline é: para cada hora futura, utilizar a ocorrência histórica válida mais recente da mesma hora local, dentro da janela aprovada e disponível até ao corte dos sensores, exigindo cobertura energética completa. Se não existir ocorrência elegível, a previsão fica indisponível; não se substitui por zero.

Na mudança de hora de outono, cada intervalo alvo repetido é avaliado separadamente em UTC. A mesma ocorrência histórica local pode ser reutilizada para os dois intervalos repetidos. Na mudança de primavera, não se cria o intervalo local inexistente.

### Interface disponível e lacuna

`preparar_dataset_entradas.py` reutiliza os resumos energéticos e devolve `resumos_historicos_janela`. Os resumos completos incluem `hora_utc`, `hora_completa` e `energia_horaria_disponivel_mWh`. Estes dados permitem selecionar a ocorrência histórica mais recente convertendo os timestamps UTC para o fuso do nó.

Ainda não existe uma função própria de baseline que execute essa seleção por hora-alvo. O módulo também produz:

- `energia_ultima_hora_mWh`: última hora completa cronologicamente;
- `energia_media_mesma_hora_mWh`: média das horas completas com a mesma hora local.

Nenhum destes campos implementa, por si só, a regra aprovada. Em particular, não substituir o baseline pela média histórica. A menor implementação necessária deverá reutilizar os resumos existentes e selecionar a ocorrência mais recente por hora local, sem recalcular a energia nem repetir aquisições.

Depois do baseline, estão planeadas Regressão Linear e Random Forest Regressor. Não estão aprovados classificação, `prob_acesa`, Ridge, previsão de controlo direto dos LEDs ou outros algoritmos nesta etapa.

## 6. Avaliação e limitações

A avaliação deverá separar treino, validação e teste por ordem temporal. As datas concretas dependem do inventário das emissões e dos alvos elegíveis; não se fixa uma percentagem nem “a última semana” sem verificar a sua adequação.

As várias emissões que se refiram à mesma hora-alvo não devem
distribuir esse mesmo alvo entre treino, validação e teste.
As decisões de pré-processamento e seleção do modelo não
utilizarão os resultados do conjunto de teste final.

Os métodos devem ser comparados nos mesmos intervalos avaliáveis sempre que possível. Reportar quantidade de intervalos esperados, previstos, indisponíveis e avaliados, bem como a cobertura e os motivos de exclusão. Não substituir previsões ou targets ausentes por zero.

O caso integrado do no3 tem 24 entradas e 24 alvos posteriormente disponíveis para 18/11/2026, mas a janela histórica fornecida tinha cobertura reduzida. Demonstra o fluxo integrado; não demonstra suficiência estatística nem qualidade preditiva.

## 7. Estado e próximos passos

A Fase 1 foi encerrada em 02/12/2026 no âmbito implementado e validado, conforme o relatório de encerramento. O último resultado comunicado pelo Diego foi de 573 testes aprovados em 22 ficheiros. Esse resultado não demonstra precisão preditiva.

A Fase 2 está autorizada. Nesta etapa foi feita a preparação documental do planeamento, contrato e exemplo fictício. O baseline ainda não foi implementado; não foram treinados nem avaliados modelos e não foi iniciada integração com a API.

A data de 18/12/2026 para a Milestone 3 decorre do levantamento da aula. Deve ser confrontada com o enunciado oficial quando estiver disponível.

Próximas etapas:

1. Inventariar emissões, previsões meteorológicas, históricos elegíveis e targets posteriores disponíveis.
2. Implementar e testar apenas o baseline, reutilizando os módulos existentes.
3. Rever a cobertura e a adequação dos dados antes de definir a avaliação temporal.
4. Só depois avançar para Regressão Linear e Random Forest.