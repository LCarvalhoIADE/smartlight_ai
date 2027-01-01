"""Verificação operacional com históricos e declarações inteiramente fictícios."""

from copy import deepcopy
from datetime import datetime, timedelta, timezone

import pytest

from ai.src.preparar_alvo_energia import ORIGEM_CORRENTE, ORIGEM_PWM
from ai.src.previsao import persistencia
from ai.src.verificar_configuracao_historica import validar_configuracao
from ai.src.verificar_configuracao_operacional import verificar_configuracao_operacional
from ai.tests.test_previsao.test_gerar_previsoes import bloco


EMISSAO = datetime(2026, 12, 30, 20, tzinfo=timezone.utc)
CORTE = EMISSAO - timedelta(minutes=5)
FIM = EMISSAO - timedelta(hours=1)
INICIO = FIM - timedelta(hours=168)
TRANSICAO = datetime(2026, 12, 27, tzinfo=timezone.utc)
SEGUNDO = timedelta(seconds=1)


def historico(*instantes):
    segundos = [int(t.timestamp()) for t in instantes]
    dados = bloco(min(segundos), max(segundos), segundos)
    dados["no"]["sensor_luz"] = "lux"
    return dados


@pytest.fixture
def caso():
    registo = {
        "configuracao_id": "no1_sala_bh1750_ld2410c_ina219_v1",
        "no_id": "no1",
        "divisao": "sala",
        "inicio_utc": INICIO.isoformat(),
        "confirmado_ate_utc": (TRANSICAO - SEGUNDO).isoformat(),
        "sensor_luz": "lux",
        "unidade_luz_raw": "lx",
        "sensor_presenca": "Sensor de teste",
        "numero_leds": 1,
        "resistencia_ohm": 220,
        "ligacoes": "Circuito fictício",
        "origem_energia": ORIGEM_CORRENTE,
        "tensao_assumida_v": 3.3,
        "potencia_referencia_mW": None,
        "fonte_confirmacao": "Ensaio sintético",
    }
    assinatura = validar_configuracao(registo, "no1", "sala")[2]
    contexto = persistencia._perfil(assinatura)["contexto"]
    ativa = {
        "configuracao_id": registo["configuracao_id"],
        "configuracao_sha256": assinatura,
        "no_id": "no1",
        "divisao": "sala",
        "fuso": "Europe/Lisbon",
        "estado": "ativa",
        "revisao": 3,
        "ativa_desde_utc": TRANSICAO.isoformat(),
        "ultima_verificacao_utc": CORTE.isoformat(),
        "responsavel_confirmacao": "Responsável fictício",
    }
    return {
        "historico": historico(INICIO, TRANSICAO - SEGUNDO, TRANSICAO, FIM - SEGUNDO),
        "registo": registo,
        "ativa": ativa,
        "contexto_modelo": contexto,
        "emissao_utc": EMISSAO,
        "idade_maxima": timedelta(hours=1),
    }


def test_continuidade_a_meia_noite_e_auditoria_separada(caso, monkeypatch):
    def proibido(*args, **kwargs):
        pytest.fail("A verificação física não deve usar o estimador nem o artefacto.")

    monkeypatch.setattr(persistencia, "_caminho", proibido)
    monkeypatch.setattr(persistencia.joblib, "load", proibido)
    monkeypatch.setattr(persistencia.RandomForestRegressor, "fit", proibido)
    monkeypatch.setattr(persistencia.RandomForestRegressor, "predict", proibido)

    original = deepcopy(caso)
    resultado = verificar_configuracao_operacional(**caso)

    assert caso == original
    assert resultado["tipo_verificacao"] == "configuracao_operacional"
    assert resultado["configuracao_id"] == caso["registo"]["configuracao_id"]
    assert resultado["revisao_operacional"] == 3
    assert resultado["emissao_utc"] == EMISSAO.isoformat()
    assert resultado["corte_sensores_utc"] == CORTE.isoformat()
    assert resultado["inicio_janela_utc"] == INICIO.isoformat()
    assert resultado["fim_janela_exclusivo_utc"] == FIM.isoformat()
    assert resultado["pontos_verificados"] == 4
    assert resultado["pontos_historicos"] == 2
    assert resultado["pontos_ativos"] == 2
    assert resultado["autoriza_publicacao"] is False
    assert "qa_tipo_verificacao" not in resultado
    assert "leituras" not in resultado
    regras = persistencia._formato()["preparacao"]
    assert regras["qa_tipo_verificacao"] == "confirmacao_retrospetiva"


