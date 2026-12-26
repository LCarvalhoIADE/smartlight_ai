<?php
require __DIR__ . '/inc/auth.php';

$erro = '';
$aviso = '';
if (!empty($_SESSION['expirou'])) {
    $min = max(1, intdiv(inatividade_max_s(), 60));
    $aviso = "A sessão terminou ao fim de $min " . ($min === 1 ? 'minuto' : 'minutos') . ' sem atividade. Entre de novo.';
    unset($_SESSION['expirou']);
}
if ($_SERVER['REQUEST_METHOD'] === 'POST') {
    $user = trim($_POST['utilizador'] ?? '');
    $pass = $_POST['palavra_passe'] ?? '';

    // 1) administradores do config.php (veem todas as casas)
    $hash  = $CFG['utilizadores'][$user] ?? null;
    $casas = null;
    // 2) clientes registados com email (veem só a sua casa)
    if (!$hash) {
        $conta = contas_carregar()[minusculas($user)] ?? null;
        if ($conta) {
            $hash  = $conta['hash'];
            $casas = [$conta['casa']];
        }
    }

    if (!hash_equals(token_csrf(), $_POST['csrf'] ?? '')) {
        $erro = 'A página expirou. Tenta de novo.';
    } elseif ($hash && password_verify($pass, $hash)) {
        entrar($user, $casas);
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
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Manrope:wght@600;700;800&family=Atkinson+Hyperlegible:wght@400;700&display=swap" rel="stylesheet">
<link rel="stylesheet" href="assets/style.css">
</head>
<body class="pagina-login">
<div class="login-caixa">
  <section class="login-capa" aria-hidden="true">
    <svg class="logo" viewBox="0 0 64 64" aria-hidden="true">
      <path d="M32 6c-11 0-19 8-19 18 0 7 4 11 7 15 2 3 3 5 3 8h18c0-3 1-5 3-8 3-4 7-8 7-15 0-10-8-18-19-18z"
            fill="#F2A33A" stroke="#1E2A3A" stroke-width="3.5" stroke-linejoin="round"/>
      <path d="M24 21a12 12 0 0 1 16 0M27 25a7 7 0 0 1 10 0" fill="none" stroke="#FFFDF8" stroke-width="3" stroke-linecap="round"/>
      <circle cx="32" cy="29" r="2.2" fill="#FFFDF8"/>
      <rect x="23" y="49" width="18" height="5" rx="2.5" fill="#1F8A84" stroke="#1E2A3A" stroke-width="2.5"/>
      <rect x="25" y="55" width="14" height="4" rx="2" fill="#1F8A84" stroke="#1E2A3A" stroke-width="2.5"/>
      <path d="M53 14a14 14 0 0 1 0 18M57 9a20 20 0 0 1 0 28" fill="none" stroke="#1F8A84" stroke-width="3" stroke-linecap="round"/>
    </svg>
    <p class="eyebrow">Monitorização da iluminação</p>
    <h2>Todas as casas.<br>Um só painel.</h2>
    <p>Luz, presença e consumo de cada divisão, em Portugal e na Suíça.</p>
  </section>

  <form class="login" method="post" autocomplete="on">
    <p class="eyebrow">SmartLight</p>
    <h1>Iniciar sessão</h1>
    <p class="sub">Entra para ver o estado da iluminação.</p>
    <?php if ($aviso): ?><p class="aviso" role="status"><?= e($aviso) ?></p><?php endif; ?>
    <?php if ($erro): ?><p class="erro" role="alert"><?= e($erro) ?></p><?php endif; ?>
    <label>Email ou utilizador
      <input name="utilizador" required autofocus autocomplete="username">
    </label>
    <label>Palavra-passe
      <input name="palavra_passe" type="password" required autocomplete="current-password">
    </label>
    <input type="hidden" name="csrf" value="<?= e(token_csrf()) ?>">
    <button type="submit">Entrar</button>
    <p class="troca">Ainda não tem conta? <a href="registo.php">Criar conta</a></p>
  </form>
</div>
</body>
</html>
