"""Verificação histórica com fontes fictícias, sem rede ou dados reais."""

import json
import sys
from copy import deepcopy
from datetime import datetime, timedelta, timezone

import pytest

from ai.src import verificar_configuracao_historica as modulo
from ai.src import preparar_dataset_entradas as dataset
from ai.tests.test_preparar_contexto_emissao import criar_caso, previsao


@pytest.fixture
def caso():
    historico, emissao = criar_caso()

    documentos = [
        previsao(historico, emissao - timedelta(hours=1))
    ]

    registo = {
        "configuracao_id": "config_ficticia_1",
        "no_id": "no_teste",
        "divisao": "sala",
        "inicio_utc": "2026-11-10T00:00:00+00:00",
        "confirmado_ate_utc": "2026-11-19T12:00:00+00:00",
        "sensor_luz": "digital",
        "unidade_luz_raw": "estado_0_1",
        "sensor_presenca": "PIR",
        "numero_leds": 1,
        "resistencia_ohm": 220,
        "ligacoes": "Circuito fictício estável",
        "origem_energia": "estimativa_pwm_potencia_assumida",
        "tensao_assumida_v": None,
        "potencia_referencia_mW": 10,
        "fonte_confirmacao": "Dados fictícios para testes",
    }

    return historico, documentos, registo


def entradas(caso):
    historico, documentos, registo = caso

    return modulo.preparar_entradas(
        historico,
        documentos,
        "no_teste",
        "sala",
        "2026-11-17",
        registo,
    )


def alvo_ficticio(caso, linhas):
    alvo = deepcopy(caso[0])

    inicio = int(
        datetime.fromisoformat(
            linhas[0]["inicio_hora_alvo_utc"]
        ).timestamp()
    )

    modelo = alvo["leituras"][0]

    alvo.update({
        "de": inicio,
        "ate": inicio + 86400,
        "leituras": [
            {
                **modelo,
                "ts": inicio + s,
                "recebido_ts": inicio + s,
            }
            for s in range(0, 3601, 15)
        ],
    })

    return alvo


def associar(caso, linhas, alvo=None):
    avaliacao = datetime(
        2026, 11, 19, 12, tzinfo=timezone.utc
    )

    return modulo.associar_alvos(
        linhas,
        alvo or alvo_ficticio(caso, linhas),
        "no_teste",
        "sala",
        avaliacao,
        caso[2],
        relogio=lambda: avaliacao,
    )


def test_preserva_valores_e_fontes_acrescentando_apenas_auditoria(caso):
    original = deepcopy(caso)

    anterior = dataset.preparar(
        caso[0],
        caso[1],
        "no_teste",
        "sala",
        "2026-11-17",
        metodo="pwm",
        potencia_referencia_mw=10,
    )

    novo = entradas(caso)

    assert novo["pontos_verificados"] == 241

    for a, b in zip(anterior["linhas"], novo["linhas"]):
        assert {k: b[k] for k in a} == a
        assert b["qa_tipo_verificacao"] == "confirmacao_retrospetiva"

    assert caso == original


def test_associa_sem_alterar_entradas_nem_energia(caso):
    linhas = entradas(caso)["linhas"]
    original = deepcopy(linhas)

    resultado = associar(caso, linhas)

    assert resultado["estados"] == {
        "disponivel": 1,
        "sem_cobertura": 23,
    }
    assert resultado["alvos"][0]["alvo_energia_mWh"] == pytest.approx(10)
    assert (
        resultado["alvos"][0]["alvo_configuracao_id"]
        == "config_ficticia_1"
    )
    assert linhas == original


@pytest.mark.parametrize("campo,valor", [
    ("no_id", "outro"),
    ("divisao", "quarto"),
    ("unidade_luz_raw", "lx"),
    ("numero_leds", True),
    ("resistencia_ohm", -1),
    ("potencia_referencia_mW", None),
    ("inicio_utc", "2026-11-20T00:00:00+00:00"),
    ("fonte_confirmacao", " "),
])
def test_rejeita_registo_invalido(caso, campo, valor):
    caso[2][campo] = valor

    with pytest.raises(ValueError):
        entradas(caso)


