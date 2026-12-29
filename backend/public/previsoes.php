<?php
// POST recebe uma emissão de previsões da IA no formato do contrato e guarda-a. Só aceita a chave de administrador.
// GET devolve a emissão mais recente de um nó e divisão. Aceita a chave de administrador ou a de leitura.
require __DIR__ . '/db.php';
$pdo = ligar();
limitar($pdo);

$admin = false;
$leitura = false;
if (($k = getenv('ADMIN_KEY')) && hash_equals($k, chave_pedido())) $admin = true;
if (($k = getenv('LEITURA_KEY')) && hash_equals($k, chave_pedido())) $leitura = true;
if (!$admin && !$leitura) falha($pdo, 'previsoes', '', 403, 'sem acesso');

function texto($v, int $max): bool {
    return is_string($v) && $v !== '' && strlen($v) <= $max;
}
function instante($v): ?int {
    if (!is_string($v) || !preg_match('/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$/', $v)) return null;
    $t = strtotime($v);
    return $t === false ? null : $t;
}

if ($_SERVER['REQUEST_METHOD'] === 'GET') {
    $no = (string)($_GET['no_id'] ?? '');
    $div = (string)($_GET['divisao'] ?? '');
    if ($no === '' || $div === '') resp(422, ['erro' => 'no_id e divisao em falta']);
    $st = $pdo->prepare('SELECT payload FROM previsoes WHERE no_id = ? AND divisao = ? ORDER BY data_alvo_local DESC, emissao_utc DESC LIMIT 1');
    $st->execute([$no, $div]);
    $linha = $st->fetch();
    if (!$linha) resp(404, ['sem_previsao' => true]);
    resp(200, json_decode($linha['payload'], true));
}

if ($_SERVER['REQUEST_METHOD'] !== 'POST') resp(405, ['erro' => 'método não permitido']);
if (!$admin) falha($pdo, 'previsoes', '', 403, 'sem acesso');

$corpo = file_get_contents('php://input');
if (strlen($corpo) > 200000) resp(422, ['erro' => 'corpo demasiado grande']);
$p = json_decode($corpo, true);
if (!is_array($p)) resp(400, ['erro' => 'JSON inválido']);

foreach (['versao_contrato' => 32, 'id_emissao' => 190, 'no_id' => 32, 'fuso' => 40] as $campo => $max) {
    if (!texto($p[$campo] ?? null, $max)) resp(422, ['erro' => "campo inválido: $campo"]);
}
if (($p['unidade_energia'] ?? '') !== 'Wh') resp(422, ['erro' => 'unidade_energia tem de ser Wh']);
$emissao = instante($p['emissao_utc'] ?? null);
if ($emissao === null) resp(422, ['erro' => 'emissao_utc inválida']);
$alvo = $p['data_alvo_local'] ?? '';
if (!is_string($alvo) || !preg_match('/^\d{4}-\d{2}-\d{2}$/', $alvo) || !checkdate((int)substr($alvo, 5, 2), (int)substr($alvo, 8, 2), (int)substr($alvo, 0, 4))) {
    resp(422, ['erro' => 'data_alvo_local inválida']);
}

$ambito = $p['ambito_eletrico'] ?? null;
if (!is_array($ambito)) resp(422, ['erro' => 'ambito_eletrico em falta']);
if (($ambito['tipo'] ?? '') === 'divisao') $div = $ambito['divisao'] ?? null;
elseif (($ambito['tipo'] ?? '') === 'total_circuitos') $div = $ambito['ambito_energia'] ?? null;
else resp(422, ['erro' => 'ambito_eletrico.tipo inválido']);
if (!texto($div, 32)) resp(422, ['erro' => 'divisão ou âmbito inválido']);

$st = $pdo->prepare('SELECT 1 FROM nos WHERE no_id = ?');
$st->execute([$p['no_id']]);
if (!$st->fetch()) resp(422, ['erro' => 'nó desconhecido']);

$iv = $p['intervalos'] ?? null;
if (!is_array($iv) || !array_is_list($iv) || count($iv) < 23 || count($iv) > 25) resp(422, ['erro' => 'intervalos: esperadas 23 a 25 horas']);
$anterior = null;
foreach ($iv as $i) {
    if (!is_array($i)) resp(422, ['erro' => 'intervalo inválido']);
    $a = instante($i['inicio_hora_alvo_utc'] ?? null);
    $b = instante($i['fim_hora_alvo_utc'] ?? null);
    if ($a === null || $b === null || $b - $a !== 3600) resp(422, ['erro' => 'limites do intervalo inválidos']);
    if ($anterior !== null && $a !== $anterior) resp(422, ['erro' => 'intervalos não consecutivos']);
    $anterior = $b;
    $e = $i['energia_prevista'] ?? null;
    $estado = $i['estado_previsao'] ?? '';
    if ($estado === 'disponivel') {
        if ((!is_int($e) && !is_float($e)) || !is_finite($e) || $e < 0) resp(422, ['erro' => 'energia_prevista inválida']);
    } elseif ($estado === 'indisponivel') {
        if ($e !== null || !texto($i['motivo_indisponibilidade'] ?? null, 100)) resp(422, ['erro' => 'intervalo indisponível mal formado']);
    } else {
        resp(422, ['erro' => 'estado_previsao inválido']);
    }
}

$st = $pdo->prepare('INSERT IGNORE INTO previsoes (id_emissao, no_id, divisao, data_alvo_local, emissao_utc, payload) VALUES (?, ?, ?, ?, ?, ?)');
$st->execute([$p['id_emissao'], $p['no_id'], $div, $alvo, $p['emissao_utc'], json_encode($p, JSON_UNESCAPED_UNICODE)]);
resp(200, ['estado' => $st->rowCount() === 1 ? 'guardada' : 'repetida', 'id_emissao' => $p['id_emissao']]);
