"""
Testes automáticos do baseline energético do SmartLight AI.

Utilizam dados sintéticos para verificar exclusivamente as
responsabilidades introduzidas pelo módulo de previsão.

Não realizam aquisições nem dependem de históricos reais.
"""

from copy import deepcopy
from datetime import datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

import pytest

from ai.src.previsao.baseline import prever_baseline


# ============================================================
# Funções auxiliares para construção de dados de teste
# ============================================================


def criar_entradas(
    data_emissao="2026-11-17",
    fuso="Europe/Lisbon",
    janela_dias=7,
):
    """
    Constrói entradas sintéticas com a estrutura da Fase 1.

    O calendário é gerado em UTC a partir das fronteiras
    do dia civil local seguinte.
    """

    zona = ZoneInfo(fuso)
    dia = datetime.fromisoformat(data_emissao).date()

    emissao_local = datetime.combine(
        dia,
        time(20),
        tzinfo=zona,
    )

    emissao = emissao_local.astimezone(timezone.utc)
    corte = emissao - timedelta(minutes=5)

    fim_janela = corte.replace(
        minute=0,
        second=0,
        microsecond=0,
    )

    inicio_janela = fim_janela - timedelta(days=janela_dias)

    dia_alvo = dia + timedelta(days=1)

    inicio_alvo = datetime.combine(
        dia_alvo,
        time.min,
        tzinfo=zona,
    ).astimezone(timezone.utc)

    fim_alvo = datetime.combine(
        dia_alvo + timedelta(days=1),
        time.min,
        tzinfo=zona,
    ).astimezone(timezone.utc)

    linhas = []
    instante = inicio_alvo

    while instante < fim_alvo:
        local = instante.astimezone(zona)

        linhas.append({
            "no_id": "no_teste",
            "divisao": "sala",
            "emissao_utc": emissao.isoformat(),
            "fuso": fuso,
            "data_alvo_local": dia_alvo.isoformat(),
            "inicio_hora_alvo_utc": instante.isoformat(),
            "fim_hora_alvo_utc": (
                instante + timedelta(hours=1)
            ).isoformat(),
            "hora_local": local.hour,
            "janela_dias": janela_dias,
            "inicio_janela_utc": inicio_janela.isoformat(),
            "fim_janela_exclusivo_utc": fim_janela.isoformat(),
            "corte_sensores_utc": corte.isoformat(),
            "margem_sensores_minutos": 5,
            "origem_energia": "estimativa_pwm_potencia_assumida",
            "tensao_assumida_v": None,
            "potencia_referencia_mW": 17.9,
            "limite_intervalo_segundos": 30,
            "qa_configuracao_id": "configuracao_teste_v1",
            "qa_configuracao_sha256": "a" * 64,
            "qa_tipo_verificacao": "confirmacao_retrospetiva",
        })

        instante += timedelta(hours=1)

    return {
        "linhas": linhas,
        "resumos_historicos_janela": [],
        "pontos_verificados": 0,
    }


def adicionar_hora(
    entradas,
    hora_utc,
    energia,
    completa=True,
):
    """
    Adiciona um resumo horário sintético.

    Uma hora parcial conserva o subtotal energético para
    auditoria, mas não disponibiliza energia para previsão.
    """

    referencia = entradas["linhas"][0]

    resumo = {
        "no_id": referencia["no_id"],
        "divisao": referencia["divisao"],
        "hora_utc": hora_utc,
        "hora_completa": completa,
        "segundos_integrados": 3600 if completa else 1800,
        "energia_mWh": energia,
        "energia_horaria_disponivel_mWh": (
            energia if completa else None
        ),
        "origem_energia": referencia["origem_energia"],
        "tensao_assumida_v": referencia["tensao_assumida_v"],
        "potencia_referencia_mW": referencia["potencia_referencia_mW"],
        "limite_intervalo_segundos": 30,
        "emissao_utc": referencia["emissao_utc"],
        "corte_utc": referencia["corte_sensores_utc"],
        "finalidade": "entrada_historica",
    }

    entradas["resumos_historicos_janela"].append(resumo)
    entradas["pontos_verificados"] += 1

    return resumo


