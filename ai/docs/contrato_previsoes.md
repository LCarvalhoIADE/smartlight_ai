# Contrato de previsões — SmartLight AI

**Proposta de contrato de dados — sujeita a acordo entre os responsáveis.**

Data: 12/12/2026  
Versão de proposta: 0.1  
Âmbito: formato de intercâmbio independente de endpoint, autenticação ou armazenamento.

## 1. Princípios

- Uma emissão identifica o nó, o fuso, o instante de emissão e a data civil local prevista.
- Cada previsão representa um intervalo horário `[início, fim)`. O instante final não pertence ao intervalo; assim, intervalos consecutivos não se sobrepõem.
- Todos os limites dos intervalos são timestamps UTC ISO 8601 com `Z`.
- A data-alvo é local. O dia pode conter 23, 24 ou 25 intervalos horários.
- A proposta usa `Wh` para valores de intercâmbio. O código interno conserva energia em `mWh`; converter por `Wh = mWh / 1000`.
- A representação de um âmbito agregado é permitida pelo formato, mas não aprova a integração do no5 no dataset ou a sua inclusão no treino.
- Esta proposta não define agendamento, atualizações recorrentes nem operação automática.

## 2. Campos propostos

| Campo | Tipo | Obrigatório/condicional | Significado | Regra de validação |
|---|---|---|---|---|
| `versao_contrato` | string | Obrigatório | Versão deste formato de payload. | Valor não vazio; versão acordada entre responsáveis. |
| `id_emissao` | string | Obrigatório | Identificador da emissão energética. | Não vazio. Regra de unicidade e idempotência ainda por acordar. |
| `no_id` | string | Obrigatório | Identificador SmartLight do nó. | Deve corresponder ao histórico e à configuração usados. |
| `fuso` | string | Obrigatório | Fuso IANA da instalação. | Deve ser reconhecido e corresponder ao nó. |
| `emissao_utc` | string | Obrigatório | Instante da emissão, em UTC. | ISO 8601 com `Z`; distinto da data e das horas previstas. |
| `data_alvo_local` | string | Obrigatório | Data civil local prevista. | Formato `AAAA-MM-DD`; deve ser o dia local seguinte ao da emissão, segundo o calendário do nó. |
| `unidade_energia` | string | Obrigatório | Unidade dos valores energéticos do payload. | Nesta proposta, valor fixo `Wh`. |
| `ambito_eletrico.tipo` | string | Obrigatório | Tipo de consumo previsto. | `divisao` ou `total_circuitos`. |
| `ambito_eletrico.divisao` | string | Condicional | Divisão prevista individualmente. | Obrigatória para `tipo=divisao`; não usar para atribuir um agregado a uma divisão. |
| `ambito_eletrico.ambito_energia` | string | Condicional | Nome de um âmbito elétrico agregado. | Para o total da maquete, pode usar `total_iluminacao`; não representa uma divisão individual. |
| `ambito_eletrico.circuitos_ids` | array de strings | Condicional | Circuitos abrangidos por um total agregado. | Obrigatório para `tipo=total_circuitos`; não vazio e sem duplicados. |
| `ambito_eletrico.divisoes_abrangidas` | array de strings | Condicional | Divisões abrangidas pelo agregado, quando conhecidas. | Não atribuir o valor total a cada divisão. |
| `modelo.id` | string | Obrigatório | Identificador do modelo ou método que gerou a previsão. | Não vazio; não implica que o modelo esteja aprovado operacionalmente. |
| `modelo.versao` | string | Obrigatório | Versão do artefacto ou implementação. | Não vazia; formato por acordar. |
| `modelo.metodo` | string | Obrigatório | Método de previsão. | `baseline_historico`, `regressao_linear` ou `random_forest_regressor`, quando implementados e aprovados. |
| `modelo.origem_alvo_energia` | string | Obrigatório | Origem energética dos targets usados pelo modelo. | `corrente_medida_tensao_assumida` ou `estimativa_pwm_potencia_assumida`. |
| `modelo.referencia_energia` | object | Obrigatório, campos condicionais | Referência necessária para interpretar a origem energética. | Para corrente: `tensao_assumida_v`; para PWM: `potencia_referencia_mW`. Identificar sempre como assumida quando não calibrada. |
| `intervalos` | array de objects | Obrigatório | Previsões horárias ordenadas por início UTC. | Deve representar os intervalos esperados do dia, ou estar marcado como excerto em exemplos. |
| `intervalos[].inicio_hora_alvo_utc` | string | Obrigatório por intervalo | Início do intervalo em UTC. | ISO 8601 com `Z`. |
| `intervalos[].fim_hora_alvo_utc` | string | Obrigatório por intervalo | Fim exclusivo do intervalo em UTC. | ISO 8601 com `Z`; posterior ao início; intervalo de uma hora. |
| `intervalos[].estado_previsao` | string | Obrigatório por intervalo | Disponibilidade da previsão energética. | Proposta: `disponivel` ou `indisponivel`. |
| `intervalos[].energia_prevista` | number ou null | Obrigatório por intervalo | Energia prevista na unidade indicada no payload. | Finita e não negativa quando disponível; `null` quando indisponível. Zero é um valor válido. |
| `intervalos[].motivo_indisponibilidade` | string | Condicional | Motivo pelo qual não foi produzida previsão. | Obrigatório quando indisponível; ausente quando disponível. Vocabulário controlado por acordar. |
| `total_diario` | object | Opcional | Total energético do dia. | Só incluir quando o payload cobre o dia completo e todos os intervalos têm previsão válida. |
| `exemplo` | object | Opcional; obrigatório em exemplos | Identifica dados de exemplo e o seu âmbito. | Para exemplos: `ficticio=true`; indicar se é excerto e se os valores foram executados. Não enviar como resultado operacional. |

