"""Testes do cálculo energético com leituras fictícias."""
from ai.src.calcular_energia import calcular_total_iluminacao
from ai.src import calcular_energia as modulo_energia
from copy import deepcopy
import csv
import json
import sys
import pytest

from ai.src.calcular_energia import calcular


# Timestamp correspondente a 2026-11-02 00:00:00 UTC.
INICIO = 1793577600


def criar_resposta(pontos, divisao="teste"):
    """Cria uma resposta da API a partir de pares (segundos, corrente)."""
    return {
        "no": {"no_id": "no1"},
        "mais": False,
        "leituras": [
            {
                "divisao": divisao,
                "ts": INICIO + segundos,
                "corrente_ma": corrente,
            }
            for segundos, corrente in pontos
        ],
    }


def test_corrente_constante_e_preservacao():
    """Verifica unidades, duração real e preservação da entrada."""
    resposta = criar_resposta([(0, 10), (15, 10), (31, 10)])
    original = deepcopy(resposta)

    resultado = calcular(resposta)
    hora = resultado[0]

    # 3,3 V × 10 mA = 33 mW, durante 31 segundos.
    esperado = 33 * 31 / 3600
    assert hora["energia_mWh"] == pytest.approx(esperado)
    assert hora["energia_Wh"] == pytest.approx(esperado / 1000)
    assert hora["segundos_integrados"] == 31
    assert hora["segundos_excluidos"] == 0
    assert hora["cobertura_proporcao"] == pytest.approx(31 / 3600)
    assert resposta == original


def test_trapezio_com_corrente_variavel():
    """Verifica a média das potências nas extremidades do intervalo."""
    resposta = criar_resposta([(0, 0), (20, 10)])

    resultado = calcular(resposta)

    # Potência média de (0 + 33) / 2 = 16,5 mW, durante 20 segundos.
    assert resultado[0]["energia_mWh"] == pytest.approx(
        16.5 * 20 / 3600
    )


def test_divide_energia_na_fronteira_horaria():
    """Verifica a interpolação ao atravessar a mudança de hora."""
    resposta = criar_resposta([(3590, 0), (3610, 10)])

    resultado = calcular(resposta)

    assert len(resultado) == 2
    assert resultado[0]["hora_utc"] == "2026-11-02T00:00:00+00:00"
    assert resultado[1]["hora_utc"] == "2026-11-02T01:00:00+00:00"

    # Na fronteira, a potência interpolada é 16,5 mW.
    # Primeiro segmento: média de 0 e 16,5 mW, durante 10 segundos.
    assert resultado[0]["energia_mWh"] == pytest.approx(
        8.25 * 10 / 3600
    )

    # Segundo segmento: média de 16,5 e 33 mW, durante 10 segundos.
    assert resultado[1]["energia_mWh"] == pytest.approx(
        24.75 * 10 / 3600
    )
    assert [hora["segundos_integrados"] for hora in resultado] == [10, 10]

    # A divisão pelas horas deve conservar a energia do intervalo inteiro.
    assert sum(hora["energia_mWh"] for hora in resultado) == pytest.approx(
        16.5 * 20 / 3600
    )


@pytest.mark.parametrize(
    "duracao,integrados,excluidos",
    [(30, 30, 0), (31, 0, 31)],
)
def test_fronteira_do_limite(duracao, integrados, excluidos):
    """Aceita exatamente 30 segundos e exclui intervalos superiores."""
    resposta = criar_resposta([(0, 10), (duracao, 10)])

    hora = calcular(resposta)[0]

    assert hora["segundos_integrados"] == integrados
    assert hora["segundos_excluidos"] == excluidos

    if integrados:
        assert hora["energia_mWh"] == pytest.approx(33 * duracao / 3600)
    else:
        assert hora["energia_mWh"] is None


def test_limite_configuravel():
    """Permite aceitar um intervalo maior através do parâmetro explícito."""
    resposta = criar_resposta([(0, 10), (40, 10)])

    hora = calcular(resposta, limite_intervalo=40)[0]

    assert hora["segundos_integrados"] == 40
    assert hora["energia_mWh"] == pytest.approx(33 * 40 / 3600)


