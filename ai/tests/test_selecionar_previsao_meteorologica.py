"""Testes com aquisições fictícias, sem rede e sem dados reais."""

from copy import deepcopy
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import pytest

from ai.src.adquirir_previsao_meteorologica import adquirir
from ai.src.preparar_meteorologia import UNIDADES
from ai.src.selecionar_previsao_meteorologica import selecionar


@pytest.fixture
def historico():
    """Metadados fictícios para uma instalação de teste."""
    return {
        "no": {
            "no_id": "no_teste",
            "latitude": 40.0,
            "longitude": -8.0,
            "fuso": "Europe/Lisbon",
        }
    }


@pytest.fixture
def emissao():
    """Emissão de teste às 20h UTC, também 20h locais nesta data."""
    return datetime(2026, 11, 16, 20, tzinfo=timezone.utc)


def resposta_ficticia(parametros):
    """Simula as variáveis horárias devolvidas pela Open-Meteo."""
    inicio = datetime.fromisoformat(parametros["start_hour"])
    fim = datetime.fromisoformat(parametros["end_hour"])
    quantidade = int((fim - inicio).total_seconds() / 3600) + 1

    horas = {
        "time": [
            (inicio + timedelta(hours=i)).isoformat(timespec="minutes")
            for i in range(quantidade)
        ]
    }

    for campo in UNIDADES:
        horas[campo] = [0] * quantidade

    return {
        "timezone": "GMT",
        "utc_offset_seconds": 0,
        "hourly_units": {"time": "iso8601", **UNIDADES},
        "hourly": horas,
    }


def criar_aquisicao(historico, disponivel):
    """
    Reutiliza o produtor de envelopes para verificar compatibilidade.

    O transporte e o relógio são fictícios: não há pedidos à Internet.
    """
    momentos = iter([
        disponivel - timedelta(seconds=1),
        disponivel,
    ])

    return adquirir(
        historico,
        "no_teste",
        consultar=resposta_ficticia,
        relogio=lambda: next(momentos),
    )


def executar_selecao(documentos, historico, emissao, **opcoes):
    """Encurta as chamadas sem alterar o comportamento do seletor."""
    return selecionar(
        documentos,
        historico,
        "no_teste",
        emissao,
        **opcoes,
    )


@pytest.mark.parametrize(
    "hora,minuto,segundo,aceite",
    [
        (8, 0, 0, True),
        (7, 59, 59, False),
        (19, 55, 0, True),
        (19, 55, 1, False),
        (20, 0, 0, False),
        (20, 58, 0, False),
    ],
)
def test_fronteiras_temporais(
    historico,
    emissao,
    hora,
    minuto,
    segundo,
    aceite,
):
    """Confirma os limites inclusivos e a rejeição de chegadas tardias."""
    disponivel = emissao.replace(
        hour=hora,
        minute=minuto,
        second=segundo,
    )
    documento = criar_aquisicao(historico, disponivel)

    resultado = executar_selecao([documento], historico, emissao)

    assert (resultado["selecionada"] is not None) is aceite
    assert resultado["elegiveis"] == int(aceite)


def test_escolhe_mais_recente_sem_alterar_entrada(historico, emissao):
    antiga = criar_aquisicao(historico, emissao.replace(hour=10))
    recente = criar_aquisicao(
        historico,
        emissao.replace(hour=19, minute=50),
    )
    tardia = criar_aquisicao(
        historico,
        emissao.replace(hour=20, minute=58),
    )

    documentos = [recente, tardia, antiga]
    original = deepcopy(documentos)
    original_historico = deepcopy(historico)

    resultado = executar_selecao(documentos, historico, emissao)

    assert resultado["indice_selecionado"] == 0
    assert resultado["elegiveis"] == 2
    assert len(resultado["rejeitadas"]) == 1
    assert documentos == original
    assert historico == original_historico

    # A seleção é uma cópia independente da entrada.
    resultado["selecionada"]["no"]["latitude"] = 0
    assert documentos == original


def test_empate_mantem_primeiro(historico, emissao):
    documento = criar_aquisicao(historico, emissao.replace(hour=19))

    resultado = executar_selecao(
        [documento, deepcopy(documento)],
        historico,
        emissao,
    )

    assert resultado["elegiveis"] == 2
    assert resultado["indice_selecionado"] == 0