def obter_previsao(resultado, hora):
    """Obtém a previsão de uma hora local não repetida."""

    previsoes = [
        linha
        for linha in resultado["previsoes"]
        if linha["hora_local"] == hora
    ]

    assert len(previsoes) == 1

    return previsoes[0]


# ============================================================
# 1. Seleção da referência histórica
# ============================================================


def test_seleciona_ocorrencia_mais_recente_da_mesma_hora():
    entradas = criar_entradas()

    adicionar_hora(
        entradas, "2026-11-12T10:00:00+00:00", 2.0
    )

    adicionar_hora(
        entradas, "2026-11-16T10:00:00+00:00", 8.0
    )

    adicionar_hora(
        entradas, "2026-11-14T10:00:00+00:00", 4.0
    )

    resultado = prever_baseline(entradas)
    previsao = obter_previsao(resultado, 10)

    assert previsao["estado"] == "disponivel"
    assert previsao["energia_prevista_mWh"] == 8.0

    assert (
        previsao["hora_historica_utc"]
        == "2026-11-16T10:00:00+00:00"
    )


def test_nao_utiliza_media_historica():
    entradas = criar_entradas()

    adicionar_hora(
        entradas, "2026-11-15T08:00:00+00:00", 2.0
    )

    adicionar_hora(
        entradas, "2026-11-16T08:00:00+00:00", 10.0
    )

    # A média seria 6 mWh.
    resultado = prever_baseline(entradas)
    previsao = obter_previsao(resultado, 8)

    assert previsao["energia_prevista_mWh"] == 10.0
    assert previsao["energia_prevista_mWh"] != 6.0


def test_nao_utiliza_ultima_hora_global():
    entradas = criar_entradas()

    adicionar_hora(
        entradas, "2026-11-16T08:00:00+00:00", 3.0
    )

    adicionar_hora(
        entradas, "2026-11-17T18:00:00+00:00", 12.0
    )

    resultado = prever_baseline(entradas)

    assert obter_previsao(
        resultado, 8
    )["energia_prevista_mWh"] == 3.0

    assert obter_previsao(
        resultado, 18
    )["energia_prevista_mWh"] == 12.0


def test_resultado_independente_da_ordem_dos_resumos():
    entradas = criar_entradas()

    adicionar_hora(
        entradas, "2026-11-16T09:00:00+00:00", 7.0
    )

    adicionar_hora(
        entradas, "2026-11-13T09:00:00+00:00", 2.0
    )

    primeiro = prever_baseline(entradas)

    entradas["resumos_historicos_janela"].reverse()

    segundo = prever_baseline(entradas)

    assert primeiro == segundo


# ============================================================
# 2. Cobertura energética e disponibilidade
# ============================================================


def test_ignora_hora_parcial():
    entradas = criar_entradas()

    adicionar_hora(
        entradas,
        "2026-11-16T10:00:00+00:00",
        5.0,
        completa=False,
    )

    resultado = prever_baseline(entradas)
    previsao = obter_previsao(resultado, 10)

    assert previsao["estado"] == "indisponivel"
    assert previsao["energia_prevista_mWh"] is None


def test_utiliza_hora_anterior_quando_recente_e_parcial():
    entradas = criar_entradas()

    adicionar_hora(
        entradas, "2026-11-15T10:00:00+00:00", 4.0
    )

    adicionar_hora(
        entradas,
        "2026-11-16T10:00:00+00:00",
        8.0,
        completa=False,
    )

    resultado = prever_baseline(entradas)
    previsao = obter_previsao(resultado, 10)

    assert previsao["energia_prevista_mWh"] == 4.0


