"""Geração diária com relógio, histórico e estimador fictícios, sem rede."""

from copy import deepcopy
from datetime import datetime, timedelta, timezone
from unittest.mock import Mock, patch
from zoneinfo import ZoneInfo

import pytest

from ai.src.preparar_alvo_energia import ORIGEM_CORRENTE
from ai.src.previsao import gerar_previsoes as gerador, persistencia
from ai.src.previsao.converter_previsoes import converter_previsoes
from ai.src.previsao.enviar_previsoes import TransporteSimulado, simular_envio
from ai.src.verificar_configuracao_historica import validar_configuracao
from ai.tests.test_previsao.test_gerar_previsoes import bloco, calendario
from ai.tests.test_previsao.test_persistencia import selecao_pwm


UTC = timezone.utc
LISBOA = ZoneInfo("Europe/Lisbon")
HORA = timedelta(hours=1)
SEGUNDO = timedelta(seconds=1)
TOLERANCIA = timedelta(minutes=5)
EMISSAO = datetime(2026, 12, 30, 20, tzinfo=UTC)
CORTE = EMISSAO - timedelta(minutes=5)
MEDIA = "energia_media_mesma_hora_mWh"


class EstimadorFicticio:
    """Devolve a média recebida para tornar observáveis as lacunas e os zeros."""

    feature_names_in_ = ("hora_local", MEDIA)

    def predict(self, entradas):
        assert tuple(entradas.columns) == self.feature_names_in_
        return entradas[MEDIA].tolist()


def cenario(emissao=EMISSAO, horas=1, corrente=1.0):
    """Cada hora tem 240 intervalos de 15 segundos, com ambos os apoios."""
    fim = int((emissao - HORA).timestamp())
    inicio = fim - horas * 3600
    dados = bloco(inicio, fim, range(inicio, fim + 1, 15))
    dados["no"].update(sensor_luz="lux", latitude=0.0, longitude=0.0)
    for leitura in dados["leituras"]:
        leitura["corrente_ma"] = corrente

    registo = selecao_pwm(no="no1", divisao="sala").registo
    registo.update(
        configuracao_id="no1_sala_bh1750_ld2410c_ina219_v1",
        confirmado_ate_utc="2026-12-26T23:59:59Z",
        sensor_luz="lux",
        unidade_luz_raw="lx",
        origem_energia=ORIGEM_CORRENTE,
        tensao_assumida_v=3.3,
        potencia_referencia_mW=None,
    )
    assinatura = validar_configuracao(registo, "no1", "sala")[2]
    ativa = {
        "configuracao_id": registo["configuracao_id"],
        "configuracao_sha256": assinatura,
        "no_id": "no1",
        "divisao": "sala",
        "fuso": "Europe/Lisbon",
        "estado": "ativa",
        "revisao": 3,
        "ativa_desde_utc": "2026-12-27T00:00:00Z",
        "ultima_verificacao_utc": (emissao - timedelta(minutes=5)).isoformat(),
        "responsavel_confirmacao": "Ensaio sintético",
    }
    primeiro = datetime(2026, 11, 3, 1, tzinfo=UTC)
    rf = {
        **persistencia._perfil(assinatura),
        **persistencia._formato(),
        "modelo": EstimadorFicticio(),
        "criado_em_utc": "2026-12-17T12:00:00+00:00",
        "intervalos_treino": tuple(
            ("no1", "sala", primeiro + i * HORA, primeiro + (i + 1) * HORA)
            for i in range(774)
        ),
    }
    argumentos = {
        "historicos": dados,
        "registo": registo,
        "ativa": ativa,
        "sha256_esperado": "a" * 64,
        "idade_maxima": HORA,
        "tolerancia": TOLERANCIA,
    }
    return argumentos, rf


@pytest.fixture
def caso():
    return cenario()