def test_lista_vazia_devolve_indisponivel(historico, emissao):
    resultado = executar_selecao([], historico, emissao)

    assert resultado["estado"] == "indisponivel"
    assert resultado["selecionada"] is None
    assert resultado["indice_selecionado"] is None
    assert resultado["elegiveis"] == 0


@pytest.mark.parametrize(
    "problema",
    [
        "no",
        "localizacao",
        "fuso",
        "dia",
        "historica",
        "endpoint",
        "fronteira",
        "parametros",
        "variaveis",
        "unidade",
        "nulo",
        "hora_em_falta",
        "contagem",
        "sem_fuso",
        "disponibilidade_inconsistente",
        "relogio",
    ],
)
def test_rejeita_candidato_incompativel(historico, emissao, problema):
    documento = criar_aquisicao(historico, emissao.replace(hour=19))
    aquisicao = documento["aquisicao"]

    if problema == "no":
        documento["no"]["no_id"] = "outro_no"
    elif problema == "localizacao":
        documento["no"]["longitude"] = -7.0
    elif problema == "fuso":
        documento["no"]["fuso"] = "Europe/Zurich"
    elif problema == "dia":
        aquisicao["data_alvo_local"] = "2026-11-18"
    elif problema == "historica":
        aquisicao["tipo"] = "meteorologia_historica"
    elif problema == "endpoint":
        aquisicao["endpoint"] = "https://archive-api.open-meteo.com/v1/archive"
    elif problema == "fronteira":
        aquisicao["inicio_alvo_utc"] = "2026-11-17T01:00:00+00:00"
    elif problema == "parametros":
        aquisicao["parametros"]["latitude"] = 41.0
    elif problema == "variaveis":
        aquisicao["parametros"]["hourly"] = "temperature_2m"
    elif problema == "unidade":
        documento["meteorologia"]["hourly_units"]["temperature_2m"] = "°F"
    elif problema == "nulo":
        documento["meteorologia"]["hourly"]["precipitation"][-1] = None
    elif problema == "hora_em_falta":
        for valores in documento["meteorologia"]["hourly"].values():
            valores.pop()
    elif problema == "contagem":
        aquisicao["instantes_recebidos"] = 24
    elif problema == "sem_fuso":
        aquisicao["disponivel_desde_utc"] = "2026-11-16T19:00:00"
    elif problema == "disponibilidade_inconsistente":
        aquisicao["disponivel_desde_utc"] = "2026-11-16T18:00:00+00:00"
    elif problema == "relogio":
        aquisicao["inicio_consulta_utc"] = "2026-11-16T19:01:00+00:00"

    resultado = executar_selecao([documento], historico, emissao)

    assert resultado["estado"] == "indisponivel"
    assert resultado["selecionada"] is None
    assert len(resultado["rejeitadas"]) == 1
    assert resultado["rejeitadas"][0]["motivo"]


def test_rejeitada_nao_impede_outra_valida(historico, emissao):
    valida = criar_aquisicao(historico, emissao.replace(hour=19))
    historica = deepcopy(valida)
    historica["aquisicao"]["tipo"] = "meteorologia_historica"

    resultado = executar_selecao(
        [historica, valida],
        historico,
        emissao,
    )

    assert resultado["indice_selecionado"] == 1
    assert resultado["elegiveis"] == 1
    assert len(resultado["rejeitadas"]) == 1


def test_parametros_configuraveis(historico, emissao):
    antiga = criar_aquisicao(historico, emissao.replace(hour=9))
    recente = criar_aquisicao(
        historico,
        emissao.replace(hour=19, minute=40),
    )

    # Com idade máxima de 10h, a aquisição das 09h é rejeitada.
    # Com margem de 30min, a aquisição das 19h40 também é rejeitada.
    resultado = executar_selecao(
        [antiga, recente],
        historico,
        emissao,
        margem_minutos=30,
        idade_maxima_horas=10,
    )

    assert resultado["selecionada"] is None
    assert len(resultado["rejeitadas"]) == 2


