# Base de dados

Esquema MySQL (`schema.sql`), carregado automaticamente na primeira vez que o contentor da base de dados arranca.

- `nos`: um registo por nó, com o hash SHA-256 do seu token (`token_hash`, o token em claro não fica guardado), uma descrição, o tipo de sensor de luz (`sensor_luz`, que pode ser `lux`, `analogico` ou `digital`), o país (`pais`, código de duas letras) e a localização ao nível da cidade (`latitude`, `longitude` e `fuso`), que vai servir para cruzar as leituras com a meteorologia.
- `leituras`: uma linha por divisão e por leitura. A chave única `(no_id, boot_id, seq, divisao)` impede leituras repetidas. As datas (`ts`) são em UTC, em segundos desde 1970 (formato Unix). A coluna `corrente_ma` guarda a corrente média do LED em mA, medida pelo INA219 e fica vazia nos nós sem esse sensor.
- `acessos_falhados`: um registo por pedido recusado, com o IP, a rota e o nó. A API usa-a para responder com o erro 429 a um IP com 10 ou mais falhas nos últimos 10 minutos.

Para criar um nó, calcula-se o hash do token e insere-se na tabela `nos`. Por exemplo, `echo -n "TOKEN" | sha256sum` dá o valor para `token_hash`.