@pytest.mark.parametrize("corrente", [None, -1, float("nan"), float("inf")])
def test_corrente_invalida_exclui_intervalos_adjacentes(corrente):
    """Mantém a interrupção provocada por uma medição inválida."""
    resposta = criar_resposta([(0, 10), (15, corrente), (30, 10)])

    hora = calcular(resposta)[0]

    # Os dois intervalos utilizam a medição inválida.
    assert hora["segundos_integrados"] == 0
    assert hora["segundos_excluidos"] == 30
    assert hora["energia_mWh"] is None


def test_corrente_zero_tem_energia_zero():
    """Distingue uma medição válida de zero da ausência de medição."""
    resposta = criar_resposta([(0, 0), (15, 0)])

    hora = calcular(resposta)[0]

    assert hora["energia_mWh"] == 0
    assert hora["segundos_integrados"] == 15


def test_leitura_isolada():
    """Uma única leitura permite identificar a hora, com cobertura zero."""
    resposta = criar_resposta([(14, 5)])

    hora = calcular(resposta)[0]

    assert hora["energia_mWh"] is None
    assert hora["segundos_integrados"] == 0
    assert hora["cobertura_proporcao"] == 0


def test_separa_divisoes():
    """Calcula cada divisão com os seus próprios intervalos."""
    resposta = criar_resposta([(0, 10), (15, 10)], divisao="sala")
    quarto = criar_resposta([(0, 20), (15, 20)], divisao="quarto")
    resposta["leituras"].extend(quarto["leituras"])

    resultado = {
        hora["divisao"]: hora
        for hora in calcular(resposta)
    }

    assert resultado["sala"]["energia_mWh"] == pytest.approx(33 * 15 / 3600)
    assert resultado["quarto"]["energia_mWh"] == pytest.approx(66 * 15 / 3600)


def test_rejeita_duplicados():
    """Rejeita dois registos da mesma divisão no mesmo instante."""
    resposta = criar_resposta([(0, 10), (0, 10)])

    with pytest.raises(ValueError, match="duplicado"):
        calcular(resposta)


def test_rejeita_resposta_com_mais_paginas():
    """Impede calcular sobre uma resposta que ainda indica continuação."""
    resposta = criar_resposta([(0, 10), (15, 10)])
    resposta["mais"] = True

    with pytest.raises(ValueError, match="mais=false"):
        calcular(resposta)

@pytest.fixture
def ambiente_exportacao_energia(tmp_path, monkeypatch):
    """Isola a execução do terminal numa pasta temporária."""
    pasta_ai = tmp_path / "ai"
    pasta_processed = pasta_ai / "data" / "processed"
    pasta_processed.mkdir(parents=True)
    origem = pasta_ai / "historico.json"

    resposta = {
        "no": {"no_id": "no1"},
        "mais": False,
        "leituras": [
            {"divisao": "sala", "ts": 1793577600, "corrente_ma": 0},
            {"divisao": "sala", "ts": 1793577615, "corrente_ma": 0},
        ],
    }
    origem.write_text(json.dumps(resposta), encoding="utf-8")
    monkeypatch.setattr(modulo_energia, "AI_DIR", pasta_ai)

    def executar(destino):
        monkeypatch.setattr(
            sys,
            "argv",
            [
                "calcular_energia",
                "--origem", str(origem),
                "--destino", str(destino),
            ],
        )
        modulo_energia.main()

    return origem, pasta_processed, executar


def test_exportacao_preserva_destino_existente(ambiente_exportacao_energia):
    origem, pasta, executar = ambiente_exportacao_energia
    destino = pasta / "existente.csv"
    destino.write_bytes(b"resultado anterior\n")
    original = origem.read_bytes()

    with pytest.raises(ValueError, match="já existe"):
        executar(destino)

    assert destino.read_bytes() == b"resultado anterior\n"
    assert origem.read_bytes() == original


