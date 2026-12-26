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

// RF05: a sessão termina ao fim de 30 minutos sem interação do utilizador.
// A atualização automática do painel (de 15 em 15 s) não conta como interação.
// O limite pode ser mudado no config.php com 'inatividade_s' (por exemplo, 60 para mostrar na apresentação).
function inatividade_max_s(): int
{
    return (int)($GLOBALS['CFG']['inatividade_s'] ?? 1800);
}

function sessao_ativa(): bool
{
    if (empty($_SESSION['utilizador'])) return false;
    if (time() - ($_SESSION['ultima_interacao'] ?? time()) > inatividade_max_s()) {
        $_SESSION = [];
        session_regenerate_id(true);
        $_SESSION['expirou'] = true;      // para o login explicar porque é que a sessão terminou
        return false;
    }
    return true;
}

// Regista uma interação do utilizador (abrir a página, escolher uma divisão…)
function interacao(): void
{
    $_SESSION['ultima_interacao'] = time();
}

// Para páginas: sem sessão, vai para o início de sessão.
function exigir_sessao(): void
{
    if (!sessao_ativa()) {
        header('Location: login.php');
        exit;
    }
    interacao();
}

// Para pedidos do JavaScript: sem sessão, responde 401.
// $foi_o_utilizador = true quando o pedido vem de um clique (não da atualização automática).
function exigir_sessao_api(bool $foi_o_utilizador = false): void
{
    if (!sessao_ativa()) {
        http_response_code(401);
        header('Content-Type: application/json; charset=utf-8');
        echo json_encode(['erro' => 'sessão terminada']);
        exit;
    }
    if ($foi_o_utilizador) interacao();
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

// Funções de texto que funcionam mesmo sem a extensão mbstring do PHP
function minusculas(string $s): string
{
    return function_exists('mb_strtolower') ? mb_strtolower($s, 'UTF-8') : strtolower($s);
}

function n_caracteres(string $s): int
{
    return (int)preg_match_all('/./us', $s);
}

// ---------- contas dos clientes (RF01) ----------
// As contas criadas no registo ficam em privado/contas.php, fora do Git.
// O ficheiro é PHP: se alguém o pedir pelo browser, não mostra nada.
// No Windows, o PHP pode falhar a escrever em caminhos com acentos (ex.: «5º Semestre»).
// Por isso, quando a página corre a partir da pasta do dashboard, usa-se um caminho relativo.
function ficheiro_contas(): string
{
    if (is_file('registo.php') && is_file('inc/auth.php')) return 'privado/contas.php';
    return __DIR__ . '/../privado/contas.php';
}

function contas_carregar(): array
{
    $f = ficheiro_contas();
    if (!is_file($f)) return [];
    $contas = include $f;
    return is_array($contas) ? $contas : [];
}

function contas_gravar(array $contas): bool
{
    $f = ficheiro_contas();
    $pasta = dirname($f);
    if (!is_dir($pasta) && !@mkdir($pasta, 0700, true)) return false;
    $conteudo = "<?php\n// Contas criadas no registo. Gerado pelo registo.php; não editar à mão.\nreturn "
              . var_export($contas, true) . ";\n";
    $ok = @file_put_contents($f, $conteudo, LOCK_EX) !== false;
    if (!$ok) error_log('SmartLight: não foi possível gravar ' . $f);
    return $ok;
}

// Casas que a sessão pode ver: null = todas (administrador)
function casas_permitidas(): ?array
{
    return $_SESSION['casas'] ?? null;
}

// Abre a sessão depois de as credenciais estarem verificadas
function entrar(string $nome, ?array $casas): void
{
    session_regenerate_id(true);
    $_SESSION['utilizador'] = $nome;
    $_SESSION['casas'] = $casas;
    unset($_SESSION['expirou']);
    interacao();
}