def test_ativa_cobre_todos_os_pontos_sem_prolongar_registo_antigo(caso):
    caso["registo"].update(
        inicio_utc="2026-11-01T00:00:00Z",
        confirmado_ate_utc="2026-12-15T23:59:59Z",
    )
    caso["ativa"]["ativa_desde_utc"] = INICIO.isoformat()
    original = deepcopy(caso)
    resultado = verificar_configuracao_operacional(**caso)
    assert resultado["pontos_historicos"] == 0
    assert resultado["pontos_ativos"] == 4
    assert caso == original


def test_sobreposicao_compativel_sem_dupla_contagem(caso):
    caso["registo"]["confirmado_ate_utc"] = CORTE.isoformat()
    resultado = verificar_configuracao_operacional(**caso)
    assert resultado["pontos_historicos"] == resultado["pontos_ativos"] == 2
    assert resultado["pontos_verificados"] == 4


def test_um_segundo_sem_confirmacao_mesmo_sem_leitura_nesse_segundo(caso):
    caso["historico"] = historico(INICIO, TRANSICAO + SEGUNDO)
    caso["ativa"]["ativa_desde_utc"] = (TRANSICAO + SEGUNDO).isoformat()
    original = deepcopy(caso)
    with pytest.raises(ValueError, match="continuidade"):
        verificar_configuracao_operacional(**caso)
    assert caso == original


def test_inicio_fracionario_nao_cobre_o_segundo_anterior(caso):
    caso["ativa"]["ativa_desde_utc"] = "2026-12-27T00:00:00.001Z"
    with pytest.raises(ValueError, match="continuidade"):
        verificar_configuracao_operacional(**caso)


@pytest.mark.parametrize("estado", ["suspensa", "encerrada", "desconhecida"])
def test_estado_nao_ativo(caso, estado):
    caso["ativa"]["estado"] = estado
    with pytest.raises(ValueError, match="ativa"):
        verificar_configuracao_operacional(**caso)


@pytest.mark.parametrize("revisao", [True, 0, -1, 1.5, "v1"])
def test_revisao_exige_inteiro_positivo(caso, revisao):
    caso["ativa"]["revisao"] = revisao
    with pytest.raises(ValueError, match="Revisão"):
        verificar_configuracao_operacional(**caso)


def test_falta_responsavel(caso):
    del caso["ativa"]["responsavel_confirmacao"]
    with pytest.raises(ValueError, match="responsável"):
        verificar_configuracao_operacional(**caso)


def test_firmware_exige_reavaliacao_mesmo_com_a_mesma_assinatura(caso):
    caso["ativa"]["reavaliacao_firmware_pendente"] = True
    with pytest.raises(ValueError, match="firmware"):
        verificar_configuracao_operacional(**caso)


@pytest.mark.parametrize("idade", [timedelta(0), -SEGUNDO, None, True, 3600])
def test_idade_maxima_invalida(caso, idade):
    caso["idade_maxima"] = idade
    with pytest.raises(ValueError, match="idade máxima"):
        verificar_configuracao_operacional(**caso)


def test_idade_maxima_obrigatoria(caso):
    del caso["idade_maxima"]
    with pytest.raises(TypeError):
        verificar_configuracao_operacional(**caso)


def test_validade_inclusiva_medida_na_emissao(caso):
    limite = EMISSAO - caso["idade_maxima"]
    caso["ativa"]["ultima_verificacao_utc"] = limite.isoformat()
    verificar_configuracao_operacional(**caso)
    caso["idade_maxima"] -= SEGUNDO
    with pytest.raises(ValueError, match="expirou"):
        verificar_configuracao_operacional(**caso)


@pytest.mark.parametrize("campo,instante", [
    ("ativa_desde_utc", EMISSAO + SEGUNDO),
    ("ultima_verificacao_utc", TRANSICAO - SEGUNDO),
    ("ultima_verificacao_utc", EMISSAO + SEGUNDO),
    ("desativada_em_utc", TRANSICAO - SEGUNDO),
    ("desativada_em_utc", EMISSAO),
])
def test_vigencia_incompativel(caso, campo, instante):
    caso["ativa"][campo] = instante.isoformat()
    with pytest.raises(ValueError):
        verificar_configuracao_operacional(**caso)