def executar(caso, inicio=EMISSAO + SEGUNDO, fim=EMISSAO + 42 * SEGUNDO):
    argumentos, rf = caso
    with (
        patch.object(gerador, "agora_utc", side_effect=[inicio, fim]),
        patch.object(persistencia, "carregar_rf", return_value=rf) as carregar,
    ):
        dia = gerador.gerar_previsoes_operacionais(**argumentos)
    selecao = persistencia.SelecaoRF(
        "no1", "sala", "v1", argumentos["registo"], "Europe/Lisbon"
    )
    carregar.assert_called_once_with(argumentos["sha256_esperado"], selecao=selecao)
    return dia


def test_separa_processamento_emissao_e_proveniencia(caso):
    argumentos, rf = caso
    originais = deepcopy(argumentos)
    metadados = deepcopy({k: v for k, v in rf.items() if k != "modelo"})
    prever = gerador.avaliar_modelos._prever_modelo
    with patch.object(
        gerador.avaliar_modelos, "_prever_modelo", wraps=prever
    ) as chamada:
        dia = executar(caso)

    modelo, _, linhas = chamada.call_args.args
    assert modelo is rf
    assert argumentos == originais
    assert {k: v for k, v in rf.items() if k != "modelo"} == metadados
    assert dia["natureza"] == "operacional"
    assert dia["publicacao_autorizada"] is False
    assert dia["unidade"] == "mWh"
    assert dia["emissao_utc"] == EMISSAO.isoformat()
    assert dia["inicio_processamento_utc"] == (EMISSAO + SEGUNDO).isoformat()
    assert dia["gerado_em_utc"] == (EMISSAO + 42 * SEGUNDO).isoformat()
    assert dia["corte_sensores_utc"] == CORTE.isoformat()
    assert dia["data_alvo_local"] == "2026-12-31"
    assert dia["tipo_verificacao_treino"] == "confirmacao_retrospetiva"
    auditoria = dia["verificacao_operacional"]
    assert auditoria["tipo_verificacao"] == "configuracao_operacional"
    assert auditoria["revisao_operacional"] == 3
    assert auditoria["pontos_verificados"] == 241
    assert auditoria["autoriza_publicacao"] is False
    for linha in linhas:
        assert linha["qa_tipo_verificacao"] == auditoria["tipo_verificacao"]
        assert linha["qa_revisao_operacional"] == 3
        assert linha["n_horas_mesma_hora"] in (0, 1)
        assert linha["meteo_cloud_cover"] is None
        assert not any(campo.startswith("alvo_") for campo in linha)
    for hora in dia["previsoes"]:
        assert not any(k.startswith(("alvo_", "erro_")) for k in hora)


@pytest.mark.parametrize("atraso", [timedelta(0), TOLERANCIA])
def test_extremos_inclusivos(caso, atraso):
    instante = EMISSAO + atraso
    dia = executar(caso, instante, instante)
    assert dia["emissao_utc"] == EMISSAO.isoformat()
    assert dia["gerado_em_utc"] == instante.isoformat()


def test_tolerancia_configuravel(caso):
    caso[0]["tolerancia"] = timedelta(seconds=42)
    assert executar(caso)["natureza"] == "operacional"
    caso[0]["tolerancia"] -= SEGUNDO
    with pytest.raises(ValueError, match="tolerância"):
        executar(caso)


@pytest.mark.parametrize("inicio", [
    EMISSAO - SEGUNDO,
    EMISSAO + TOLERANCIA + SEGUNDO,
    EMISSAO.replace(tzinfo=None),
])
def test_inicio_invalido_antes_de_recuperar_o_modelo(caso, inicio):
    with (
        patch.object(gerador, "agora_utc", return_value=inicio),
        patch.object(persistencia, "carregar_rf") as carregar,
        pytest.raises(ValueError),
    ):
        gerador.gerar_previsoes_operacionais(**caso[0])
    carregar.assert_not_called()


@pytest.mark.parametrize("fim", [
    EMISSAO, EMISSAO + TOLERANCIA + SEGUNDO, EMISSAO.replace(tzinfo=None),
])
def test_conclusao_invalida(caso, fim):
    with pytest.raises(ValueError):
        executar(caso, fim=fim)


