"""Testes fictícios do filtro; sem API e sem dados reais."""

import json
from copy import deepcopy
from datetime import datetime, timedelta, timezone

import pytest

from ai.src import selecionar_leituras_disponiveis as modulo
from ai.src.calcular_energia import calcular
from ai.src.estimar_energia_pwm import estimar


INICIO = datetime(2026, 11, 10, 19, tzinfo=timezone.utc)
BASE = int(INICIO.timestamp())
EMISSAO = INICIO + timedelta(hours=1)


def criar_historico(deslocamentos=(0, 15, 30)):
    """Cria leituras com chegada imediata, num período de duas horas."""
    return {
        "no": {"no_id": "no3"},
        "de": BASE,
        "ate": BASE + 7199,
        "mais": False,
        "leituras": [
            {
                "divisao": "sala",
                "ts": BASE + deslocamento,
                "recebido_ts": BASE + deslocamento,
                "luz_raw": 1,
                "luz_pct": None,
                "presenca": 1,
                "led_pct": 100,
                "corrente_ma": 5.0,
                "modo": "auto",
            }
            for deslocamento in deslocamentos
        ],
    }


def energia_dos_segmentos(historico, selecao, metodo):
    """Integra separadamente, impedindo ligações através das exclusões."""
    resultado = []
    for segmento in selecao["segmentos"]:
        parcial = {**historico, "leituras": segmento["leituras"]}
        if metodo == "corrente":
            linhas = calcular(parcial, tensao_v=3.3, limite_intervalo=30)
        else:
            linhas = estimar(parcial, "no3", segmento["divisao"], 17.9, 30)
        resultado.extend(linhas)
    return resultado


def test_preserva_entrada_e_isola_saida():
    historico = criar_historico()
    historico["leituras"].reverse()
    original = deepcopy(historico)
    resultado = modulo.selecionar(historico, "no3", EMISSAO)

    assert resultado["selecionadas"] == 3
    assert resultado["excluidas"] == []
    assert resultado["corte_utc"] == "2026-11-10T19:55:00+00:00"
    assert [
        linha["ts"] for linha in resultado["segmentos"][0]["leituras"]
    ] == [BASE, BASE + 15, BASE + 30]
    resultado["segmentos"][0]["leituras"][0]["led_pct"] = 0
    assert historico == original


@pytest.mark.parametrize(
    "recebido,motivo",
    [
        ("ausente", "disponibilidade_desconhecida"),
        (None, "disponibilidade_desconhecida"),
        (True, "recebido_ts_invalido"),
        (False, "recebido_ts_invalido"),
        (0, "recebido_ts_invalido"),
        (-1, "recebido_ts_invalido"),
        (float(BASE), "recebido_ts_invalido"),
        (str(BASE), "recebido_ts_invalido"),
        (float("nan"), "recebido_ts_invalido"),
        (float("inf"), "recebido_ts_invalido"),
        (10**30, "recebido_ts_invalido"),
        (BASE - 1, "chegada_anterior_medicao"),
        (BASE + 3301, "recebida_depois_corte"),
    ],
)
def test_exclui_com_motivo(recebido, motivo):
    historico = criar_historico((0,))
    if recebido == "ausente":
        del historico["leituras"][0]["recebido_ts"]
    else:
        historico["leituras"][0]["recebido_ts"] = recebido

    resultado = modulo.selecionar(historico, "no3", EMISSAO)
    assert resultado["selecionadas"] == 0
    assert resultado["segmentos"] == []
    assert resultado["motivos"] == {motivo: 1}
    assert resultado["excluidas"][0]["indice_origem"] == 1
    assert "led_pct" not in resultado["excluidas"][0]


def test_fronteira_inclusiva_e_chegada_offline():
    historico = criar_historico((0, 3300, 3301))
    historico["leituras"][0]["recebido_ts"] = BASE + 3300
    resultado = modulo.selecionar(historico, "no3", EMISSAO)
    assert resultado["selecionadas"] == 2
    assert resultado["motivos"] == {"recebida_depois_corte": 1}


def test_medicao_futura_nao_passa_com_chegada_inconsistente():
    historico = criar_historico((3601,))
    historico["leituras"][0]["recebido_ts"] = BASE
    resultado = modulo.selecionar(historico, "no3", EMISSAO)
    assert resultado["selecionadas"] == 0
    assert resultado["motivos"] == {"chegada_anterior_medicao": 1}


@pytest.mark.parametrize("margem,quantidade", [(0, 3), (5, 1), (10, 0)])
def test_margem_configuravel(margem, quantidade):
    historico = criar_historico((3300, 3301, 3600))
    resultado = modulo.selecionar(historico, "no3", EMISSAO, margem)
    assert resultado["selecionadas"] == quantidade