def test_preserva_energia_zero():
    entradas = criar_entradas()

    adicionar_hora(
        entradas, "2026-11-16T12:00:00+00:00", 0.0
    )

    resultado = prever_baseline(entradas)
    previsao = obter_previsao(resultado, 12)

    assert previsao["estado"] == "disponivel"
    assert previsao["energia_prevista_mWh"] == 0.0
    assert previsao["motivo"] is None


def test_energia_ausente_nao_e_convertida_em_zero():
    entradas = criar_entradas()

    adicionar_hora(
        entradas, "2026-11-16T12:00:00+00:00", None
    )

    resultado = prever_baseline(entradas)
    previsao = obter_previsao(resultado, 12)

    assert previsao["estado"] == "indisponivel"
    assert previsao["energia_prevista_mWh"] is None


def test_sem_historico_preserva_indisponibilidade():
    entradas = criar_entradas()

    resultado = prever_baseline(entradas)

    assert len(resultado["previsoes"]) == 24

    for previsao in resultado["previsoes"]:
        assert previsao["estado"] == "indisponivel"
        assert previsao["energia_prevista_mWh"] is None
        assert previsao["hora_historica_utc"] is None

        assert (
            previsao["motivo"]
            == "sem_referencia_historica_elegivel"
        )

    assert resultado["total_diario_mWh"] is None


@pytest.mark.parametrize(
    "energia",
    [-1.0, float("nan"), float("inf"), True, "5.0"],
)
def test_rejeita_energia_invalida(energia):
    entradas = criar_entradas()

    adicionar_hora(
        entradas, "2026-11-16T09:00:00+00:00", energia
    )

    with pytest.raises(ValueError):
        prever_baseline(entradas)


def test_rejeita_hora_completa_com_integracao_inconsistente():
    entradas = criar_entradas()

    resumo = adicionar_hora(
        entradas, "2026-11-16T09:00:00+00:00", 5.0
    )

    resumo["segundos_integrados"] = 3599

    with pytest.raises(ValueError):
        prever_baseline(entradas)


# ============================================================
# 3. Janela histórica e corte de disponibilidade
# ============================================================


def test_exclui_hora_anterior_a_janela():
    entradas = criar_entradas()

    adicionar_hora(
        entradas, "2026-11-10T18:00:00+00:00", 5.0
    )

    resultado = prever_baseline(entradas)

    assert obter_previsao(
        resultado, 18
    )["estado"] == "indisponivel"


def test_inclui_inicio_exato_da_janela():
    entradas = criar_entradas()

    adicionar_hora(
        entradas, "2026-11-10T19:00:00+00:00", 5.0
    )

    resultado = prever_baseline(entradas)

    assert obter_previsao(
        resultado, 19
    )["energia_prevista_mWh"] == 5.0


def test_exclui_fim_exclusivo_da_janela():
    entradas = criar_entradas()

    adicionar_hora(
        entradas, "2026-11-17T19:00:00+00:00", 6.0
    )

    resultado = prever_baseline(entradas)

    assert obter_previsao(
        resultado, 19
    )["estado"] == "indisponivel"


def test_exclui_hora_futura():
    entradas = criar_entradas()

    adicionar_hora(
        entradas, "2026-11-18T10:00:00+00:00", 9.0
    )

    resultado = prever_baseline(entradas)

    assert obter_previsao(
        resultado, 10
    )["estado"] == "indisponivel"


def test_respeita_janela_configuravel():
    entradas = criar_entradas(janela_dias=2)

    adicionar_hora(
        entradas, "2026-11-14T10:00:00+00:00", 4.0
    )

    adicionar_hora(
        entradas, "2026-11-16T11:00:00+00:00", 7.0
    )

    resultado = prever_baseline(entradas)

    assert obter_previsao(
        resultado, 10
    )["estado"] == "indisponivel"

    assert obter_previsao(
        resultado, 11
    )["energia_prevista_mWh"] == 7.0


