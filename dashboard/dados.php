<?php
// Intermediário entre a página e o servidor do grupo.
// A página pede:  dados.php?o=estado   (última leitura de cada divisão)
//                 dados.php?o=nos      (país e fuso de cada casa)
//                 dados.php?o=historico&no_id=no2&divisao=quarto   (últimas 24 h)
//                 dados.php?o=previsao&no_id=no2&divisao=quarto    (previsão da IA para amanhã)
// A chave vai no cabeçalho X-Chave e nunca chega ao browser.

require __DIR__ . '/inc/auth.php';
// Só os pedidos feitos com um clique contam como interação (RF05)
exigir_sessao_api(in_array($_GET['o'] ?? '', ['historico', 'previsao'], true));
$cfg = $CFG;
header('Content-Type: application/json; charset=utf-8');
header('Cache-Control: no-store');

$o = $_GET['o'] ?? 'estado';

// Clientes só veem a sua casa; administradores (casas = null) veem todas
$permitidas = casas_permitidas();
function filtrar(array $resposta, ?array $permitidas): array
{
    if ($permitidas === null) return $resposta;
    foreach (['leituras', 'nos'] as $k) {
        if (isset($resposta[$k]) && is_array($resposta[$k])) {
            $resposta[$k] = array_values(array_filter($resposta[$k], fn($x) => in_array($x['no_id'] ?? '', $permitidas, true)));
        }
    }
    return $resposta;
}
if (in_array($o, ['historico', 'previsao'], true) && $permitidas !== null && !in_array($_GET['no_id'] ?? '', $permitidas, true)) {
    http_response_code(403);
    echo json_encode(['erro' => 'sem acesso a esta casa']);
    exit;
}

// Dados de exemplo: ligados no config.php ou pelo botão «Modo demonstração» (modo.php)
if (!empty($cfg['exemplo']) || !empty($_SESSION['demo'])) {
    require __DIR__ . '/exemplo.php';
    echo json_encode(filtrar(exemplo($o, $cfg), $permitidas));
    exit;
}

// Aceita o config.php antigo, que só tinha url_ultimas
$base = $cfg['url_base'] ?? dirname($cfg['url_ultimas']);

// Faz um pedido ao servidor com a chave no cabeçalho e devolve o JSON já convertido
function pedir(string $url, string $chave): array
{
    $ch = curl_init($url);
    curl_setopt_array($ch, [
        CURLOPT_RETURNTRANSFER => true,
        CURLOPT_TIMEOUT        => 8,
        CURLOPT_HTTPHEADER     => ['X-Chave: ' . $chave],
    ]);
    $corpo  = curl_exec($ch);
    $codigo = curl_getinfo($ch, CURLINFO_HTTP_CODE);
    curl_close($ch);

    $dados = ($corpo !== false && $codigo === 200) ? json_decode($corpo, true) : null;
    if (!is_array($dados)) {
        http_response_code(502);
        echo json_encode(['erro' => 'O servidor de leituras não respondeu.']);
        exit;
    }
    return $dados;
}

if ($o === 'nos') {
    echo json_encode(filtrar(pedir("$base/nos.php", $cfg['chave']), $permitidas));
    exit;
}

if ($o === 'previsao') {
    // Previsão da IA para o dia seguinte, no formato do contrato de previsões (ai/docs/contrato_previsoes.md).
    // O endpoint previsoes.php do servidor ainda está por fazer: enquanto não existir, a página mostra
    // «ainda não há previsão» em vez de um erro.
    $no  = preg_replace('/[^A-Za-z0-9_-]/', '', $_GET['no_id'] ?? '');
    $div = substr($_GET['divisao'] ?? '', 0, 32);
    $ch = curl_init("$base/previsoes.php?" . http_build_query(['no_id' => $no, 'divisao' => $div]));
    curl_setopt_array($ch, [CURLOPT_RETURNTRANSFER => true, CURLOPT_TIMEOUT => 8, CURLOPT_HTTPHEADER => ['X-Chave: ' . $cfg['chave']]]);
    $corpo = curl_exec($ch);
    $codigo = curl_getinfo($ch, CURLINFO_HTTP_CODE);
    curl_close($ch);
    $dados = ($corpo !== false && $codigo === 200) ? json_decode($corpo, true) : null;
    echo json_encode(is_array($dados) ? $dados : ['sem_previsao' => true]);
    exit;
}

if ($o === 'historico') {
    // Só se aceitam letras, números, - e _ no nó; a divisão é limitada a 32 caracteres
    $no  = preg_replace('/[^A-Za-z0-9_-]/', '', $_GET['no_id'] ?? '');
    $div = substr($_GET['divisao'] ?? '', 0, 32);
    $q = http_build_query([
        'no_id' => $no, 'divisao' => $div,
        'de' => time() - 86400, 'ate' => time(), 'limite' => 10000,
    ]);
    echo json_encode(pedir("$base/historico.php?$q", $cfg['chave']));
    exit;
}

// Por omissão: estado atual
$leituras = pedir("$base/ultimas.php?por_divisao=1", $cfg['chave']);
echo json_encode(filtrar(['agora' => time(), 'offline_s' => $cfg['offline_s'], 'leituras' => $leituras], $permitidas));