@pytest.mark.parametrize(
    "opcoes",
    [
        {"margem_minutos": -1},
        {"margem_minutos": True},
        {"margem_minutos": float("nan")},
        {"idade_maxima_horas": 0},
        {"idade_maxima_horas": float("inf")},
        {"idade_maxima_horas": "12"},
        {"margem_minutos": 61, "idade_maxima_horas": 1},
    ],
)
def test_rejeita_limites_invalidos(historico, emissao, opcoes):
    with pytest.raises(ValueError):
        executar_selecao([], historico, emissao, **opcoes)


def test_rejeita_emissao_sem_fuso(historico):
    with pytest.raises(ValueError, match="fuso"):
        executar_selecao(
            [],
            historico,
            datetime(2026, 11, 16, 20),
        )


@pytest.mark.parametrize("fuso", ["Europe/Lisbon", "Europe/Zurich"])
@pytest.mark.parametrize(
    "mes,dia,horas",
    [(3, 28, 23), (10, 24, 25)],
)
def test_dia_alvo_com_mudanca_de_hora(historico, fuso, mes, dia, horas):
    """A seleção preserva as 23 ou 25 horas do dia civil seguinte."""
    historico["no"]["fuso"] = fuso

    emissao_local = datetime(
        2026,
        mes,
        dia,
        20,
        tzinfo=ZoneInfo(fuso),
    )
    emissao_utc = emissao_local.astimezone(timezone.utc)

    documento = criar_aquisicao(
        historico,
        emissao_utc - timedelta(minutes=10),
    )

    resultado = executar_selecao(
        [documento],
        historico,
        emissao_local,
    )

    assert resultado["estado"] == "disponivel"
    assert (
        resultado["selecionada"]["aquisicao"]["intervalos_horarios"]
        == horas
    )

    inicio = datetime.fromisoformat(resultado["inicio_alvo_utc"])
    fim = datetime.fromisoformat(resultado["fim_alvo_exclusivo_utc"])

    assert (fim - inicio).total_seconds() == horas * 3600
    assert resultado["emissao_utc"] == emissao_utc.isoformat()


def test_idade_contada_ate_emissao(historico, emissao):
    """Uma aquisição com 12h05 não passa por estar a 12h do corte."""
    documento = criar_aquisicao(
        historico,
        emissao - timedelta(hours=12, minutes=5),
    )

    resultado = executar_selecao([documento], historico, emissao)

    assert resultado["selecionada"] is None
    assert "antiga" in resultado["rejeitadas"][0]["motivo"]


@pytest.mark.parametrize("alterar", [
    lambda a: a.pop("selecao_modelo"),
    lambda a: a.update(selecao_modelo="ecmwf_ifs"),
    lambda a: a["parametros"].update(models="ecmwf_ifs"),
    lambda a: a["parametros"].update(run="2026-11-16T06:00"),
], ids=["sem-selecao", "outro-modelo", "models", "run"])
def test_padrao_recusa_pedido_incoerente(historico, emissao, alterar):
    valida = criar_aquisicao(historico, emissao.replace(hour=17))
    recente = criar_aquisicao(historico, emissao.replace(hour=18))
    alterar(recente["aquisicao"])
    documentos = [valida, recente]
    antes = deepcopy(documentos)

    r = executar_selecao(documentos, historico, emissao)

    assert r["selecionada"] == valida
    assert r["elegiveis"] == 1
    assert [item["indice"] for item in r["rejeitadas"]] == [1]
    assert documentos == antes


