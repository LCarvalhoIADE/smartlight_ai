<?php
// Dados inventados, no mesmo formato do servidor, para testar sem ligação.
// Casas e divisões iguais às reais (firmware em iot/ e tabela «Nós instalados» do relatório):
//   no1 sala      Portugal, BH1750 em lux, consumo medido com o INA219
//   no2 corredor e quarto   Suíça, fotorresistência 0–4095
//   no3 sala e no4 sala     Portugal, módulo de luz digital (claro/escuro)
//   no5 maquete, sala e quarto   BH1750 e INA219, só para a demonstração
// A casa 4 fica parada há 10 minutos, para se ver o estado «sem comunicação» (RF40).

function exemplo(string $o, array $cfg): array
{
    $nos = [
        ['no_id' => 'no1', 'descricao' => null,      'pais' => 'PT', 'fuso' => 'Europe/Lisbon', 'sensor_luz' => 'lux',       'divisoes' => ['sala'],               'atraso' => 0],
        ['no_id' => 'no2', 'descricao' => null,      'pais' => 'CH', 'fuso' => 'Europe/Zurich', 'sensor_luz' => 'analogico', 'divisoes' => ['corredor', 'quarto'], 'atraso' => 0],
        ['no_id' => 'no3', 'descricao' => null,      'pais' => 'PT', 'fuso' => 'Europe/Lisbon', 'sensor_luz' => 'digital',   'divisoes' => ['sala'],               'atraso' => 0],
        ['no_id' => 'no4', 'descricao' => null,      'pais' => 'PT', 'fuso' => 'Europe/Lisbon', 'sensor_luz' => 'digital',   'divisoes' => ['sala'],               'atraso' => 600],
        ['no_id' => 'no5', 'descricao' => 'maquete', 'pais' => 'PT', 'fuso' => 'Europe/Lisbon', 'sensor_luz' => 'lux',       'divisoes' => ['sala', 'quarto'],     'atraso' => 0],
    ];
    $agora = time();

    if ($o === 'nos') {
        return ['nos' => array_map(fn($n) => ['no_id' => $n['no_id'], 'descricao' => $n['descricao'], 'sensor_luz' => $n['sensor_luz'],
            'fuso' => $n['fuso'], 'pais' => $n['pais'], 'latitude' => null, 'longitude' => null], $nos)];
    }

    if ($o === 'previsao') {
        $no  = $_GET['no_id'] ?? 'no2';
        $div = $_GET['divisao'] ?? 'quarto';
        $n = current(array_filter($nos, fn($x) => $x['no_id'] === $no)) ?: $nos[1];
        return previsao_exemplo($no, $div, $n['fuso']);
    }

    if ($o === 'historico') {
        $no = $_GET['no_id'] ?? 'no2';
        $n = current(array_filter($nos, fn($x) => $x['no_id'] === $no)) ?: $nos[1];
        $linhas = [];
        for ($ts = $agora - 86400; $ts <= $agora - $n['atraso']; $ts += 15) {
            $linhas[] = leitura_exemplo($n['no_id'], $_GET['divisao'] ?? $n['divisoes'][0], $ts, $n['sensor_luz']);
        }
        return ['leituras' => $linhas];
    }

    $linhas = [];
    foreach ($nos as $n) {
        foreach ($n['divisoes'] as $d) {
            $linhas[] = leitura_exemplo($n['no_id'], $d, $agora - $n['atraso'], $n['sensor_luz']);
        }
    }
    return ['agora' => $agora, 'offline_s' => $cfg['offline_s'], 'leituras' => $linhas];
}

function leitura_exemplo(string $no, string $div, int $ts, string $sensor): array
{
    $h = (int)gmdate('G', $ts);
    $dia = $h >= 7 && $h < 18;                       // de dia há luz natural
    $pres = (int)((intdiv($ts, 900) + crc32($no . $div)) % 3 === 0);   // presença aos blocos de 15 min
    $led = $pres ? ($dia ? 40 : 100) : 0;
    $raw = match ($sensor) {
        'digital' => $dia ? 0 : 1,
        'lux'     => $dia ? 320 : 4,
        default   => $dia ? 3100 : 600,
    };
    return ['no_id' => $no, 'divisao' => $div, 'ts' => $ts, 'luz_raw' => $raw,
            'luz_pct' => $sensor === 'analogico' ? intdiv($raw * 100, 4095) : null,
            'presenca' => $pres, 'led_pct' => $led,
            // Corrente só onde há INA219 (no1 e maquete); na maquete fica no registo da sala
            'corrente_ma' => $no === 'no1' || ($no === 'no5' && $div === 'sala') ? round(5.4 * $led / 100, 1) : null,
            'modo' => 'auto', 'sensor_luz' => $sensor];
}

// Previsão inventada para amanhã, no formato do contrato de previsões do Diego (energia em Wh).
// Mais consumo ao fim do dia e de manhã cedo, como numa casa real.
function previsao_exemplo(string $no, string $div, string $fuso): array
{
    $tz = new DateTimeZone($fuso);
    $amanha = new DateTimeImmutable('tomorrow', $tz);
    $emissao = (new DateTimeImmutable('today 20:00', $tz))->setTimezone(new DateTimeZone('UTC'));
    $perfil = [0, 0, 0, 0, 0, 0, 0.1, 0.35, 0.2, 0, 0, 0, 0.05, 0, 0, 0, 0.1, 0.3, 0.55, 0.7, 0.75, 0.6, 0.35, 0.1];
    $semente = crc32($no . $div);
    $intervalos = [];
    for ($h = $amanha; $h < $amanha->modify('+1 day'); $h = $h->modify('+1 hour')) {
        $hora = (int)$h->format('G');
        $variacao = 0.85 + (($semente >> $hora) & 7) / 25;
        $intervalos[] = [
            'inicio_hora_alvo_utc' => $h->setTimezone(new DateTimeZone('UTC'))->format('Y-m-d\TH:i:s\Z'),
            'fim_hora_alvo_utc'    => $h->modify('+1 hour')->setTimezone(new DateTimeZone('UTC'))->format('Y-m-d\TH:i:s\Z'),
            'estado_previsao'      => 'disponivel',
            'energia_prevista'     => round(0.0185 * $perfil[$hora] * $variacao, 5),   // Wh
        ];
    }
    return [
        'versao_contrato' => 'proposta-0.1',
        'id_emissao'      => 'EXEMPLO-' . $no . '-' . $div,
        'no_id'           => $no,
        'fuso'            => $fuso,
        'emissao_utc'     => $emissao->format('Y-m-d\TH:i:s\Z'),
        'data_alvo_local' => $amanha->format('Y-m-d'),
        'unidade_energia' => 'Wh',
        'ambito_eletrico' => ['tipo' => 'divisao', 'divisao' => $div],
        'modelo'          => ['id' => 'EXEMPLO', 'versao' => 'exemplo-0', 'metodo' => 'random_forest_regressor'],
        'intervalos'      => $intervalos,
        'exemplo'         => ['ficticio' => true],
    ];
}
