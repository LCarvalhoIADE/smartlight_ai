<?php
// Sessão do utilizador do dashboard (RF11).

$CFG = require __DIR__ . '/../config.php';

$https = (!empty($_SERVER['HTTPS']) && $_SERVER['HTTPS'] !== 'off')
      || (($_SERVER['HTTP_X_FORWARDED_PROTO'] ?? '') === 'https');

session_name('smartlight');
session_set_cookie_params([
    'httponly' => true,
    'samesite' => 'Lax',
    'secure'   => $https,
]);
session_start();

function sessao_ativa(): bool
{
    return !empty($_SESSION['utilizador']);
}

// Para páginas: sem sessão, vai para o início de sessão.
function exigir_sessao(): void
{
    if (!sessao_ativa()) {
        header('Location: login.php');
        exit;
    }
}

// Para pedidos do JavaScript: sem sessão, responde 401.
function exigir_sessao_api(): void
{
    if (!sessao_ativa()) {
        http_response_code(401);
        header('Content-Type: application/json; charset=utf-8');
        echo json_encode(['erro' => 'sessão terminada']);
        exit;
    }
}

function token_csrf(): string
{
    if (empty($_SESSION['csrf'])) {
        $_SESSION['csrf'] = bin2hex(random_bytes(16));
    }
    return $_SESSION['csrf'];
}

function e(string $s): string
{
    return htmlspecialchars($s, ENT_QUOTES, 'UTF-8');
}
