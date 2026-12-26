<?php
require __DIR__ . '/inc/auth.php';
exigir_sessao();
$demo_config = !empty($CFG['exemplo']);
$demo = $demo_config || !empty($_SESSION['demo']);
$admin = casas_permitidas() === null;
?>
<!doctype html>
<html lang="pt-PT">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>SmartLight · Visão geral</title>
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Manrope:wght@600;700;800&family=Atkinson+Hyperlegible:wght@400;700&display=swap" rel="stylesheet">
<link rel="stylesheet" href="assets/style.css">
</head>
<body class="app">

<!-- Barra lateral: marca, navegação, modo demonstração e saída -->
<aside class="lateral">
  <a class="marca" href="index.php">
    <!-- Logótipo: lâmpada com sinal de rede -->
    <svg class="logo" viewBox="0 0 64 64" aria-hidden="true">
      <path d="M32 6c-11 0-19 8-19 18 0 7 4 11 7 15 2 3 3 5 3 8h18c0-3 1-5 3-8 3-4 7-8 7-15 0-10-8-18-19-18z"
            fill="#F2A33A" stroke="#1E2A3A" stroke-width="3.5" stroke-linejoin="round"/>
      <path d="M24 21a12 12 0 0 1 16 0M27 25a7 7 0 0 1 10 0" fill="none" stroke="#FFFDF8" stroke-width="3" stroke-linecap="round"/>
      <circle cx="32" cy="29" r="2.2" fill="#FFFDF8"/>
      <rect x="23" y="49" width="18" height="5" rx="2.5" fill="#1F8A84" stroke="#1E2A3A" stroke-width="2.5"/>
      <rect x="25" y="55" width="14" height="4" rx="2" fill="#1F8A84" stroke="#1E2A3A" stroke-width="2.5"/>
      <path d="M53 14a14 14 0 0 1 0 18M57 9a20 20 0 0 1 0 28" fill="none" stroke="#1F8A84" stroke-width="3" stroke-linecap="round"/>
    </svg>
    <span>SmartLight</span>
  </a>

  <nav class="menu" aria-label="Menu">
    <p class="menu-titulo">Monitorização</p>
    <a class="ativo" href="index.php" aria-current="page">Visão geral</a>
  </nav>

  <div class="lateral-fundo">
    <p class="quem">
      <span><?= $admin ? 'Administrador' : 'Cliente' ?></span>
      <?= e($_SESSION['utilizador']) ?>
    </p>
    <?php if ($admin): ?>
    <form class="demo<?= $demo ? ' ligado' : '' ?>" method="post" action="modo.php">
      <input type="hidden" name="csrf" value="<?= e(token_csrf()) ?>">
      <button type="submit" <?= $demo_config ? 'disabled' : '' ?> aria-pressed="<?= $demo ? 'true' : 'false' ?>">
        <strong>Modo demonstração</strong>
        <span><?= $demo_config ? 'Ligado no config.php' : ($demo ? 'Ligado: dados de exemplo' : 'Desligado: dados reais') ?></span>
      </button>
    </form>
    <?php endif; ?>
    <a class="sair" href="logout.php">Sair</a>
  </div>
</aside>

<div class="principal">
  <header class="cab">
    <div>
      <p id="data-hoje" class="data-hoje"></p>
      <h1>Visão geral</h1>
      <p class="cab-sub">Iluminação, presença e consumo das casas</p>
    </div>
    <p id="estado-pagina" class="estado-pagina">A carregar…</p>
  </header>

  <!-- Resumo em três cartões, preenchido pelo painel.js -->
  <section class="cartoes" aria-label="Resumo">
    <div class="cartao-resumo">
      <p class="cr-titulo"><span class="cr-icone ic-casas" aria-hidden="true"></span>Casas a comunicar</p>
      <p class="cr-valor" id="kpi-casas">–</p>
      <p class="cr-sub" id="kpi-casas-sub"></p>
    </div>
    <div class="cartao-resumo">
      <p class="cr-titulo"><span class="cr-icone ic-luz" aria-hidden="true"></span>Divisões com luz acesa</p>
      <p class="cr-valor" id="kpi-luz">–</p>
      <p class="cr-sub" id="kpi-luz-sub"></p>
    </div>
    <div class="cartao-resumo">
      <p class="cr-titulo"><span class="cr-icone ic-locais" aria-hidden="true"></span>Países monitorizados</p>
      <p class="cr-valor" id="kpi-locais">–</p>
      <p class="cr-sub" id="kpi-locais-sub"></p>
    </div>
  </section>

  <!-- RF40: aviso das casas sem comunicação, sempre no topo -->
  <div id="aviso-sem" aria-live="polite"></div>

  <main class="layout">
    <section class="bloco-casas" aria-labelledby="titulo-casas">
      <div class="bloco-cab">
        <div>
          <h2 id="titulo-casas">As minhas casas</h2>
          <p class="bloco-sub">Escolha uma divisão no desenho para ver o detalhe.</p>
        </div>
        <div id="filtro" class="filtro" role="group" aria-label="Filtrar por país"></div>
      </div>
      <div id="casas" class="casas"></div>
    </section>

    <!-- Detalhe da divisão escolhida -->
    <aside id="detalhe" class="detalhe" aria-live="polite">
      <p class="det-etiqueta">Detalhe da divisão</p>
      <p id="det-vazio" class="det-vazio">Escolha uma divisão no desenho para ver o detalhe.</p>
      <div id="det-conteudo" hidden>
        <p id="det-casa" class="det-casa"></p>
        <h2 id="det-titulo"></h2>
        <dl id="det-valores" class="valores"></dl>

        <h3>Últimas 24 horas</h3>
        <div class="caixa-grafico"><canvas id="grafico"></canvas></div>

        <div class="caixa-consumo">
          <h3>Consumo de hoje</h3>
          <p id="det-consumo" class="consumo">A calcular…</p>
        </div>

        <!-- Previsão da IA para o dia seguinte (contrato de previsões, energia em Wh) -->
        <div class="caixa-previsao">
          <h3>Previsão para amanhã</h3>
          <p id="prev-resumo" class="consumo">A carregar…</p>
          <div id="prev-caixa-grafico" class="caixa-grafico pequena" hidden><canvas id="grafico-prev"></canvas></div>
          <p id="prev-origem" class="prev-origem"></p>
        </div>
      </div>
    </aside>
  </main>
</div>

<script src="https://cdn.jsdelivr.net/npm/chart.js@4.4.1/dist/chart.umd.min.js"></script>
<script src="assets/painel.js"></script>
</body>
</html>