def test_desativacao_agendada_depois_da_emissao(caso):
    caso["ativa"]["desativada_em_utc"] = (EMISSAO + SEGUNDO).isoformat()
    caso["ativa"]["ultima_verificacao_utc"] = EMISSAO.isoformat()
    verificar_configuracao_operacional(**caso)


@pytest.mark.parametrize("campo", [
    "ativa_desde_utc", "ultima_verificacao_utc", "desativada_em_utc",
])
def test_recusa_datas_da_declaracao_sem_fuso(caso, campo):
    caso["ativa"][campo] = "2026-12-30T19:55:00"
    with pytest.raises(ValueError, match="fuso"):
        verificar_configuracao_operacional(**caso)


@pytest.mark.parametrize("valor", [
    EMISSAO.replace(tzinfo=None), EMISSAO - SEGUNDO, EMISSAO + SEGUNDO,
])
def test_emissao_sem_fuso_ou_fora_das_20h(caso, valor):
    caso["emissao_utc"] = valor
    with pytest.raises(ValueError):
        verificar_configuracao_operacional(**caso)


@pytest.mark.parametrize("campo,instante", [
    ("inicio_utc", TRANSICAO),
    ("confirmado_ate_utc", EMISSAO + SEGUNDO),
])
def test_periodo_historico_invertido_ou_posterior(caso, campo, instante):
    caso["registo"][campo] = instante.isoformat()
    with pytest.raises(ValueError):
        verificar_configuracao_operacional(**caso)


@pytest.mark.parametrize("campo,valor", [
    ("configuracao_id", "outra"),
    ("configuracao_sha256", "0" * 64),
    ("no_id", "no2"),
    ("divisao", "quarto"),
    ("fuso", "Europe/Zurich"),
    ("sensor_luz", "digital"),
    ("responsavel_confirmacao", "  "),
    ("resistencia_ohm", 330),
])
def test_declaracao_divergente_ou_incompleta(caso, campo, valor):
    caso["ativa"][campo] = valor
    with pytest.raises(ValueError):
        verificar_configuracao_operacional(**caso)


@pytest.mark.parametrize("campo,valor", [
    ("qa_configuracao_sha256", "0" * 64),
    ("qa_configuracao_id", "outra"),
    ("limite_intervalo_segundos", 31),
    ("tensao_assumida_v", 5),
    ("potencia_referencia_mW", 18.5),
    ("origem_energia", ORIGEM_PWM),
])
def test_contexto_do_modelo_incompativel(caso, campo, valor):
    caso["contexto_modelo"][campo] = valor
    with pytest.raises(ValueError, match="Contexto"):
        verificar_configuracao_operacional(**caso)


def test_troca_fisica_invalida_o_vinculo_ao_modelo(caso):
    registo = caso["registo"]
    registo["resistencia_ohm"] = 330
    caso["ativa"]["configuracao_sha256"] = validar_configuracao(
        registo, "no1", "sala"
    )[2]
    with pytest.raises(ValueError, match="Contexto"):
        verificar_configuracao_operacional(**caso)


def test_outra_tensao_mesmo_com_as_tres_fontes_de_acordo(caso):
    registo = caso["registo"]
    registo["tensao_assumida_v"] = 5
    assinatura = validar_configuracao(registo, "no1", "sala")[2]
    caso["ativa"]["configuracao_sha256"] = assinatura
    caso["contexto_modelo"].update(
        tensao_assumida_v=5, qa_configuracao_sha256=assinatura,
    )
    with pytest.raises(ValueError, match="no1 original"):
        verificar_configuracao_operacional(**caso)


@pytest.mark.parametrize("campo,valor", [
    ("no_id", "no5"), ("fuso", "UTC"), ("sensor_luz", "analogico"),
])
def test_metadados_do_historico_incompativeis(caso, campo, valor):
    caso["historico"]["no"][campo] = valor
    with pytest.raises(ValueError):
        verificar_configuracao_operacional(**caso)


def test_sensor_opcional_quando_omitido_no_historico(caso):
    del caso["historico"]["no"]["sensor_luz"]
    verificar_configuracao_operacional(**caso)


