<?php
function ligar(): PDO {
    $dsn = getenv('DB_DSN') ?: 'mysql:host=db;dbname=smartlight;charset=utf8mb4';
    $pdo = new PDO($dsn, getenv('DB_USER') ?: null, getenv('DB_PASS') ?: null, [
        PDO::ATTR_ERRMODE => PDO::ERRMODE_EXCEPTION,
        PDO::ATTR_DEFAULT_FETCH_MODE => PDO::FETCH_ASSOC,
    ]);
    return $pdo;
}
function resp(int $code, array $body): never {
    http_response_code($code);
    header('Content-Type: application/json; charset=utf-8');
    echo json_encode($body, JSON_UNESCAPED_UNICODE);
    exit;
}
function chave_pedido(): string {
    return (string)($_SERVER['HTTP_X_CHAVE'] ?? '');
}
function token_pedido(): string {
    return (string)($_SERVER['HTTP_X_TOKEN'] ?? '');
}
function hash_token(string $t): string {
    return hash('sha256', $t);
}
function ip_cliente(): string {
    $f = $_SERVER['HTTP_X_FORWARDED_FOR'] ?? '';
    $ip = trim(explode(',', $f)[0]);
    return filter_var($ip, FILTER_VALIDATE_IP) ? $ip : (string)($_SERVER['REMOTE_ADDR'] ?? '');
}
function limitar(PDO $pdo): void {
    $st = $pdo->prepare('SELECT COUNT(*) FROM acessos_falhados WHERE ip = ? AND quando > NOW() - INTERVAL 10 MINUTE');
    $st->execute([ip_cliente()]);
    if ((int)$st->fetchColumn() >= 10) resp(429, ['erro' => 'demasiadas tentativas']);
}
function falha(PDO $pdo, string $rota, string $no, int $codigo, string $erro): never {
    $pdo->prepare('INSERT INTO acessos_falhados (ip, rota, no_id) VALUES (?, ?, ?)')->execute([ip_cliente(), $rota, substr($no, 0, 32)]);
    resp($codigo, ['erro' => $erro]);
}

if (chave_pedido() !== '') {
    $tipo = 'invalida';
    foreach (['admin' => 'ADMIN_KEY', 'leitura' => 'LEITURA_KEY'] as $nome => $v) {
        $k = getenv($v);
        if ($k && hash_equals($k, chave_pedido())) $tipo = $nome;
    }
    error_log("uso_chave=$tipo ip=" . ip_cliente() . " rota=" . basename($_SERVER['SCRIPT_NAME']));
}