def test_rejeita_resumo_com_corte_incompativel():
    entradas = criar_entradas()

    resumo = adicionar_hora(
        entradas, "2026-11-16T10:00:00+00:00", 5.0
    )

    resumo["corte_utc"] = "2026-11-17T20:05:00+00:00"

    with pytest.raises(ValueError):
        prever_baseline(entradas)


def test_rejeita_disponibilidade_desconhecida():
    entradas = criar_entradas()

    resumo = adicionar_hora(
        entradas, "2026-11-16T10:00:00+00:00", 5.0
    )

    del resumo["corte_utc"]

    with pytest.raises(ValueError):
        prever_baseline(entradas)


# ============================================================
# 4. Preservação dos dados e rastreabilidade
# ============================================================


def test_nao_modifica_entradas_originais():
    entradas = criar_entradas()

    adicionar_hora(
        entradas, "2026-11-16T10:00:00+00:00", 6.0
    )

    copia = deepcopy(entradas)

    prever_baseline(entradas)

    assert entradas == copia


def test_preserva_identificacao_da_previsao():
    entradas = criar_entradas()

    adicionar_hora(
        entradas, "2026-11-16T10:00:00+00:00", 6.0
    )

    resultado = prever_baseline(entradas)
    previsao = obter_previsao(resultado, 10)

    assert previsao["no_id"] == "no_teste"
    assert previsao["divisao"] == "sala"
    assert previsao["potencia_referencia_mW"] == 17.9
    assert previsao["qa_configuracao_id"] == "configuracao_teste_v1"
    assert previsao["indice_fonte_historica"] == 0

    assert (
        previsao["hora_historica_utc"]
        == "2026-11-16T10:00:00+00:00"
    )


def test_rejeita_entradas_com_alvos_futuros():
    entradas = criar_entradas()

    entradas["linhas"][0]["alvo_energia_mWh"] = 12.0

    with pytest.raises(ValueError):
        prever_baseline(entradas)


def test_rejeita_ausencia_de_verificacao_historica():
    entradas = criar_entradas()

    del entradas["pontos_verificados"]

    with pytest.raises(ValueError):
        prever_baseline(entradas)


# ============================================================
# 5. Combinação de históricos independentes
# ============================================================


def test_combina_historicos_independentes():
    original = criar_entradas()
    adicional = criar_entradas()

    adicionar_hora(
        original, "2026-11-10T19:00:00+00:00", 7.0
    )

    adicionar_hora(
        adicional, "2026-11-17T10:00:00+00:00", 3.0
    )

    copia_original = deepcopy(original)
    copia_adicional = deepcopy(adicional)

    resultado = prever_baseline(original, adicional)

    assert resultado["cobertura"]["horas_disponiveis"] == 2

    assert obter_previsao(
        resultado, 19
    )["indice_fonte_historica"] == 0

    assert obter_previsao(
        resultado, 10
    )["indice_fonte_historica"] == 1

    assert original == copia_original
    assert adicional == copia_adicional


def test_seleciona_referencia_mais_recente_entre_fontes():
    original = criar_entradas()
    adicional = criar_entradas()

    adicionar_hora(
        original, "2026-11-12T10:00:00+00:00", 2.0
    )

    adicionar_hora(
        adicional, "2026-11-17T10:00:00+00:00", 8.0
    )

    resultado = prever_baseline(original, adicional)
    previsao = obter_previsao(resultado, 10)

    assert previsao["energia_prevista_mWh"] == 8.0
    assert previsao["indice_fonte_historica"] == 1


def test_nao_combina_duas_horas_parciais():
    original = criar_entradas()
    adicional = criar_entradas()

    adicionar_hora(
        original,
        "2026-11-15T10:00:00+00:00",
        2.0,
        completa=False,
    )

    adicionar_hora(
        adicional,
        "2026-11-16T10:00:00+00:00",
        3.0,
        completa=False,
    )

    resultado = prever_baseline(original, adicional)

    assert obter_previsao(
        resultado, 10
    )["estado"] == "indisponivel"


