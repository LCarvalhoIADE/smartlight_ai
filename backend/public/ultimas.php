<?php
// Devolve as últimas leituras. Com a chave (cabeçalho X-Chave) vê todos os nós e com o token de um nó (cabeçalho X-Token) só vê esse nó.
// Com por_divisao=1 devolve só a última leitura de cada divisão.
require __DIR__ . '/db.php';
$n = max(1, min(200, (int)($_GET['n'] ?? 20)));
$pdo = ligar();
limitar($pdo);
$no = $_GET['no_id'] ?? '';
$admin = false;
foreach (['ADMIN_KEY', 'LEITURA_KEY'] as $v) {
    $k = getenv($v);
    if ($k && hash_equals($k, chave_pedido())) $admin = true;
}
if (!$admin) {
    $tok = token_pedido();
    if ($no === '' || $tok === '') falha($pdo, 'ultimas', $no, 403, 'sem acesso');
    $st = $pdo->prepare('SELECT token_hash FROM nos WHERE no_id = ?');
    $st->execute([$no]);
    $r = $st->fetch();
    if (!$r || !hash_equals($r['token_hash'], hash_token($tok))) falha($pdo, 'ultimas', $no, 403, 'sem acesso');
}
if (($_GET['por_divisao'] ?? '') === '1') {
    $filtro = $no !== '' ? 'WHERE no_id = ?' : '';
    $st = $pdo->prepare("SELECT l.no_id, l.divisao, l.ts, l.luz_raw, l.luz_pct, l.presenca, l.led_pct, l.corrente_ma, l.modo, n.sensor_luz FROM leituras l JOIN (SELECT no_id, divisao, MAX(id) AS id FROM leituras $filtro GROUP BY no_id, divisao) u ON u.id = l.id JOIN nos n ON n.no_id = l.no_id ORDER BY l.no_id, l.divisao");
    $st->execute($no !== '' ? [$no] : []);
} elseif ($no !== '') {
    $st = $pdo->prepare("SELECT l.no_id, l.divisao, l.ts, l.luz_raw, l.luz_pct, l.presenca, l.led_pct, l.corrente_ma, l.modo, n.sensor_luz FROM leituras l JOIN nos n ON n.no_id = l.no_id WHERE l.no_id = ? ORDER BY l.id DESC LIMIT $n");
    $st->execute([$no]);
} else {
    $st = $pdo->query("SELECT l.no_id, l.divisao, l.ts, l.luz_raw, l.luz_pct, l.presenca, l.led_pct, l.corrente_ma, l.modo, n.sensor_luz FROM leituras l JOIN nos n ON n.no_id = l.no_id ORDER BY l.id DESC LIMIT $n");
}
$linhas = $st->fetchAll();
$tz = new DateTimeZone('Europe/Lisbon');
foreach ($linhas as &$l) {
    $l['hora'] = (new DateTime('@' . $l['ts']))->setTimezone($tz)->format('Y-m-d H:i:s');
}
unset($l);
resp(200, $linhas);
