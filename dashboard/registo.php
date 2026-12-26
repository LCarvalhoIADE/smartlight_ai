<?php
// Registo de um cliente novo (RF01).
// O cliente indica o email, a palavra-passe e o código da casa que recebeu do instalador.
// A conta fica ligada só a essa casa: depois de entrar, o cliente vê apenas a sua casa.
require __DIR__ . '/inc/auth.php';

if (sessao_ativa()) {
    header('Location: index.php');
    exit;
}

$codigos = $CFG['codigos_casas'] ?? [];
$erro = '';
$email = '';

if ($_SERVER['REQUEST_METHOD'] === 'POST') {
    $email  = minusculas(trim($_POST['email'] ?? ''));
    $pass   = $_POST['palavra_passe'] ?? '';
    $pass2  = $_POST['confirmar'] ?? '';
    $codigo = strtoupper(trim($_POST['codigo'] ?? ''));

    // Procura a casa a que pertence o código (comparação em tempo constante)
    $casa = null;
    foreach ($codigos as $no => $c) {
        if ($codigo !== '' && hash_equals(strtoupper($c), $codigo)) $casa = $no;
    }
    $contas = contas_carregar();

    if (!hash_equals(token_csrf(), $_POST['csrf'] ?? '')) {
        $erro = 'A página expirou. Tenta de novo.';
    } elseif (!filter_var($email, FILTER_VALIDATE_EMAIL)) {
        $erro = 'Indique um email válido.';
    } elseif (n_caracteres($pass) < 8) {
        $erro = 'A palavra-passe tem de ter pelo menos 8 caracteres.';
    } elseif ($pass !== $pass2) {
        $erro = 'As duas palavras-passe não são iguais.';
    } elseif ($casa === null) {
        sleep(1); // atrasa tentativas de adivinhar códigos
        $erro = 'O código da casa não é válido. Confirme o código que recebeu do instalador.';
    } elseif (isset($contas[$email]) || isset($CFG['utilizadores'][$email])) {
        $erro = 'Já existe uma conta com este email. Inicie sessão.';
    } else {
        $contas[$email] = [
            'hash'   => password_hash($pass, PASSWORD_DEFAULT),
            'casa'   => $casa,
            'criada' => date('c'),
        ];
        if (contas_gravar($contas)) {
            entrar($email, [$casa]);   // RF01: depois de criar a conta, o cliente passa a ter acesso
            header('Location: index.php');
            exit;
        }
        $erro = 'Não foi possível guardar a conta. Tente mais tarde.';
    }
}
?>
<!doctype html>
<html lang="pt-PT">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>SmartLight · Criar conta</title>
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
    <p class="eyebrow">A sua casa, à distância</p>
    <h2>Crie a sua conta<br>em um minuto.</h2>
    <p>Precisa do código da casa que o instalador lhe entregou no fim da instalação.</p>
  </section>

  <form class="login" method="post" autocomplete="on">
    <p class="eyebrow">SmartLight</p>
    <h1>Criar conta</h1>
    <?php if (!$codigos): ?>
      <p class="erro" role="alert">O registo ainda não está disponível. Fale com o administrador.</p>
    <?php else: ?>
      <?php if ($erro): ?><p class="erro" role="alert"><?= e($erro) ?></p><?php endif; ?>
      <label>Email
        <input name="email" type="email" required autofocus autocomplete="email" value="<?= e($email) ?>">
      </label>
      <label>Palavra-passe <span class="dica">(pelo menos 8 caracteres)</span>
        <input name="palavra_passe" type="password" required minlength="8" autocomplete="new-password">
      </label>
      <label>Confirmar palavra-passe
        <input name="confirmar" type="password" required minlength="8" autocomplete="new-password">
      </label>
      <label>Código da casa
        <input name="codigo" required autocomplete="off" spellcheck="false" placeholder="Ex.: ABCD-1234">
      </label>
      <input type="hidden" name="csrf" value="<?= e(token_csrf()) ?>">
      <button type="submit">Criar conta</button>
    <?php endif; ?>
    <p class="troca">Já tem conta? <a href="login.php">Iniciar sessão</a></p>
  </form>
</div>
</body>
</html>
