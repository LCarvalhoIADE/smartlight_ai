# Servidor e API

API em PHP que recebe as leituras dos nós e as disponibiliza ao dashboard e à IA.

| Ficheiro | Função |
|---|---|
| `public/leituras.php` | `POST`: recebe uma leitura de um nó (cabeçalho `X-Token`, corpo JSON), valida-a e guarda-a. Ignora leituras repetidas. Aceita a corrente do LED (`corrente_ma`) nos nós com INA219. |
| `public/ultimas.php` | `GET`: devolve as últimas leituras. Com a chave de administrador vê todos os nós, com o token de um nó só vê esse nó. Cada leitura inclui o tipo de sensor de luz do nó. Com `por_divisao=1` devolve só a última leitura de cada divisão. |
| `public/historico.php` | `GET`: devolve as leituras de um nó entre duas datas, com a localização, o fuso e o tipo de sensor de luz do nó. Mesmo controlo de acesso do `ultimas.php`. |
| `public/nos.php` | `GET`: devolve a lista dos nós, com a descrição, o fuso, o país e as coordenadas. Só aceita chave, não o token de um nó. |
| `public/previsoes.php` | `POST`: recebe uma emissão de previsões da IA e guarda-a, só com a chave de administrador. `GET`: devolve a emissão mais recente de um nó e divisão. |
| `public/db.php` | Ligação à base de dados, resposta em JSON, leitura da chave e do token dos cabeçalhos, hash do token (SHA-256) e limite de tentativas falhadas. As credenciais vêm de variáveis de ambiente. |
| `Dockerfile` | Imagem `php:8.3-apache` com a extensão `pdo_mysql`. |

## Respostas do envio de leituras

| Código | Significado |
|---|---|
| 200 | Leitura aceite (nova ou repetida) |
| 400 | JSON inválido |
| 401 | Token inválido |
| 429 | Demasiadas tentativas falhadas do mesmo IP |
| 405 | Método diferente de `POST` |
| 422 | Campos em falta ou fora dos limites |

## Consulta de leituras

O `ultimas.php` e o `historico.php` aceitam uma chave no cabeçalho `X-Chave`, que pode ser a de administrador ou a de leitura, ou então o token do próprio nó no cabeçalho `X-Token`, com o parâmetro `no_id`. As duas chaves dão acesso a todos os nós e só permitem consultar. O token não vai no URL.

### `ultimas.php`

| Parâmetro | Significado |
|---|---|
| `no_id` | Limita a um nó. Obrigatório com o token de um nó |
| `n` | Número de leituras, 20 por omissão e 200 no máximo |
| `por_divisao` | Com o valor `1` devolve uma leitura por nó e divisão, a última guardada, e ignora `n` |

### `historico.php`

| Parâmetro | Significado |
|---|---|
| `no_id` | Nó a consultar. Obrigatório |
| `de`, `ate` | Início e fim do período, em segundos Unix (UTC). Por omissão, as últimas 24 horas |
| `divisao` | Filtra uma divisão |
| `limite` | Número de leituras, 1000 por omissão e 10000 no máximo |
| `desloca` | Leituras a saltar, para pedir as páginas seguintes. O campo `mais` indica se há mais leituras |

As leituras vêm da mais antiga para a mais recente.

A resposta tem os campos `no` (`no_id`, `descricao`, `sensor_luz`, `latitude`, `longitude` e `fuso`), `de`, `ate`, `mais` e `leituras`.

### `nos.php`

Não tem parâmetros além da chave. Devolve a lista dos nós registados, ordenada por `no_id`, no campo `nos`. Cada nó traz `no_id`, `descricao`, `sensor_luz`, `fuso`, `pais`, `latitude` e `longitude`. Só aceita a chave de administrador ou a de leitura, e não aceita o token de um nó.

## Respostas da consulta

| Código | Significado |
|---|---|
| 200 | Pedido aceite |
| 403 | Sem chave de administrador nem token válido do nó |
| 429 | Demasiadas tentativas falhadas do mesmo IP |
| 404 | Nó não encontrado (`historico.php`, com uma chave válida) |
| 422 | Parâmetro em falta ou inválido, por exemplo `de` maior que `ate` |

## Previsões da IA

O `previsoes.php` guarda e devolve as previsões do módulo de IA. O corpo do `POST` é o JSON do contrato de previsões (`ai/docs/contrato_previsoes.md`), com a energia em Wh e de 23 a 25 intervalos horários. O servidor valida os campos, o nó, a unidade e os valores de energia e responde 422 se alguma coisa não cumprir o contrato. Uma emissão com o mesmo `id_emissao` é ignorada, por isso o envio pode ser repetido sem duplicar. A resposta traz `estado`, que é `guardada` ou `repetida`. Cada emissão fica guardada, por isso o histórico não se perde.

O `GET` pede `no_id` e `divisao` e aceita a chave de administrador ou a de leitura. Devolve a emissão com a data-alvo mais recente e, para a mesma data, a emissão mais recente. Sem previsão responde 404 com `{"sem_previsao": true}`.

## Segurança

A tabela `nos` guarda só o SHA-256 do token de cada nó (`token_hash`). A API calcula o hash do token recebido e compara-o com o guardado. Cada pedido recusado fica na tabela `acessos_falhados` e um IP com 10 ou mais falhas nos últimos 10 minutos recebe o erro 429.