@pytest.mark.parametrize("fonte", ["registo", "ativa", "historico", "leitura"])
def test_exclui_consumo_agregado_mesmo_no_registo_da_sala(caso, fonte):
    dados = caso["historico"]["leituras"][0] if fonte == "leitura" else caso[fonte]
    dados["ambito_eletrico"] = {"tipo": "total_circuitos"}
    with pytest.raises(ValueError, match="agregado"):
        verificar_configuracao_operacional(**caso)


def test_apoio_anterior_exige_cobertura_no_limite_de_30_segundos(caso):
    caso["historico"] = historico(INICIO - 20 * SEGUNDO, INICIO + 10 * SEGUNDO)
    with pytest.raises(ValueError, match="anteriores"):
        verificar_configuracao_operacional(**caso)

    caso["registo"]["inicio_utc"] = (INICIO - 20 * SEGUNDO).isoformat()
    assert verificar_configuracao_operacional(**caso)["pontos_historicos"] == 2


def test_intervalo_superior_ao_limite_dispensa_o_apoio_exterior(caso):
    caso["historico"] = historico(INICIO - 21 * SEGUNDO, INICIO + 10 * SEGUNDO)
    assert verificar_configuracao_operacional(**caso)["pontos_verificados"] == 1


def test_apoio_exterior_recebido_depois_do_corte(caso):
    caso["historico"] = historico(INICIO - SEGUNDO, INICIO + SEGUNDO)
    caso["historico"]["leituras"][0]["recebido_ts"] = int(CORTE.timestamp()) + 1
    assert verificar_configuracao_operacional(**caso)["pontos_verificados"] == 1


def test_exclusao_intermedia_impede_reunir_segmentos(caso):
    caso["historico"] = historico(INICIO - SEGUNDO, INICIO, INICIO + SEGUNDO)
    del caso["historico"]["leituras"][1]["recebido_ts"]
    assert verificar_configuracao_operacional(**caso)["pontos_verificados"] == 1


def test_apoio_final_e_corte_de_rececao_inclusivo(caso):
    caso["historico"] = historico(FIM - SEGUNDO, FIM + SEGUNDO)
    apoio = caso["historico"]["leituras"][1]
    apoio["recebido_ts"] = int(CORTE.timestamp())
    assert verificar_configuracao_operacional(**caso)["pontos_ativos"] == 2
    apoio["recebido_ts"] += 1
    assert verificar_configuracao_operacional(**caso)["pontos_ativos"] == 1


def test_fim_exclusivo_sem_intervalo_interior(caso):
    caso["historico"] = historico(FIM, FIM + SEGUNDO)
    with pytest.raises(ValueError, match="elegíveis"):
        verificar_configuracao_operacional(**caso)


def test_sem_pontos_disponiveis_na_divisao(caso):
    for leitura in caso["historico"]["leituras"]:
        leitura["recebido_ts"] = int(CORTE.timestamp()) + 1
    outra = caso["historico"]["leituras"][0]
    outra.update(divisao="quarto", recebido_ts=outra["ts"])
    with pytest.raises(ValueError, match="elegíveis"):
        verificar_configuracao_operacional(**caso)


@pytest.mark.parametrize("dia,hora_utc", [("2027-03-28", 19), ("2027-10-31", 20)])
def test_janela_de_168_horas_utc_na_mudanca_de_hora(caso, dia, hora_utc):
    emissao = datetime.fromisoformat(f"{dia}T{hora_utc}:00:00+00:00")
    fim = emissao - timedelta(hours=1)
    inicio = fim - timedelta(hours=168)
    caso["emissao_utc"] = emissao.isoformat()
    caso["historico"] = historico(inicio, fim - SEGUNDO)
    caso["ativa"]["ativa_desde_utc"] = inicio.isoformat()
    caso["ativa"]["ultima_verificacao_utc"] = emissao.isoformat()

    resultado = verificar_configuracao_operacional(**caso)
    assert resultado["inicio_janela_utc"] == inicio.isoformat()
    assert resultado["fim_janela_exclusivo_utc"] == fim.isoformat()
    assert resultado["corte_sensores_utc"] == (
        emissao - timedelta(minutes=5)
    ).isoformat()
    assert resultado["pontos_ativos"] == 2
