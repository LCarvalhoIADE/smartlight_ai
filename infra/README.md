# Infraestrutura

Três contentores Docker numa máquina virtual na cloud:

- `db`: MySQL, sem porta publicada, por isso não é acessível a partir da Internet
- `web`: PHP com Apache, que serve a API
- `caddy`: proxy HTTPS, com certificado automático

## Arranque

1. Copiar `.env.example` para `.env` e preencher.
2. `sudo docker compose up -d --build`

## Manutenção

Para atualizar as imagens para as últimas versões de correções:

    sudo docker compose pull
    sudo docker compose build --pull
    sudo docker compose up -d

| Data | Intervenção |
|---|---|
| 25/10/2026 | PHP atualizado de 8.3.35 para 8.3.36, para corrigir a falha PHP2Shell (CVE-2026-109618 e CVE-2026-109619). Sistema Ubuntu atualizado e servidor reiniciado. Pasta pública verificada, sem ficheiros estranhos. |
| 08/11/2026 | Sistema Ubuntu atualizado (Docker, kernel e outros pacotes) e servidor reiniciado. Os três contentores arrancaram sozinhos. |
| 10/11/2026 | Cópia de segurança diária da base de dados criada e restauro testado (T53). |
| 02/12/2026 | Servidor de reserva montado e replicação MySQL ligada (T51, T55 a T60). Passagem para a reserva e regresso ao principal ensaiados com o nó 1 (T57). |
| 29/12/2026 | Principal e reserva verificados. Contentores, backups e replicação a funcionar, com atraso de 0 s. Clone da reserva atualizado para incluir o `previsoes.php`. |
| 29/12/2026 | Aquisição diária da previsão ECMWF das 06:00 UTC em paralelo à aquisição normal, com cron às 17:32 (UTC). Formato dos ficheiros ajustado ao seletor da IA. |

## Cópia de segurança

O `backup_db.sh` guarda um `mysqldump` comprimido da base de dados em `/home/ubuntu/backups`, com 7 dias de histórico. Corre todos os dias às 03:30 (UTC) através do `crontab`

    30 3 * * * /home/ubuntu/backup_db.sh >> /home/ubuntu/backups/backup.log 2>&1

Um computador do grupo traz as cópias para fora do servidor com `scp`.

## Previsões meteorológicas

O servidor principal guarda todos os dias a previsão meteorológica de cada nó, para a IA. Os dois scripts desta pasta são copiados para a pasta pessoal do utilizador `ubuntu` e correm por `crontab`

    30 17 * * * /home/ubuntu/guardar_previsoes.sh >> /home/ubuntu/previsoes.log 2>&1
    32 17 * * * /home/ubuntu/guardar_previsoes_ecmwf.sh >> /home/ubuntu/previsoes_ecmwf.log 2>&1

- `guardar_previsoes.sh` guarda a previsão da API da Open-Meteo, com a seleção padrão do modelo
- `guardar_previsoes_ecmwf.sh` guarda a execução do ECMWF IFS das 06:00 UTC, pela Single Runs API, com `ecmwf06` no nome do ficheiro

Os scripts pedem a lista de nós ao `nos.php` com a chave de leitura, que fica em `~/.previsoes.env` (permissões 600, fora do repositório). Para cada nó repetem o pedido até 5 vezes, com esperas de 20 a 240 segundos, porque a Open-Meteo devolve por vezes erros 502 e 503. Os ficheiros ficam em `ai/data/raw`, que não está no Git, por isso essa pasta deve entrar nas cópias de segurança.

Os ficheiros do ECMWF registam a hora real da consulta, que é também a disponibilidade comprovada da execução. Medida a 29/12/2026, a execução das 06:00 UTC ficou disponível ao fim de 5 h 54 min, entre as 11:54 e as 11:59 UTC.

Para recuperar previsões de dias passados existe `ai/src/recuperar_previsoes_arquivadas.py` com as opções `--de` e `--ate`. Assume um atraso de 8 horas e marca os ficheiros como retrospetivos.

## Servidor de reserva

