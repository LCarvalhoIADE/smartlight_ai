<?php
// Liga e desliga o modo demonstração (dados de exemplo) só para esta sessão.
// Serve para a apresentação: troca entre dados reais e inventados sem mexer no config.php.
require __DIR__ . '/inc/auth.php';
exigir_sessao();

if (casas_permitidas() === null && $_SERVER['REQUEST_METHOD'] === 'POST' && hash_equals(token_csrf(), $_POST['csrf'] ?? '')) {
    $_SESSION['demo'] = empty($_SESSION['demo']);
}
header('Location: index.php');
exit;
