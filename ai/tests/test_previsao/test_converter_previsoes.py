"""Testes do conversor com previsões fictícias e sem treino."""

import json
from copy import deepcopy
from unittest.mock import patch

import pytest

from ai.src.previsao import gerar_previsoes as g, persistencia as p
from ai.src.previsao.converter_previsoes import converter_previsoes
from ai.tests.test_previsao.test_gerar_previsoes import calendario


def criar(data="2026-12-07", n=24, falta=False):
    rf = {**p._perfil("a" * 64), **p._formato(),
          "criado_em_utc": "2026-12-06T19:55:00+00:00"}
    emissao, linhas = calendario(rf, data, n)
    brutas = [dict(estado="disponivel", energia_prevista_mWh=e, motivo=None)
              for e in [18.0, 0.0] + [0.25] * (n - 2)]
    if falta:
        brutas[2].update(estado="indisponivel", energia_prevista_mWh=None,
                         motivo="feature_ausente")
    with patch.object(g.avaliar_modelos, "_prever_modelo", return_value=brutas):
        return g._prever_dia(linhas, rf, emissao)


@pytest.mark.parametrize("data,n", [
    ("2027-03-28", 23), ("2026-12-07", 24), ("2027-10-31", 25),
])
@pytest.mark.parametrize("falta", [True, False])
def test_calendario(data, n, falta):
    dia = criar(data, n, falta)
    copia = deepcopy(dia)
    texto = converter_previsoes(dia, ficticio=True)
    r = json.loads(texto)
    assert dia == copia
    assert r["unidade_energia"] == "Wh" and r["exemplo"]["ficticio"]
    assert r["modelo"]["referencia_energia"] == {"tensao_assumida_v": 3.3}
    assert r["emissao_utc"].endswith("Z") and "total_diario" not in r
    assert "sha256" not in texto and "qa_" not in texto
    itens = r["intervalos"]
    assert len(itens) == len({h["inicio_hora_alvo_utc"] for h in itens}) == n
    assert all(h["fim_hora_alvo_utc"].endswith("Z") for h in itens)
    assert itens[0]["energia_prevista"] == 0.018
    assert itens[1]["energia_prevista"] == 0
    assert "motivo_indisponibilidade" not in itens[1]
    if falta:
        assert itens[2]["energia_prevista"] is None
        assert itens[2]["motivo_indisponibilidade"] == "feature_ausente"
    else:
        assert itens[2]["energia_prevista"] == 0.00025


def test_pwm():
    d = criar()
    d["contexto"].update(no_id="no2", divisao="quarto", tensao_assumida_v=None,
                        origem_energia="estimativa_pwm_potencia_assumida",
                        potencia_referencia_mW=18.5)
    for h in d["previsoes"]:
        h.update(no_id="no2", divisao="quarto")
    r = json.loads(converter_previsoes(d))
    assert r["ambito_eletrico"] == {"tipo": "divisao", "divisao": "quarto"}
    assert r["modelo"]["referencia_energia"] == {"potencia_referencia_mW": 18.5}
    assert "exemplo" not in r and r["id_emissao"].startswith(d["natureza"])


def test_proibe_total_parcial():
    d = criar(falta=True)
    d["total_diario_mWh"] = 0
    with pytest.raises(ValueError):
        converter_previsoes(d)


@pytest.mark.parametrize("mudanca", [
    {"energia_prevista_mWh": e} for e in (-1, True, None, float("inf"), float("nan"))
] + [
    {"estado": "desconhecido"}, {"estado": "indisponivel"},
    {"estado": "indisponivel", "energia_prevista_mWh": None},
    {"motivo": "incoerente"}, {"divisao": "quarto"}, {"no_id": "no2"},
    {"nome_modelo": "outro"}, {"versao_modelo": "2.0"}, {"hora_local": 12},
])
def test_rejeita_hora(mudanca):
    d = criar()
    d["previsoes"][0].update(mudanca)
    with pytest.raises(ValueError):
        converter_previsoes(d)


@pytest.mark.parametrize("alterar", [
    lambda d: d["previsoes"].pop(4),
    lambda d: d["previsoes"].reverse(),
    lambda d: d["previsoes"][1].update(d["previsoes"][0]),
    lambda d: d.update(unidade="Wh"),
    lambda d: d.update(data_alvo_local="2026-12-08"),
    lambda d: d.update(total_diario_mWh=0),
    lambda d: d["cobertura"].update(horas_disponiveis=23),
    lambda d: d["contexto"].update(no_id="no5"),
    lambda d: d["contexto"].update(ambito_energia="total_iluminacao"),
    lambda d: d["contexto"].update(potencia_referencia_mW=18.5),
])
def test_rejeita_dia(alterar):
    d = criar()
    alterar(d)
    with pytest.raises(ValueError):
        converter_previsoes(d)