@pytest.mark.parametrize("valor", [None, 300, -SEGUNDO, timedelta(0), 4 * HORA])
def test_tolerancia_invalida(caso, valor):
    caso[0]["tolerancia"] = valor
    with pytest.raises(ValueError, match="Tolerância"):
        executar(caso)


def test_declaracao_expira_durante_o_calculo(caso):
    caso[0]["idade_maxima"] = EMISSAO - CORTE + SEGUNDO
    with pytest.raises(ValueError, match="expirou"):
        executar(caso)


def test_desativacao_no_instante_da_conclusao(caso):
    caso[0]["ativa"]["desativada_em_utc"] = (EMISSAO + 42 * SEGUNDO).isoformat()
    with pytest.raises(ValueError, match="desativada"):
        executar(caso)


@pytest.mark.parametrize("revisao,alteracao,motivo", [
    (3, {"revisao": 3.0}, "Revisão"),
    (1, {"revisao": True}, "Revisão"),
    (3, {"revisao": 4}, "mudou"),
    (3, {"estado": "suspensa"}, "ativa"),
    (3, {"configuracao_id": "outra"}, "identidade física"),
])
def test_mudanca_durante_o_calculo(caso, monkeypatch, revisao, alteracao, motivo):
    argumentos, rf = caso
    argumentos["ativa"]["revisao"] = revisao

    def alterar_declaracao(entradas):
        argumentos["ativa"].update(alteracao)
        return [0.0] * len(entradas)

    monkeypatch.setattr(rf["modelo"], "predict", alterar_declaracao)
    with pytest.raises(ValueError, match=motivo):
        executar(caso)


def test_declaracao_inalterada_nao_repete_a_selecao_dos_pontos(caso):
    operacional = gerador.operacional
    with patch.object(
        operacional, "pontos_necessarios", wraps=operacional.pontos_necessarios
    ) as selecionar:
        dia = executar(caso)
    selecionar.assert_called_once()
    assert dia["verificacao_operacional"]["revisao_operacional"] == 3


@pytest.mark.parametrize("data,hora_utc,alvo,n", [
    ("2026-12-31", 20, "2027-01-01", 24),
    ("2027-03-27", 20, "2027-03-28", 23),
    ("2027-07-14", 19, "2027-07-15", 24),
    ("2027-10-30", 19, "2027-10-31", 25),
])
def test_calendario_local_e_intervalos_utc(data, hora_utc, alvo, n):
    emissao = datetime.fromisoformat(f"{data}T{hora_utc}:00:00+00:00")
    dados = cenario(emissao, horas=24)
    dia = executar(dados, emissao.astimezone(LISBOA), emissao + SEGUNDO)

    assert dia["data_alvo_local"] == alvo
    assert dia["emissao_utc"] == emissao.isoformat()
    assert dia["corte_sensores_utc"] == (emissao - timedelta(minutes=5)).isoformat()
    horas = dia["previsoes"]
    assert len(horas) == dia["cobertura"]["horas_disponiveis"] == n
    assert dia["total_diario_mWh"] == pytest.approx(n * 3.3)
    meia_noite = datetime.fromisoformat(alvo).replace(tzinfo=LISBOA)
    for i, hora in enumerate(horas):
        inicio = meia_noite.astimezone(UTC) + i * HORA
        assert hora["inicio_hora_alvo_utc"] == inicio.isoformat()
        assert hora["fim_hora_alvo_utc"] == (inicio + HORA).isoformat()
        assert hora["hora_local"] == inicio.astimezone(LISBOA).hour
    assert [h["hora_local"] for h in horas].count(1) == n - 23