# Execuções ECMWF sintéticas, sem alterar a recolha diária.
def criar_ecmwf(historico, emissao, *, arquivo=False):
    run = emissao.astimezone(timezone.utc).replace(hour=6, minute=0)
    fim = run + timedelta(hours=8) if arquivo else emissao - timedelta(minutes=5)
    doc = criar_aquisicao(historico, fim)
    a = doc["aquisicao"]
    a.update(fonte="Open-Meteo Single Runs API", selecao_modelo="ecmwf_ifs",
             endpoint="https://single-runs-api.open-meteo.com/v1/forecast",
             run_modelo_utc=run.isoformat())
    pedido = a["parametros"]
    del pedido["start_hour"], pedido["end_hour"]
    ultimo = datetime.fromisoformat(a["fim_alvo_exclusivo_utc"])
    pedido.update(models="ecmwf_ifs", run=run.strftime("%Y-%m-%dT%H:%M"),
                  forecast_hours=(ultimo - run) // timedelta(hours=1) + 1)
    if arquivo:
        a.update(atraso_assumido_horas=8, inicio_consulta_utc=fim.isoformat())
    else:
        a["tipo_aquisicao"] = "automatica"
    return doc


def test_ecmwf_separa_fontes_e_preserva_originais(historico, emissao):
    diaria = criar_ecmwf(historico, emissao)
    arquivo = criar_ecmwf(historico, emissao, arquivo=True)
    padrao = criar_aquisicao(historico, emissao.replace(hour=17))
    docs = [arquivo, padrao, diaria]
    antes = deepcopy(docs)
    antigo = executar_selecao(docs, historico, emissao)
    novo = executar_selecao(docs, historico, emissao, ecmwf=True)
    assert antigo["selecionada"] == padrao and "retrospetivas" not in antigo
    assert novo["selecionada"] == diaria and novo["elegiveis"] == 1
    assert novo["retrospetivas"] == [{
        "indice": 0, "run_modelo_utc": "2026-11-16T06:00:00+00:00",
        "disponibilidade_estimada_utc": "2026-11-16T14:00:00+00:00",
    }]
    assert docs == antes


@pytest.mark.parametrize("fuso", ["Europe/Lisbon", "Europe/Zurich"])
@pytest.mark.parametrize("mes,dia,n", [(3,28,23), (10,24,25)])
def test_ecmwf_mudanca_hora(historico, fuso, mes, dia, n):
    historico["no"]["fuso"] = fuso
    emissao = datetime(2026, mes, dia, 20, tzinfo=ZoneInfo(fuso))
    doc = criar_ecmwf(historico, emissao)
    r = executar_selecao([doc], historico, emissao, ecmwf=True)
    assert r["selecionada"]["aquisicao"]["instantes_recebidos"] == n + 1


@pytest.mark.parametrize("arquivo,campo,valor", [
    (True, "atraso_assumido_horas", 6),
    (True, "inicio_consulta_utc", "2026-11-16T13:59:59Z"),
    (False, "tipo_aquisicao", None),
    (False, "inicio_consulta_utc", "2026-11-16T05:59:59Z"),
    (False, "selecao_modelo", "padrao_da_api"),
    (False, "run_modelo_utc", "2026-11-15T06:00:00Z"),
    (False, "models", "ecmwf_ifs025"),
    (False, "run", "2026-11-16T12:00"),
    (False, "forecast_hours", 42),
    (False, "forecast_hours", True),
    (False, "end_hour", "2026-11-18T00:00"),
    (False, "tardia", "2026-11-16T19:55:01Z"),
    (False, "nulo", None),
])
def test_ecmwf_recusa_incoerencias(historico, emissao, arquivo, campo, valor):
    doc = criar_ecmwf(historico, emissao, arquivo=arquivo)
    a = doc["aquisicao"]
    if campo == "tardia":
        a["fim_consulta_utc"] = a["disponivel_desde_utc"] = valor
    elif campo == "nulo":
        doc["meteorologia"]["hourly"]["shortwave_radiation"][-1] = None
    elif campo in ("models", "run", "forecast_hours", "end_hour"):
        a["parametros"][campo] = valor
    else:
        a[campo] = valor
    r = executar_selecao([doc], historico, emissao, ecmwf=True)
    assert r["selecionada"] is None and not r["retrospetivas"]
    assert len(r["rejeitadas"]) == 1


@pytest.mark.parametrize("arquivo", [True, False])
def test_ecmwf_arquivo_nao_entra_no_dataset_diario(arquivo):
    from ai.src.preparar_dataset_entradas import preparar
    from ai.tests.test_preparar_contexto_emissao import criar_caso

    hist, emissao = criar_caso()
    doc = criar_ecmwf(hist, emissao, arquivo=arquivo)
    lote = preparar(hist, [doc], "no_teste", "sala", "2026-11-17",
                    metodo="corrente", tensao_v=3.3, ecmwf=True)
    linhas = lote["linhas"]
    assert len(linhas) == 24
    for linha in linhas:
        assert (linha["meteo_disponivel_desde_utc"] is None) is arquivo
        assert linha["meteo_precipitation"] == (None if arquivo else 0)
        assert linha["estado_meteorologia"] == ("indisponivel" if arquivo else "disponivel")
