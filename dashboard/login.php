<?php
require __DIR__ . '/inc/auth.php';

$erro = '';
if ($_SERVER['REQUEST_METHOD'] === 'POST') {
    $user = trim($_POST['utilizador'] ?? '');
    $pass = $_POST['palavra_passe'] ?? '';
    $hash = $CFG['utilizadores'][$user] ?? null;

    if (!hash_equals(token_csrf(), $_POST['csrf'] ?? '')) {
        $erro = 'A página expirou. Tenta de novo.';
    } elseif ($hash && password_verify($pass, $hash)) {
        session_regenerate_id(true);
        $_SESSION['utilizador'] = $user;
        header('Location: index.php');
        exit;
    } else {
        sleep(1); // atrasa tentativas repetidas
        $erro = 'Utilizador ou palavra-passe errados.';
    }
}
if (sessao_ativa()) {
    header('Location: index.php');
    exit;
}
?>
<!doctype html>
<html lang="pt-PT">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>SmartLight · Entrar</title>
<link rel="stylesheet" href="assets/style.css">
</head>
<body class="pagina-login">
<form class="cartao login" method="post" autocomplete="on">
  <h1><span class="marca">●</span> SmartLight</h1>
  <p class="sub">Inicia sessão para ver o estado da iluminação.</p>
  <?php if ($erro): ?><p class="erro"><?= e($erro) ?></p><?php endif; ?>
  <label>Utilizador
    <input name="utilizador" required autofocus autocomplete="username">
  </label>
  <label>Palavra-passe
    <input name="palavra_passe" type="password" required autocomplete="current-password">
  </label>
  <input type="hidden" name="csrf" value="<?= e(token_csrf()) ?>">
  <button type="submit">Entrar</button>
</form>
</body>
</html>