@pytest.mark.parametrize("referencia,desvio,aceite", [
    ("treino", -SEGUNDO, False),
    ("treino", timedelta(0), True),
    ("treino", SEGUNDO, True),
    ("emissao", timedelta(0), True),
    ("emissao", SEGUNDO, False),
])
def test_criacao_do_modelo_antes_de_prever(caso, referencia, desvio, aceite):
    _, rf = caso
    treino = datetime.fromisoformat(rf["corte_treino_utc"])
    criado = (treino if referencia == "treino" else EMISSAO) + desvio
    rf["criado_em_utc"] = criado.isoformat()
    modelo = rf["modelo"]
    with patch.object(modelo, "predict", wraps=modelo.predict) as prever:
        if aceite:
            assert executar(caso)["modelo_criado_em_utc"] == criado.isoformat()
            prever.assert_called_once()
        else:
            with pytest.raises(ValueError):
                executar(caso)
            prever.assert_not_called()


@pytest.mark.parametrize("campo,valor", [
    ("criado_em_utc", "2026-12-17T15:00:00"),
    ("corte_treino_utc", (CORTE + SEGUNDO).isoformat()),
    ("features", (MEDIA, "hora_local")),
    ("features", ("hora_local", MEDIA, "meteo_cloud_cover")),
    ("unidade", "Wh"),
    ("formato", "outro"),
])
def test_modelo_incompativel(caso, campo, valor):
    caso[1][campo] = valor
    with pytest.raises(ValueError):
        executar(caso)


@pytest.mark.parametrize("campo,valor", [
    ("qa_tipo_verificacao", "configuracao_operacional"),
    ("meteorologia", True),
    ("imputacao", True),
    ("margem_sensores_minutos", 0),
])
def test_regras_do_treino_incompativeis(caso, campo, valor):
    caso[1]["preparacao"][campo] = valor
    with pytest.raises(ValueError, match="proveniência"):
        executar(caso)


def test_identidade_fisica_divergente_bloqueia_antes_da_previsao(caso):
    argumentos, rf = caso
    argumentos["registo"]["numero_leds"] = 2
    with patch.object(rf["modelo"], "predict") as prever, pytest.raises(ValueError):
        executar(caso)
    prever.assert_not_called()


@pytest.mark.parametrize("campo,valor", [
    ("alvo_energia_mWh", 0),
    ("qa_tipo_verificacao", "confirmacao_retrospetiva"),
    ("corte_sensores_utc", EMISSAO.isoformat()),
    ("limite_intervalo_segundos", 60),
    ("inicio_janela_utc", (EMISSAO - 168 * HORA).isoformat()),
])
def test_entrada_contaminada_recusada_antes_de_prever(caso, campo, valor):
    preparar = gerador.dataset.preparar

    def contaminar(*args, **kwargs):
        lote = preparar(*args, **kwargs)
        lote["linhas"][1][campo] = valor
        return lote

    with (
        patch.object(gerador.dataset, "preparar", side_effect=contaminar),
        patch.object(caso[1]["modelo"], "predict") as prever,
        pytest.raises(ValueError),
    ):
        executar(caso)
    prever.assert_not_called()


def test_rececao_exatamente_no_corte_preserva_hora_e_zero(caso):
    leituras = caso[0]["historicos"]["leituras"]
    for ponto in leituras:
        ponto["corrente_ma"] = 0.0
    leituras[1]["recebido_ts"] = int(CORTE.timestamp())
    dia = executar(caso)
    assert dia["cobertura"]["horas_disponiveis"] == 1
    assert dia["previsoes"][18]["energia_prevista_mWh"] == 0.0
    assert dia["previsoes"][18]["estado"] == "disponivel"
    assert dia["previsoes"][17]["motivo"] == "feature_ausente"
    assert dia["total_diario_mWh"] is None


@pytest.mark.parametrize("rececao", ["tardia", "desconhecida", "antes_da_medicao"])
def test_leitura_excluida_interrompe_a_integracao(caso, rececao):
    # Os dois vizinhos distam 30 s. Juntá-los ocultaria a lacuna.
    ponto = caso[0]["historicos"]["leituras"][1]
    if rececao == "tardia":
        ponto["recebido_ts"] = int(CORTE.timestamp()) + 1
    elif rececao == "desconhecida":
        del ponto["recebido_ts"]
    else:
        ponto["recebido_ts"] = ponto["ts"] - 1
    dia = executar(caso)
    assert dia["verificacao_operacional"]["pontos_verificados"] == 240
    assert dia["cobertura"]["horas_indisponiveis"] == 24
    assert all(h["motivo"] == "feature_ausente" for h in dia["previsoes"])
    assert dia["total_diario_mWh"] is None