Os nomes `no_id`, `fuso`, `emissao_utc`, `data_alvo_local`, `inicio_hora_alvo_utc` e `fim_hora_alvo_utc` alinham-se com campos já usados na preparação do dataset. Os restantes nomes do contrato são uma proposta de intercâmbio e não estão implementados como API.

## 3. Âmbito elétrico

### Previsão por divisão

Usar `ambito_eletrico.tipo = "divisao"` e identificar uma única `divisao`.

### Previsão do total de circuitos

Usar `ambito_eletrico.tipo = "total_circuitos"`, identificar `circuitos_ids` e, quando conhecido, `divisoes_abrangidas`. Não incluir uma divisão individual como destino do valor agregado.

No no5, a corrente conjunta pode vir a ser representada como `total_iluminacao`, abrangendo os dois LEDs. Não pode ser apresentada como consumo exclusivo da sala nem duplicada como consumo da sala e do quarto. O formato não confirma a integração do no5 no dataset nem a autorização para o usar no treino.

## 4. Energia, origem e modelo

A unidade de intercâmbio proposta é `Wh`. O código interno e os targets existentes usam `energia_mWh` e `alvo_energia_mWh`, além de disponibilizarem os valores em Wh. A conversão é `1 Wh = 1000 mWh`.

`modelo.origem_alvo_energia` deve preservar a distinção entre:

- `corrente_medida_tensao_assumida`: corrente obtida por sensor e tensão assumida, por exemplo `tensao_assumida_v`.
- `estimativa_pwm_potencia_assumida`: energia estimada por PWM, com `potencia_referencia_mW`.

Uma referência assumida não é uma calibração. O contrato não deve chamar “energia diretamente medida” ao cálculo com corrente medida e tensão assumida.

Os campos de modelo identificam a origem da previsão. Não provam que o método foi executado, validado ou aprovado para produção.

## 5. Estados e valores indisponíveis

Esta proposta define estados de **previsão**. Não altera os estados existentes no fluxo de entradas e targets, como `estado_meteorologia` e `alvo_estado`.

- `disponivel`: `energia_prevista` é um número finito maior ou igual a zero. Zero é válido. `motivo_indisponibilidade` não se aplica.
- `indisponivel`: `energia_prevista` é `null` e `motivo_indisponibilidade` explica a causa.
- Não usar `NaN`, strings vazias ou zero para representar ausência.
- O motivo tem de corresponder ao comportamento do método. Para o baseline, por exemplo, pode indicar ausência de ocorrência histórica elegível. Uma feature meteorológica indisponível não torna automaticamente uma previsão impossível; isso depende das features que o modelo exigir e da política definida para esse modelo.

Se `total_diario` existir, deve incluir `estado = "completo"` e a soma dos intervalos previstos válidos. Se faltar qualquer previsão esperada, omitir o total diário. Não apresentar uma soma parcial como total completo.

## 6. Intervalos e mudanças de hora

Para uma resposta operacional, os intervalos devem cobrir o dia entre as duas meias-noites locais que delimitam `data_alvo_local`, convertidas para UTC. O número esperado é 23, 24 ou 25.

Os intervalos são `[início, fim)`, têm uma hora de duração em UTC, estão ordenados e não se sobrepõem. Cada intervalo local repetido na mudança de hora de outono mantém os seus limites UTC próprios.

Um exemplo parcial deve indicar explicitamente que é um excerto e não deve conter `total_diario`.

## 7. Dados fictícios

Os exemplos deste contrato servem apenas para desenvolver e testar a integração e a apresentação. Não são previsões executadas, resultados de modelos ou valores observados num nó real.

## 8. Decisões de integração pendentes

Os responsáveis ainda devem acordar:

- nomes finais dos campos e unidade de energia;
- endpoint, autenticação e formato de resposta;
- armazenamento e preservação do histórico de emissões;
- responsabilidade pelo envio e pela consulta das previsões;
- regra de idempotência e eventual substituição de uma emissão;
- representação de estados e indisponibilidades no dashboard;
- circuitos e nomes finais para representar âmbitos agregados.

Esta proposta não cria agendamento, atualizações recorrentes, controlo dos LEDs ou um fluxo operacional aprovado.