def test_rejeita_configuracao_desconhecida_na_emissao(caso):
    caso[2]["confirmado_ate_utc"] = "2026-11-17T19:00:00+00:00"

    with pytest.raises(ValueError, match="emissão"):
        entradas(caso)


def test_rejeita_historico_que_cruza_inicio_da_configuracao(caso):
    caso[2]["inicio_utc"] = "2026-11-17T17:30:00+00:00"

    with pytest.raises(ValueError, match="fora da configuração"):
        entradas(caso)


@pytest.mark.parametrize("fronteira", ["inicio", "fim"])
def test_inclui_apoios_fora_da_hora(fronteira, caso):
    historico = deepcopy(caso[0])
    a = historico["de"]

    inicio = datetime.fromtimestamp(a + 15, timezone.utc)
    fim = inicio + timedelta(seconds=15)
    registo = deepcopy(caso[2])

    if fronteira == "inicio":
        inicio += timedelta(seconds=1)
        registo["inicio_utc"] = inicio.isoformat()
    else:
        fim -= timedelta(seconds=1)
        registo["confirmado_ate_utc"] = fim.isoformat()

    with pytest.raises(ValueError, match="fora da configuração"):
        modulo.verificar_apoios(
            historico,
            "no_teste",
            "sala",
            inicio,
            fim,
            datetime(2026, 11, 19, tzinfo=timezone.utc),
            30,
            registo,
        )


def test_ignora_pontos_exteriores_sem_intervalo_utilizavel(caso):
    historico = caso[0]
    antigo = historico["de"] - 86400 * 20

    historico["de"] = antigo
    historico["leituras"].insert(0, {
        **historico["leituras"][0],
        "ts": antigo,
        "recebido_ts": antigo,
    })

    assert entradas(caso)["pontos_verificados"] == 241


def test_extensao_da_confirmacao_preserva_identidade_fisica(caso):
    linhas = entradas(caso)["linhas"]

    caso[2]["confirmado_ate_utc"] = "2026-11-19T13:00:00+00:00"

    assert (
        associar(caso, linhas)["alvos"][0]["alvo_estado"]
        == "disponivel"
    )


def test_rejeita_troca_hardware_mesmo_com_mesmo_id(caso):
    linhas = entradas(caso)["linhas"]
    caso[2]["resistencia_ohm"] = 330

    with pytest.raises(ValueError, match="compatível"):
        associar(caso, linhas)


def test_rejeita_referencia_energetica_diferente(caso):
    linhas = entradas(caso)["linhas"]
    caso[2]["potencia_referencia_mW"] = 20

    with pytest.raises(ValueError, match="Referência"):
        associar(caso, linhas)


def test_csv_antigo_nao_e_declarado_verificado(caso):
    linhas = entradas(caso)["linhas"]

    for linha in linhas:
        del linha["qa_configuracao_sha256"]

    with pytest.raises(ValueError, match="sem configuração"):
        associar(caso, linhas)


def test_rejeita_dia_alvo_fora_do_periodo_confirmado(caso):
    linhas = entradas(caso)["linhas"]
    caso[2]["confirmado_ate_utc"] = "2026-11-18T12:00:00+00:00"

    with pytest.raises(ValueError, match="integralmente confirmado"):
        associar(caso, linhas)


def test_cli_sem_destino_preserva_ficheiros(
    caso, tmp_path, monkeypatch, capsys
):
    caminhos = []

    for nome, dados in zip(
        ("historico", "previsao", "configuracao"),
        (caso[0], caso[1][0], caso[2]),
    ):
        caminho = tmp_path / f"{nome}.json"
        caminho.write_text(
            json.dumps(dados),
            encoding="utf-8",
        )
        caminhos.append(caminho)

    antes = {
        p.name: p.read_bytes()
        for p in tmp_path.iterdir()
    }

    monkeypatch.setattr(sys, "argv", [
        "modulo",
        "entradas",
        "--historico", str(caminhos[0]),
        "--previsoes", str(caminhos[1]),
        "--configuracao", str(caminhos[2]),
        "--no", "no_teste",
        "--divisao", "sala",
        "--data-emissao", "2026-11-17",
    ])

    modulo.main()

    assert "Nenhum ficheiro criado" in capsys.readouterr().out
    assert {
        p.name: p.read_bytes()
        for p in tmp_path.iterdir()
    } == antes