def test_exportacao_rejeita_destino_exterior(ambiente_exportacao_energia):
    origem, pasta, executar = ambiente_exportacao_energia
    destino = pasta.parent / "fora.csv"

    with pytest.raises(ValueError, match="ai/data/processed"):
        executar(destino)

    assert not destino.exists()


def test_exportacao_rejeita_extensao_invalida(ambiente_exportacao_energia):
    origem, pasta, executar = ambiente_exportacao_energia
    destino = pasta / "resultado.json"

    with pytest.raises(ValueError, match="extensão"):
        executar(destino)

    assert not destino.exists()


@pytest.mark.parametrize("corrente", [None, 0])
def test_exportacao_distingue_ausencia_de_zero(
    ambiente_exportacao_energia, capsys, corrente
):
    """Confirma a distinção tanto no CSV como na mensagem do terminal."""
    origem, pasta, executar = ambiente_exportacao_energia
    resposta = json.loads(origem.read_text(encoding="utf-8"))

    for leitura in resposta["leituras"]:
        leitura["corrente_ma"] = corrente

    origem.write_text(json.dumps(resposta), encoding="utf-8")
    original = origem.read_bytes()
    destino = pasta / "resultado.csv"

    executar(destino)

    mensagem = capsys.readouterr().out
    with destino.open(encoding="utf-8", newline="") as ficheiro:
        linhas = list(csv.DictReader(ficheiro))

    assert len(linhas) == 1
    assert origem.read_bytes() == original
    linha = linhas[0]

    if corrente is None:
        assert linha["energia_mWh"] == ""
        assert linha["energia_Wh"] == ""
        assert int(linha["segundos_integrados"]) == 0
        assert int(linha["segundos_excluidos"]) == 15
        assert "nenhum valor calculado" in mensagem
        assert "0.000000 mWh" not in mensagem
    else:
        assert float(linha["energia_mWh"]) == 0
        assert float(linha["energia_Wh"]) == 0
        assert int(linha["segundos_integrados"]) == 15
        assert int(linha["segundos_excluidos"]) == 0
        assert "0.000000 mWh" in mensagem
        assert "nenhum valor calculado" not in mensagem

@pytest.fixture
def caso_total():
    """Dados fictícios; corrente repetida no quarto para detetar duplicação."""
    inicio = 1793577600
    resposta = {
        "no": {"no_id": "no5"},
        "mais": False,
        "leituras": [
            {
                "divisao": d,
                "ts": inicio + s,
                "corrente_ma": 12.4,
                "led_pct": None,
            }
            for s in (0, 15, 30)
            for d in ("sala", "quarto")
        ],
    }
    opcoes = dict(
        no_esperado="no5",
        divisao_origem="sala",
        divisoes_abrangidas=["sala", "quarto"],
        inicio_utc="2026-11-02T00:00:00+00:00",
    )
    return resposta, opcoes


def test_total_sem_dupla_contagem_e_sem_alterar_entrada(caso_total):
    resposta, opcoes = caso_total
    original = deepcopy(resposta)

    hora = calcular_total_iluminacao(resposta, **opcoes)[0]

    assert hora["energia_mWh"] == pytest.approx(
        3.3 * 12.4 * 30 / 3600
    )
    assert hora["segundos_integrados"] == 30
    assert hora["divisao"] == "total_iluminacao"
    assert hora["ambito_energia"] == "total_iluminacao"
    assert hora["divisao_origem_corrente"] == "sala"
    assert set(json.loads(hora["divisoes_abrangidas"])) == {
        "sala", "quarto"
    }
    assert hora["origem_energia"] == "corrente_medida_tensao_assumida"
    assert resposta == original


def test_total_nao_integra_intervalo_que_cruza_corte(caso_total):
    resposta, opcoes = caso_total
    opcoes["inicio_utc"] = "2026-11-02T00:00:10+00:00"

    hora = calcular_total_iluminacao(resposta, **opcoes)[0]

    # Só integra 00:00:15 a 00:00:30.
    assert hora["segundos_integrados"] == 15
    assert hora["energia_mWh"] == pytest.approx(
        3.3 * 12.4 * 15 / 3600
    )