def test_rejeita_horas_sobrepostas():
    original = criar_entradas()
    adicional = criar_entradas()

    adicionar_hora(
        original, "2026-11-16T10:00:00+00:00", 5.0
    )

    adicionar_hora(
        adicional, "2026-11-16T10:00:00+00:00", 5.0
    )

    with pytest.raises(ValueError):
        prever_baseline(original, adicional)


@pytest.mark.parametrize(
    "campo, valor",
    [
        ("no_id", "outro_no"),
        ("divisao", "quarto"),
        ("origem_energia", "corrente_medida_tensao_assumida"),
        ("potencia_referencia_mW", 18.5),
        ("tensao_assumida_v", 3.3),
        ("qa_configuracao_id", "outra_configuracao"),
        ("qa_configuracao_sha256", "b" * 64),
        ("limite_intervalo_segundos", 60),
        ("fuso", "Europe/Zurich"),
        ("janela_dias", 5),
    ],
)
def test_rejeita_fontes_incompativeis(campo, valor):
    original = criar_entradas()
    adicional = criar_entradas()

    for linha in adicional["linhas"]:
        linha[campo] = valor

    with pytest.raises(ValueError):
        prever_baseline(original, adicional)


@pytest.mark.parametrize(
    "campo, valor",
    [
        ("no_id", "outro_no"),
        ("divisao", "quarto"),
        ("potencia_referencia_mW", 18.5),
        ("origem_energia", "corrente_medida_tensao_assumida"),
        ("finalidade", "alvo_futuro"),
    ],
)
def test_rejeita_resumo_incompativel(campo, valor):
    entradas = criar_entradas()

    resumo = adicionar_hora(
        entradas, "2026-11-16T10:00:00+00:00", 5.0
    )

    resumo[campo] = valor

    with pytest.raises(ValueError):
        prever_baseline(entradas)


# ============================================================
# 6. Fusos horários e mudanças de hora legal
# ============================================================


def test_dia_normal_possui_24_intervalos():
    entradas = criar_entradas()

    resultado = prever_baseline(entradas)

    assert len(resultado["previsoes"]) == 24


def test_primavera_preserva_dia_de_23_horas():
    # Em Lisboa, a mudança ocorre em 29 de março de 2026.
    entradas = criar_entradas("2026-03-28")

    resultado = prever_baseline(entradas)

    horas = [
        linha["hora_local"]
        for linha in resultado["previsoes"]
    ]

    assert len(horas) == 23
    assert 1 not in horas
    assert resultado["cobertura"]["horas_previstas"] == 23


def test_outono_preserva_dia_de_25_horas():
    # Em Lisboa, a mudança ocorre em 25 de outubro de 2026.
    entradas = criar_entradas("2026-10-24")

    resultado = prever_baseline(entradas)

    horas = [
        linha["hora_local"]
        for linha in resultado["previsoes"]
    ]

    assert len(horas) == 25
    assert horas.count(1) == 2
    assert resultado["cobertura"]["horas_previstas"] == 25


def test_horas_repetidas_reutilizam_mesma_referencia():
    entradas = criar_entradas("2026-10-24")

    # Durante o horário de verão, 00h UTC corresponde a 01h local.
    adicionar_hora(
        entradas, "2026-10-23T00:00:00+00:00", 6.0
    )

    resultado = prever_baseline(entradas)

    repetidas = [
        linha
        for linha in resultado["previsoes"]
        if linha["hora_local"] == 1
    ]

    assert len(repetidas) == 2

    assert repetidas[0]["energia_prevista_mWh"] == 6.0
    assert repetidas[1]["energia_prevista_mWh"] == 6.0

    assert (
        repetidas[0]["inicio_hora_alvo_utc"]
        != repetidas[1]["inicio_hora_alvo_utc"]
    )

    assert (
        repetidas[0]["hora_historica_utc"]
        == repetidas[1]["hora_historica_utc"]
    )