Há um segundo servidor, noutro fornecedor e noutro país (Contabo, na União Europeia, contra a OVH do principal). Corre a mesma pilha de três contentores, com o mesmo nome de projeto Compose (`vps`) para os scripts serem iguais nos dois. Serve para a API voltar a responder se o principal ou o seu fornecedor falharem.

A reserva tem acesso por SSH só com chave, a `ufw` só abre as portas 22, 80 e 443 e o `.env` tem palavras-passe e chaves próprias. A API serve a pasta `backend/public` do clone do repositório, por isso depois de cada alteração nessa pasta é preciso fazer `git pull` na reserva.

### Replicação

A base de dados da reserva é uma réplica MySQL do principal, por ficheiro e posição do log binário. É passiva e assíncrona e acompanha o principal com poucos segundos de atraso. Todas as tabelas são replicadas, incluindo a `previsoes`.

- O principal tem o log binário em formato `ROW` e a porta 3306 publicada só em `127.0.0.1`
- A reserva liga-se por um túnel SSH, que corre como serviço `systemd` e volta sozinho se cair
- A chave do túnel só permite abrir a ligação à 3306 do principal e mais nada
- A base da reserva está em `read_only` e com `relay_log_recovery` ligado, para uma paragem forçada não repetir leituras

Para ver o estado, na reserva

    docker exec vps-db-1 sh -c 'mysql -uroot -p"$MYSQL_ROOT_PASSWORD" -e "SHOW REPLICA STATUS\G"' 2>/dev/null | grep -E 'Replica_IO_Running|Replica_SQL_Running:|Seconds_Behind|Last_IO_Error:|Last_SQL_Error:'

O normal é `Yes`, `Yes`, atraso 0 e os dois erros vazios.

### Alerta

O `alerta_replicacao.sh` corre na reserva de 5 em 5 minutos. Há problema se o IO ou o SQL não estiverem a `Yes` ou se o atraso passar de 120 segundos. Envia uma mensagem para o Discord quando o estado muda e repete o lembrete de hora a hora enquanto o problema durar.

### Passagem para a reserva

A passagem é manual de propósito, porque uma falha só de rede entre os dois servidores faria os dois aceitarem escritas. Quando o principal está em baixo e não volta em pouco tempo, na reserva

    docker exec vps-db-1 sh -c 'mysql -uroot -p"$MYSQL_ROOT_PASSWORD" -e "STOP REPLICA; SET PERSIST read_only=OFF;"'

Depois testa-se a API da reserva com a chave de leitura e aponta-se para ela quem consome a API. Convém desligar o alerta da replicação no `crontab` enquanto a reserva for o servidor ativo. O nó 1 já tem no firmware os dois endereços e troca sozinho de servidor, os restantes só enviam para o principal e guardam a fila até ele voltar.

### Regresso ao principal

O regresso é automático. O `reconciliar.sh` corre na reserva de 5 em 5 minutos e só age se a reserva estiver promovida e o principal responder em duas verificações seguidas. Nesse caso junta ao principal as leituras que só a reserva recebeu, com `INSERT IGNORE` e através de um utilizador com apenas `SELECT` e `INSERT` na tabela `leituras`. Depois o `recriar_copia.sh` refaz a cópia a partir do principal e retoma a replicação. A chave única `(no_id, boot_id, seq, divisao)` impede leituras duplicadas.

Só a tabela `leituras` é juntada. As previsões da IA são enviadas ao principal e por isso não passam pela reserva.

### Cópia de segurança da reserva

O `backup_db.sh` corre na reserva todos os dias às 03:45 (UTC), com 7 dias de histórico, tal como no principal.

### Limites

- Um `DROP` ou `DELETE` por engano no principal replica-se logo para a reserva, por isso as cópias diárias continuam a ser necessárias
- Se o ficheiro do log binário que a reserva ainda não leu for apagado no principal (retenção de 30 dias), a replicação não retoma e tem de se refazer a cópia inicial
- A extensão de atualização do firmware (`fw.php`) existe só no principal