@pytest.mark.parametrize("corrente,esperado", [(None, None), (0, 0)])
def test_total_distingue_corrente_ausente_e_zero(
    caso_total, corrente, esperado
):
    resposta, opcoes = caso_total
    for leitura in resposta["leituras"]:
        if leitura["divisao"] == "sala":
            leitura["corrente_ma"] = corrente

    hora = calcular_total_iluminacao(resposta, **opcoes)[0]

    assert hora["energia_mWh"] == esperado
    assert hora["segundos_integrados"] == (
        0 if corrente is None else 30
    )


def test_total_exclui_intervalo_longo(caso_total):
    resposta, opcoes = caso_total
    resposta["leituras"] = [
        resposta["leituras"][0],
        resposta["leituras"][4],
    ]
    resposta["leituras"][1]["ts"] += 25

    hora = calcular_total_iluminacao(resposta, **opcoes)[0]

    assert hora["segundos_integrados"] == 0
    assert hora["segundos_excluidos"] == 55
    assert hora["energia_mWh"] is None


def test_total_ponto_isolado_nao_cria_energia(caso_total):
    resposta, opcoes = caso_total
    resposta["leituras"] = resposta["leituras"][:1]

    hora = calcular_total_iluminacao(resposta, **opcoes)[0]

    assert hora["energia_mWh"] is None
    assert hora["cobertura_proporcao"] == 0


def test_total_rejeita_duplicado_na_origem(caso_total):
    resposta, opcoes = caso_total
    resposta["leituras"].append(dict(resposta["leituras"][0]))

    with pytest.raises(ValueError, match="duplicado"):
        calcular_total_iluminacao(resposta, **opcoes)


def test_total_rejeita_no_incorreto(caso_total):
    resposta, opcoes = caso_total
    opcoes["no_esperado"] = "no1"

    with pytest.raises(ValueError, match="nó"):
        calcular_total_iluminacao(resposta, **opcoes)


@pytest.mark.parametrize(
    "inicio",
    [
        "invalido",
        "2026-11-02T00:00:00",
        "2026-11-02T00:00:00.5+00:00",
    ],
)
def test_total_rejeita_corte_invalido(caso_total, inicio):
    resposta, opcoes = caso_total
    opcoes["inicio_utc"] = inicio

    with pytest.raises(ValueError, match="Início"):
        calcular_total_iluminacao(resposta, **opcoes)


@pytest.mark.parametrize(
    "divisoes",
    [["quarto"], ["sala", "sala"], "sala"],
)
def test_total_rejeita_ambito_invalido(caso_total, divisoes):
    resposta, opcoes = caso_total
    opcoes["divisoes_abrangidas"] = divisoes

    with pytest.raises(ValueError, match="Divisões"):
        calcular_total_iluminacao(resposta, **opcoes)


def test_total_sem_dados_posteriores_nao_inventa_resultado(caso_total):
    resposta, opcoes = caso_total
    opcoes["inicio_utc"] = "2026-11-03T00:00:00+00:00"

    with pytest.raises(ValueError, match="Sem leituras"):
        calcular_total_iluminacao(resposta, **opcoes)


@pytest.mark.parametrize("segundo,integrados", [(0, 3600), (10, 3570)])
def test_total_corte_respeita_cobertura_horaria(
    caso_total, segundo, integrados
):
    resposta, opcoes = caso_total
    resposta["leituras"] = [
        {
            "divisao": "sala",
            "ts": 1793577600 + s,
            "corrente_ma": 6.2,
        }
        for s in range(0, 3601, 30)
    ]
    opcoes["inicio_utc"] = (
        f"2026-11-02T00:00:{segundo:02d}+00:00"
    )

    hora = calcular_total_iluminacao(resposta, **opcoes)[0]

    assert hora["segundos_integrados"] == integrados
    assert hora["cobertura_proporcao"] == pytest.approx(
        integrados / 3600
    )