def test_escolhe_mais_recente_entre_horas_historicas_repetidas():
    entradas = criar_entradas("2026-10-26")

    # As duas horas UTC correspondem à mesma hora local.
    adicionar_hora(
        entradas, "2026-10-25T00:00:00+00:00", 3.0
    )

    adicionar_hora(
        entradas, "2026-10-25T01:00:00+00:00", 7.0
    )

    resultado = prever_baseline(entradas)
    previsao = obter_previsao(resultado, 1)

    assert previsao["energia_prevista_mWh"] == 7.0

    assert (
        previsao["hora_historica_utc"]
        == "2026-10-25T01:00:00+00:00"
    )


def test_respeita_fuso_horario_da_instalacao():
    entradas = criar_entradas(
        data_emissao="2026-11-17",
        fuso="Europe/Zurich",
    )

    # Em novembro, 09h UTC corresponde a 10h em Zurique.
    adicionar_hora(
        entradas, "2026-11-16T09:00:00+00:00", 4.5
    )

    resultado = prever_baseline(entradas)

    assert obter_previsao(
        resultado, 10
    )["energia_prevista_mWh"] == 4.5

    assert obter_previsao(
        resultado, 9
    )["estado"] == "indisponivel"


# ============================================================
# 7. Cobertura da previsão e total diário
# ============================================================


def test_total_diario_apenas_com_todas_as_horas():
    entradas = criar_entradas()

    for hora in range(24):
        adicionar_hora(
            entradas,
            f"2026-11-16T{hora:02d}:00:00+00:00",
            2.0,
        )

    resultado = prever_baseline(entradas)

    assert resultado["total_diario_mWh"] == 48.0
    assert resultado["cobertura"]["horas_disponiveis"] == 24
    assert resultado["cobertura"]["horas_indisponiveis"] == 0
    assert resultado["cobertura"]["proporcao"] == 1.0


def test_nao_apresenta_total_diario_parcial():
    entradas = criar_entradas()

    for hora in range(23):
        adicionar_hora(
            entradas,
            f"2026-11-16T{hora:02d}:00:00+00:00",
            2.0,
        )

    resultado = prever_baseline(entradas)

    assert resultado["total_diario_mWh"] is None
    assert resultado["cobertura"]["horas_disponiveis"] == 23
    assert resultado["cobertura"]["horas_indisponiveis"] == 1

    assert resultado["cobertura"]["proporcao"] == pytest.approx(
        23 / 24
    )


def test_total_diario_zero_e_valido():
    entradas = criar_entradas()

    for hora in range(24):
        adicionar_hora(
            entradas,
            f"2026-11-16T{hora:02d}:00:00+00:00",
            0.0,
        )

    resultado = prever_baseline(entradas)

    assert resultado["total_diario_mWh"] == 0.0
    assert resultado["cobertura"]["proporcao"] == 1.0


# ============================================================
# 8. Integridade do calendário e dos dados de entrada
# ============================================================


def test_rejeita_calendario_incompleto():
    entradas = criar_entradas()

    entradas["linhas"].pop()

    with pytest.raises(ValueError):
        prever_baseline(entradas)


def test_rejeita_intervalo_alvo_duplicado():
    entradas = criar_entradas()

    entradas["linhas"][1] = deepcopy(
        entradas["linhas"][0]
    )

    with pytest.raises(ValueError):
        prever_baseline(entradas)


def test_rejeita_hora_local_incompativel():
    entradas = criar_entradas()

    entradas["linhas"][0]["hora_local"] = 15

    with pytest.raises(ValueError):
        prever_baseline(entradas)


def test_rejeita_ausencia_de_resumos():
    entradas = criar_entradas()

    del entradas["resumos_historicos_janela"]

    with pytest.raises(ValueError):
        prever_baseline(entradas)


def test_rejeita_entradas_vazias():
    entradas = criar_entradas()

    entradas["linhas"] = []

    with pytest.raises(ValueError):
        prever_baseline(entradas)