@pytest.mark.parametrize(
    "margem",
    [-1, True, None, "5", float("nan"), float("inf"), 10**30],
)
def test_rejeita_margem_invalida(margem):
    with pytest.raises(ValueError, match="Margem"):
        modulo.selecionar(criar_historico(), "no3", EMISSAO, margem)


def test_exige_fuso_e_compara_instantes_em_utc():
    with pytest.raises(ValueError, match="fuso"):
        modulo.selecionar(
            criar_historico(), "no3", EMISSAO.replace(tzinfo=None)
        )
    local = EMISSAO.astimezone(timezone(timedelta(hours=1)))
    assert modulo.calcular_corte(local) == modulo.calcular_corte(EMISSAO)


@pytest.mark.parametrize(
    "erro", ["duplicado", "ts", "periodo", "pagina", "no"]
)
def test_mantem_validacao_estrutural(erro):
    historico = criar_historico()
    if erro == "duplicado":
        historico["leituras"].append(historico["leituras"][0].copy())
    elif erro == "ts":
        historico["leituras"][0]["ts"] = True
    elif erro == "periodo":
        historico["leituras"][0]["ts"] = BASE - 1
    elif erro == "pagina":
        historico["mais"] = True
    else:
        historico["no"]["no_id"] = "outro"

    with pytest.raises(ValueError):
        modulo.selecionar(historico, "no3", EMISSAO)


def test_separa_divisoes_e_interrompe_apenas_a_afetada():
    historico = criar_historico()
    quarto = [
        {**linha, "divisao": "quarto"} for linha in historico["leituras"]
    ]
    historico["leituras"][1]["recebido_ts"] = None
    historico["leituras"].extend(quarto)
    resultado = modulo.selecionar(historico, "no3", EMISSAO)
    assert [
        (item["divisao"], len(item["leituras"]))
        for item in resultado["segmentos"]
    ] == [("quarto", 3), ("sala", 1), ("sala", 1)]


@pytest.mark.parametrize("metodo", ["corrente", "pwm"])
def test_exclusao_nao_cria_intervalo_artificial(metodo):
    historico = criar_historico((0, 15, 30, 45))
    historico["leituras"][1]["recebido_ts"] = BASE + 4000
    selecao = modulo.selecionar(historico, "no3", EMISSAO)
    linhas = energia_dos_segmentos(historico, selecao, metodo)

    # Só 30 -> 45 pode ser integrado. Nunca ligar 0 -> 30.
    assert sum(linha["segundos_integrados"] for linha in linhas) == 15


@pytest.mark.parametrize("metodo", ["corrente", "pwm"])
@pytest.mark.parametrize(
    "minutos_extra,atraso_final,segundos",
    [(0, False, 3300), (5, False, 3600), (5, True, 3585)],
)
def test_cobertura_depende_das_duas_extremidades(
    metodo, minutos_extra, atraso_final, segundos
):
    historico = criar_historico(range(0, 3601, 15))
    if atraso_final:
        historico["leituras"][-1]["recebido_ts"] += 1
    original = deepcopy(historico)
    selecao = modulo.selecionar(
        historico, "no3", EMISSAO + timedelta(minutes=minutos_extra)
    )
    linhas = energia_dos_segmentos(historico, selecao, metodo)

    assert sum(
        linha["segundos_integrados"] for linha in linhas
    ) == segundos
    assert sum(
        linha["cobertura_proporcao"] for linha in linhas
    ) == pytest.approx(segundos / 3600)

    # O histórico usado posteriormente para os alvos permanece intacto.
    assert historico == original
    assert sum(
        linha["segundos_integrados"] for linha in calcular(historico)
    ) == 3600


@pytest.mark.parametrize("metodo", ["corrente", "pwm"])
def test_mantem_limite_temporal_do_calculo(metodo):
    historico = criar_historico((0, 15, 90))
    selecao = modulo.selecionar(historico, "no3", EMISSAO)
    linhas = energia_dos_segmentos(historico, selecao, metodo)

    assert sum(linha["segundos_integrados"] for linha in linhas) == 15
    assert sum(linha["segundos_excluidos"] for linha in linhas) == 75


def test_cli_nao_altera_nem_cria_ficheiros(
    tmp_path, monkeypatch, capsys
):
    caminho = tmp_path / "historico.json"
    historico = criar_historico()
    del historico["leituras"][0]["recebido_ts"]
    caminho.write_text(json.dumps(historico), encoding="utf-8-sig")
    original = caminho.read_bytes()

    monkeypatch.setattr("sys.argv", [
        "programa", "--origem", str(caminho), "--no", "no3",
        "--emissao", EMISSAO.isoformat(), "--detalhes",
    ])
    modulo.main()

    texto = capsys.readouterr().out
    assert "Leituras selecionadas: 2" in texto
    assert "disponibilidade_desconhecida" in texto
    assert caminho.read_bytes() == original
    assert list(tmp_path.iterdir()) == [caminho]