def test_blocos_consecutivos_preservam_apoios_e_excluem_o_futuro(caso):
    args, _ = caso
    dados = args["historicos"]
    meio = dados["leituras"][120]["ts"]
    futuro = int(CORTE.timestamp()) + 1
    a = {**dados, "ate": meio - 1, "leituras": dados["leituras"][:120]}
    b = {**dados, "de": meio, "ate": futuro, "leituras": dados["leituras"][120:]}
    b["leituras"].append({
        **dados["leituras"][-1], "ts": futuro, "recebido_ts": futuro,
    })
    args["historicos"] = [b, a]
    original = deepcopy(args)
    dia = executar(caso)
    assert args == original
    assert dia["verificacao_operacional"]["pontos_verificados"] == 241
    assert dia["previsoes"][18]["energia_prevista_mWh"] == pytest.approx(3.3)


@pytest.mark.parametrize("energia,motivo", [
    (-1.0, "previsao_negativa"), (float("nan"), "previsao_nao_finita"),
])
def test_resultado_invalido_mantem_intervalo(caso, energia, motivo):
    with patch.object(caso[1]["modelo"], "predict", return_value=[energia]):
        dia = executar(caso)
    hora = dia["previsoes"][18]
    assert hora["estado"] == "indisponivel"
    assert hora["energia_prevista_mWh"] is None
    assert hora["motivo"] == motivo
    assert dia["total_diario_mWh"] is None


@pytest.mark.parametrize("atraso,natureza", [
    (timedelta(0), "simulacao_local"),
    (SEGUNDO, "reproducao_retrospetiva"),
])
def test_classificacao_local_original(caso, atraso, natureza):
    _, rf = caso
    emissao, linhas = calendario(rf, "2026-12-31")
    with patch.object(gerador, "datetime", wraps=datetime) as relogio:
        relogio.now.return_value = emissao + atraso
        dia = gerador._prever_dia(linhas, rf, emissao)
    assert dia["natureza"] == natureza
    assert "verificacao_operacional" not in dia
    assert "inicio_processamento_utc" not in dia


def test_impossivel_escolher_data_natureza_ou_publicacao(caso):
    for campo, valor in (
        ("data_emissao", "2026-12-06"),
        ("natureza", "operacional"),
        ("publicacao_autorizada", True),
    ):
        with pytest.raises(TypeError):
            gerador.gerar_previsoes_operacionais(**caso[0], **{campo: valor})


def test_conversor_e_transporte_simulado_recusam_o_dia_operacional(caso):
    dia = executar(caso)
    responder = Mock()
    for ficticio in (True, False):
        with pytest.raises(ValueError, match="geração local"):
            converter_previsoes(dia, ficticio=ficticio)
    with pytest.raises(ValueError, match="simulação local"):
        simular_envio(dia, transporte=TransporteSimulado(responder))
    responder.assert_not_called()


def test_semana_completa_a_cada_15_segundos():
    dados = cenario(horas=168)
    dia = executar(dados)
    auditoria = dia["verificacao_operacional"]
    assert auditoria["pontos_verificados"] == 40_321
    assert auditoria["pontos_ativos"] > 0
    assert auditoria["pontos_historicos"] > 0
    assert auditoria["inicio_janela_utc"] == (EMISSAO - 169 * HORA).isoformat()
    assert auditoria["fim_janela_exclusivo_utc"] == (EMISSAO - HORA).isoformat()
    assert dia["cobertura"]["horas_disponiveis"] == 24
    assert dia["total_diario_mWh"] == pytest.approx(24 * 3.3)
    assert dia["publicacao_autorizada"] is False
