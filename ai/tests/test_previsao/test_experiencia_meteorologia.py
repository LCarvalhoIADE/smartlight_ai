"""Ensaios sintéticos sem rede, artefactos, ficheiros de dados ou relógio real."""

from copy import deepcopy
from datetime import datetime, timedelta

import pytest

from ai.src.preparar_dataset_entradas import preparar
from ai.src.previsao import experiencia_meteorologia as exp
from ai.src.previsao.avaliar_modelos import avaliar_modelos, produzir_previsoes
from ai.src.previsao.treinar_modelos import (
    FEATURES_CANDIDATAS,
    preparar_treino,
    treinar_random_forest,
    treinar_regressao_linear,
)
from ai.src.verificar_configuracao_historica import associar_alvos, preparar_entradas
from ai.tests.test_preparar_contexto_emissao import criar_caso, previsao
from ai.tests.test_previsao.test_avaliar_modelos import (
    criar_experiencia,
    criar_previsao,
    criar_validacao,
)
from ai.tests.test_previsao.test_baseline import adicionar_hora, criar_entradas
from ai.tests.test_previsao.test_persistencia import selecao_pwm
from ai.tests.test_previsao.test_treinar_modelos import CORTE_TREINO, criar_linha
from ai.tests.test_selecionar_previsao_meteorologica import criar_ecmwf


LINEAR = "regressao_linear"
RF = "random_forest_regressor"
LINEAR_METEO = "regressao_linear_meteo"
RF_METEO = "random_forest_regressor_meteo"


def com_meteo(linha):
    emissao = datetime.fromisoformat(linha["emissao_utc"])
    hora = linha["hora_local"]
    linha.update(
        estado_meteorologia="disponivel",
        qa_meteo_modelo="ecmwf_ifs",
        qa_meteo_aquisicao="automatica",
        qa_meteo_run_utc=emissao.replace(hour=6).isoformat(),
        meteo_disponivel_desde_utc=(emissao - timedelta(hours=2)).isoformat(),
        corte_meteo_utc=linha["corte_sensores_utc"],
        margem_meteo_minutos=5,
        idade_maxima_meteo_h=12,
        meteo_cloud_cover=hora * 4,
        meteo_shortwave_radiation=hora % 3 * 100,
    )
    return linha


def dados():
    return [com_meteo(criar_linha(h)) for h in range(12)]


@pytest.fixture(scope="module")
def ajustes():
    return exp.ajustar_pares(dados(), CORTE_TREINO)


def validacao():
    entradas = criar_validacao()
    for linha in entradas["linhas"]:
        com_meteo(linha)
    return entradas


def alvos_dia(entradas):
    alvo = {k: v for k, v in criar_linha(0).items() if k.startswith("alvo_")}
    return [
        {
            **alvo,
            "no_id": linha["no_id"],
            "divisao": linha["divisao"],
            "inicio_hora_alvo_utc": linha["inicio_hora_alvo_utc"],
            "fim_hora_alvo_utc": linha["fim_hora_alvo_utc"],
            "alvo_avaliado_em_utc": linha["fim_hora_alvo_utc"],
        }
        for linha in entradas["linhas"]
    ]


def test_seletor_propaga_a_escolha_e_alinha_nebulosidade_e_radiacao():
    hist, emissao = criar_caso()
    diaria = criar_ecmwf(hist, emissao)
    horas = diaria["meteorologia"]["hourly"]
    horas["cloud_cover"][0] = 100
    horas["shortwave_radiation"][1] = 321
    docs = [
        previsao(hist, emissao - timedelta(hours=1)),
        criar_ecmwf(hist, emissao, arquivo=True),
        diaria,
    ]
    originais = deepcopy(docs)
    args = (hist, docs, "no_teste", "sala", "2026-11-17")
    padrao = preparar(*args, metodo="corrente", tensao_v=3.3)
    lote = preparar(*args, metodo="corrente", tensao_v=3.3, ecmwf=True)
    assert padrao["linhas"][0]["qa_meteo_modelo"] == "padrao_da_api"
    assert padrao["linhas"][0]["qa_meteo_run_utc"] is None
    assert lote["selecao_meteorologica"]["retrospetivas"][0]["indice"] == 1
    for linha in lote["linhas"]:
        assert linha["indice_previsao"] == 2
        assert linha["qa_meteo_modelo"] == "ecmwf_ifs"
        assert linha["qa_meteo_aquisicao"] == "automatica"
        assert linha["qa_meteo_run_utc"] == "2026-11-17T06:00:00+00:00"
    assert lote["linhas"][0]["meteo_cloud_cover"] == 100
    assert lote["linhas"][0]["meteo_shortwave_radiation"] == 321
    assert docs == originais


@pytest.mark.parametrize(
    "fonte", ["arquivo", "historica", "padrao", "tardia", "ausente"]
)
def test_fontes_inelegiveis_nao_recebem_identificacao_diaria(fonte):
    hist, emissao = criar_caso()
    doc = criar_ecmwf(hist, emissao, arquivo=fonte == "arquivo")
    if fonte == "historica":
        doc["aquisicao"]["tipo"] = "meteorologia_historica"
    elif fonte == "padrao":
        doc = previsao(hist, emissao - timedelta(hours=1))
    elif fonte == "tardia":
        fim = (emissao - timedelta(minutes=5) + timedelta(seconds=1)).isoformat()
        doc["aquisicao"].update(fim_consulta_utc=fim, disponivel_desde_utc=fim)
    lote = preparar(
        hist, [] if fonte == "ausente" else [doc], "no_teste", "sala",
        "2026-11-17", metodo="corrente", tensao_v=3.3, ecmwf=True,
    )
    assert len(lote["linhas"]) == 24
    for linha in lote["linhas"]:
        assert linha["estado_meteorologia"] == "indisponivel"
        for campo in (
            "qa_meteo_modelo", "qa_meteo_aquisicao", "qa_meteo_run_utc",
            "meteo_cloud_cover", "meteo_shortwave_radiation",
        ):
            assert linha[campo] is None


def test_preditores_opcionais_sem_alterar_as_omissoes():
    linhas = dados()
    assert FEATURES_CANDIDATAS == (
        "hora_local", "energia_ultima_hora_mWh",
        "energia_media_mesma_hora_mWh", "n_horas_mesma_hora",
    )
    assert preparar_treino(linhas, CORTE_TREINO)["features"] == exp.BASE
    treino = preparar_treino(linhas, CORTE_TREINO, exp.COM_METEO)
    assert treino["X"].iloc[0].tolist() == [0, 0, 0, 0]
    with pytest.raises(ValueError, match="não autorizada"):
        preparar_treino(linhas, CORTE_TREINO, exp.BASE + ("qa_meteo_run_utc",))
    linhas[1]["meteo_cloud_cover"] = 101
    with pytest.raises(ValueError, match="Nebulosidade"):
        preparar_treino(linhas, CORTE_TREINO, exp.COM_METEO)


def test_quatro_ajustes_partilham_amostra_corte_e_contexto_sem_alterar_dados():
    linhas = dados()
    linhas[0]["meteo_cloud_cover"] = None
    linhas[1]["alvo_avaliado_em_utc"] = (
        CORTE_TREINO + timedelta(seconds=1)
    ).isoformat()
    linhas[2]["alvo_estado"] = "cobertura_parcial"
    linhas[3]["energia_media_mesma_hora_mWh"] = None
    linhas[4]["qa_meteo_modelo"] = "padrao_da_api"
    linhas.reverse()
    antes = deepcopy(linhas)
    pares = exp.ajustar_pares(linhas, CORTE_TREINO)
    assert linhas == antes
    for nome, ajuste in pares.items():
        assert ajuste["intervalos_treino"] == pares[RF]["intervalos_treino"]
        assert [i[2].hour for i in ajuste["intervalos_treino"]] == list(range(5, 12))
        assert ajuste["corte_treino_utc"] == CORTE_TREINO.isoformat()
        assert ajuste["contexto"] == pares[RF]["contexto"]
        esperadas = exp.COM_METEO if nome.endswith("_meteo") else exp.BASE
        assert ajuste["features"] == esperadas
        assert ajuste["diagnostico"]["motivos_exclusao"] == {
            "meteorologia_ausente": 1, "alvo_avaliado_apos_corte": 1,
            "alvo_indisponivel": 1, "feature_ausente": 1,
            "origem_meteorologica_incompativel": 1,
        }
    assert pares[RF]["modelo"].get_params() == pares[RF_METEO]["modelo"].get_params()


def test_variacao_futura_ou_excluida_nao_salva_colunas_constantes():
    linhas = dados()
    for linha in linhas[:-1]:
        linha.update(meteo_cloud_cover=0, meteo_shortwave_radiation=0)
    linhas[-1]["alvo_avaliado_em_utc"] = "2026-11-04T19:55:00.000001Z"
    with pytest.raises(ValueError, match="meteorológicas são constantes"):
        exp.ajustar_pares(linhas, CORTE_TREINO)


def test_treino_recusa_historico_que_ultrapassa_o_corte_da_propria_emissao():
    linhas = dados()
    linhas[0]["fim_janela_exclusivo_utc"] = "2026-11-02T20:00:00Z"
    with pytest.raises(ValueError, match="Histórico posterior"):
        exp.ajustar_pares(linhas, CORTE_TREINO)
    linhas[0].update(
        fim_janela_exclusivo_utc="2026-11-02T19:00:00Z",
        ultima_hora_historica_utc="2026-11-02T19:00:00Z",
    )
    with pytest.raises(ValueError, match="Histórico posterior"):
        exp.ajustar_pares(linhas, CORTE_TREINO)


def test_treino_recusa_emissao_fora_das_20h_e_margem_dos_sensores_incorreta():
    linhas = dados()
    linhas[0]["emissao_utc"] = "2026-11-02T20:01:00Z"
    with pytest.raises(ValueError, match="Emissão"):
        exp.ajustar_pares(linhas, CORTE_TREINO)
    linhas[0].update(
        emissao_utc="2026-11-02T20:00:00Z",
        corte_sensores_utc="2026-11-02T19:59:00Z",
    )
    with pytest.raises(ValueError, match="corte dos sensores"):
        exp.ajustar_pares(linhas, CORTE_TREINO)


def test_constante_sai_do_ajuste_sem_permitir_lacuna_na_previsao():
    linhas = dados()
    for linha in linhas:
        linha["meteo_cloud_cover"] = 0
    pares = exp.ajustar_pares(linhas, CORTE_TREINO)
    assert pares[RF_METEO]["features_constantes"] == ("meteo_cloud_cover",)
    assert pares[RF_METEO]["features"] == exp.BASE + ("meteo_shortwave_radiation",)
    entradas = validacao()
    entradas["linhas"][0]["meteo_cloud_cover"] = None
    resultado = exp.prever_pares(entradas, pares)
    primeira = resultado["previsoes"][0]["metodos"][RF_METEO]
    assert primeira["motivo"] == "meteorologia_ausente"
    assert resultado["previsoes"][1]["metodos"][RF_METEO]["estado"] == "disponivel"


@pytest.mark.parametrize("instante,motivo", [
    ("07:59:59.999999", "meteorologia_demasiado_antiga"),
    ("08:00:00", None),
    ("19:55:00", None),
    ("19:55:00.000001", "meteorologia_tardia"),
])
def test_limites_inclusivos_da_aquisicao(ajustes, instante, motivo):
    entradas = validacao()
    entradas["linhas"][0]["meteo_disponivel_desde_utc"] = f"2026-11-04T{instante}Z"
    metodos = exp.prever_pares(entradas, ajustes)["previsoes"][0]["metodos"]
    for nome in (LINEAR_METEO, RF_METEO):
        assert metodos[nome]["motivo"] == motivo
        assert (metodos[nome]["energia_prevista_mWh"] is None) == (motivo is not None)
    assert all(metodos[n]["estado"] == "disponivel" for n in ("baseline", RF, LINEAR))


@pytest.mark.parametrize("campo,valor", [
    ("qa_meteo_modelo", "padrao_da_api"),
    ("qa_meteo_aquisicao", "retrospetiva"),
    ("atraso_assumido_horas", 8),
    ("qa_meteo_run_utc", "2026-11-03T06:00:00Z"),
    ("qa_meteo_run_utc", "2026-11-04T12:00:00Z"),
    ("meteo_disponivel_desde_utc", "2026-11-04T14:00:00"),
    ("corte_meteo_utc", "2026-11-04T20:00:00Z"),
    ("idade_maxima_meteo_h", 24),
    ("margem_meteo_minutos", 0),
    ("meteo_cloud_cover", 100.1),
    ("meteo_cloud_cover", False),
    ("meteo_shortwave_radiation", -1),
    ("meteo_shortwave_radiation", float("inf")),
    ("meteo_shortwave_radiation", float("nan")),
])
def test_dados_invalidos_excluem_so_variantes_meteo(ajustes, campo, valor):
    entradas = validacao()
    entradas["linhas"][0][campo] = valor
    metodos = exp.prever_pares(entradas, ajustes)["previsoes"][0]["metodos"]
    assert metodos[RF_METEO]["motivo"] == metodos[LINEAR_METEO]["motivo"]
    assert metodos[RF_METEO]["motivo"]
    assert metodos[RF]["estado"] == "disponivel"


def test_sem_meteorologia_nao_perde_calendario_nem_inventa_ganho(ajustes):
    entradas = criar_validacao()
    resultado = exp.prever_pares(entradas, ajustes)
    resumo = exp.resumir_experiencia([(resultado, alvos_dia(entradas))])
    for grupo in (resumo["global"], resumo["por_hora_local"][0]):
        assert grupo["intervalos_comuns"] == 0
        assert grupo["ganho_meteorologia_mWh"] == {LINEAR: None, RF: None}
        assert grupo["metricas"][RF]["mae_individual_mWh"] is not None
        assert grupo["metricas"][RF]["mae_comum_mWh"] is None
        assert grupo["metricas"][RF]["ganho_vs_baseline_mWh"] is None
        assert grupo["metricas"][RF_METEO]["cobertura_previsoes"] == 0
    assert resumo["global"]["metricas"][RF_METEO]["motivos_exclusao"] == {
        "meteorologia_indisponivel": 24
    }


def test_previsoes_sem_alvos_mantem_cobertura_sem_mae_nem_ganhos(ajustes):
    resultado = exp.prever_pares(validacao(), ajustes)
    resumo = exp.resumir_experiencia([(resultado, [])])
    assert resumo["global"]["alvos_validos"] == 0
    for metrica in resumo["global"]["metricas"].values():
        assert metrica["cobertura_previsoes"] == 1
        assert metrica["cobertura_avaliacao"] == 0
        assert metrica["mae_individual_mWh"] is None
        assert metrica["mae_comum_mWh"] is None
        assert metrica["motivos_exclusao"] == {"alvo_ausente": 24}


def test_referencia_sem_ecmwf_usa_todos_os_pares_dos_tres_metodos():
    linhas = [criar_linha(h) for h in range(12)]
    entradas = criar_validacao()
    resultado = produzir_previsoes(
        entradas, treinar_regressao_linear(linhas, CORTE_TREINO, exp.BASE),
        treinar_random_forest(linhas, CORTE_TREINO, exp.BASE),
    )
    alvos = alvos_dia(entradas)
    original = avaliar_modelos(resultado, alvos)
    resumo = exp.resumir_referencia([(resultado, alvos)])
    assert resumo["global"]["intervalos_comuns"] == 24
    assert "ganho_meteorologia_mWh" not in resumo["global"]
    for metodo, metricas in original["metricas"].items():
        assert resumo["global"]["metricas"][metodo].items() >= metricas.items()


def exemplo():
    resultado, alvos = criar_experiencia()
    for linha, linear, rf in zip(resultado["previsoes"], (2, 4, None), (-1, 4, 6)):
        linha["metodos"][LINEAR_METEO] = criar_previsao(linear)
        linha["metodos"][RF_METEO] = criar_previsao(rf)
    return resultado, alvos


def test_ganhos_comuns_e_negativos_preservados_sem_alterar_previsoes():
    resultado, alvos = exemplo()
    antes = deepcopy(resultado)
    resumo = exp.resumir_experiencia([(resultado, alvos[::-1])])
    assert resultado == antes
    global_ = resumo["global"]
    assert global_["intervalos_comuns"] == 2
    assert global_["ganho_meteorologia_mWh"] == {LINEAR: 0.5, RF: -1}
    m = global_["metricas"]
    assert m[LINEAR]["mae_individual_mWh"] == 1
    assert m[LINEAR]["mae_comum_mWh"] == 0.5
    assert m[LINEAR_METEO]["ganho_vs_baseline_mWh"] == 1.5
    assert m[RF_METEO]["minimo_previsto_mWh"] == -1
    assert m[RF_METEO]["negativas_incluidas_mae_comum"] == 1
    assert m[RF_METEO]["mae_individual_mWh"] == 1
    assert resumo["por_hora_local"][0]["ganho_meteorologia_mWh"][RF] == -3
    assert resumo["por_hora_local"][2]["ganho_meteorologia_mWh"][RF] is None


def test_mae_global_pondera_intervalos_e_distingue_coberturas_e_motivos():
    dia1 = exemplo()
    dia2, alvos = exemplo()
    dia2.update(emissao_utc="2026-11-05T20:00:00Z", data_alvo_local="2026-11-06")
    for item in dia2["previsoes"]:
        item.update(
            emissao_utc=dia2["emissao_utc"], data_alvo_local=dia2["data_alvo_local"]
        )
    for item in dia2["previsoes"] + alvos:
        for campo in ("inicio_hora_alvo_utc", "fim_hora_alvo_utc"):
            item[campo] = item[campo].replace("2026-11-05", "2026-11-06")
    dia2["previsoes"][0]["metodos"]["baseline"] = criar_previsao(9)
    alvos[1]["alvo_estado"] = "cobertura_parcial"
    resumo = exp.resumir_experiencia([dia1, (dia2, alvos[:2])])
    base = resumo["global"]["metricas"]["baseline"]
    assert base["mae_comum_mWh"] == pytest.approx((1 + 2 + 7) / 3)
    assert base["mae_individual_mWh"] == (1 + 2 + 3 + 7) / 4
    assert base["cobertura_previsoes"] == 1
    assert base["cobertura_avaliacao"] == 4 / 6
    assert base["motivos_exclusao"] == {"cobertura_parcial": 1, "alvo_ausente": 1}
    assert resumo["por_hora_local"][0]["metricas"]["baseline"]["mae_comum_mWh"] == 4


@pytest.mark.parametrize(
    "dia,n", [("2027-03-27", 23), ("2027-07-14", 24), ("2027-10-30", 25)]
)
def test_dia_civil_com_mudanca_da_hora_e_execucao_sempre_utc(ajustes, dia, n):
    entradas = criar_entradas(dia)
    for linha in entradas["linhas"]:
        linha.update(ajustes[RF]["contexto"], energia_media_mesma_hora_mWh=0)
        com_meteo(linha)
    emissao = datetime.fromisoformat(entradas["linhas"][0]["emissao_utc"])
    for h in range(24):
        adicionar_hora(entradas, (emissao - timedelta(hours=24 + h)).isoformat(), 0)
    resultado = exp.prever_pares(entradas, ajustes)
    resumo = exp.resumir_experiencia([(resultado, alvos_dia(entradas))])
    assert resumo["global"]["intervalos_comuns"] == n
    assert len({d["inicio_hora_alvo_utc"] for d in resumo["detalhes"]}) == n
    if n == 23:
        assert 1 not in resumo["por_hora_local"]
    elif n == 25:
        assert resumo["por_hora_local"][1]["intervalos_comuns"] == 2


def test_sem_fuga_de_alvos_nem_treino_posterior_ao_corte(ajustes):
    entradas = validacao()
    entradas["linhas"][1]["alvo_energia_mWh"] = 0
    with pytest.raises(ValueError, match="alvos futuros"):
        exp.prever_pares(entradas, ajustes)
    futuros = {
        nome: dict(ajuste, corte_treino_utc="2026-11-04T19:55:01Z")
        for nome, ajuste in ajustes.items()
    }
    with pytest.raises(ValueError, match="posterior ao corte"):
        exp.prever_pares(validacao(), futuros)


def test_recusa_duplicados_utc_no_treino_e_entre_emissoes():
    linhas = dados()
    repetida = dict(linhas[0], inicio_hora_alvo_utc="2026-11-03T01:00:00+01:00")
    with pytest.raises(ValueError, match="duplicado"):
        exp.ajustar_pares(linhas + [repetida], CORTE_TREINO)
    with pytest.raises(ValueError, match="duplicado"):
        exp.resumir_experiencia([exemplo(), exemplo()])


def test_recusa_troca_de_ajuste_ou_de_hiperparametros(ajustes):
    trocados = deepcopy(ajustes)
    trocados[RF_METEO]["intervalos_treino"] = trocados[RF]["intervalos_treino"][1:]
    with pytest.raises(ValueError, match="intervalos_treino"):
        exp.prever_pares(validacao(), trocados)
    trocados = deepcopy(ajustes)
    trocados[RF_METEO]["modelo"].set_params(max_depth=7)
    with pytest.raises(ValueError, match="Hiperparâmetros"):
        exp.prever_pares(validacao(), trocados)


@pytest.mark.parametrize("campo,valor", [
    ("no_id", "outro_no"), ("qa_configuracao_sha256", "b" * 64),
    ("origem_energia", "estimativa_pwm_potencia_assumida"),
])
def test_recusa_mistura_de_contextos_mesmo_se_faltar_meteorologia(campo, valor):
    linhas = dados()
    linhas[0].update(estado_meteorologia="indisponivel", **{campo: valor})
    with pytest.raises(ValueError):
        exp.ajustar_pares(linhas, CORTE_TREINO)
    segunda, alvos = exemplo()
    segunda["contexto"][campo] = valor
    with pytest.raises(ValueError, match="Contextos"):
        exp.resumir_experiencia([exemplo(), (segunda, alvos)])


def test_no5_agregado_fica_fora_do_treino_e_da_referencia():
    linhas = dados()
    for linha in linhas:
        linha["no_id"] = "no5"
    with pytest.raises(ValueError, match="agregado"):
        exp.ajustar_pares(linhas, CORTE_TREINO)
    resultado, alvos = criar_experiencia()
    resultado["contexto"]["no_id"] = "no5"
    with pytest.raises(ValueError, match="agregado"):
        exp.resumir_referencia([(resultado, alvos)])


def test_integracao_da_configuracao_e_selecao_ate_a_avaliacao():
    registo = selecao_pwm("sala").registo

    def historico(dia):
        hist, emissao = criar_caso(dia)
        inicio = hist["de"] - 3 * 3600
        leitura = hist["leituras"][0]
        hist.update(de=inicio, leituras=[
            dict(leitura, ts=inicio + s, recebido_ts=inicio + s, led_pct=s // 180)
            for s in range(0, 4 * 3600 + 1, 15)
        ])
        return hist, emissao

    def preparar_dia(dia):
        hist, emissao = historico(dia)
        doc = criar_ecmwf(hist, emissao)
        doc["meteorologia"]["hourly"]["cloud_cover"] = list(range(25))
        return preparar_entradas(
            hist, [doc], "no_teste", "sala", dia, registo, ecmwf=True
        )

    def associar(lote, dia):
        hist, instante = historico(dia)
        return associar_alvos(
            lote["linhas"], hist, "no_teste", "sala", instante, registo,
            relogio=lambda: instante,
        )

    treino = associar(preparar_dia("2026-11-16"), "2026-11-17")
    pares = exp.ajustar_pares(treino["associadas"], "2026-11-18T19:55:00Z")
    assert len(pares[RF]["intervalos_treino"]) == 4
    entradas = preparar_dia("2026-11-18")
    antes = deepcopy(entradas)
    resultado = exp.prever_pares(entradas, pares)
    assert entradas == antes
    for campo in ("qa_meteo_modelo", "qa_meteo_aquisicao", "qa_meteo_run_utc"):
        assert resultado["previsoes"][0][campo] == entradas["linhas"][0][campo]
    alvos = associar(entradas, "2026-11-19")["alvos"]
    resumo = exp.resumir_experiencia([(resultado, alvos)])
    assert resumo["global"]["intervalos_comuns"] == 4
    assert resumo["global"]["total_intervalos"] == 24
    assert resumo["global"]["metricas"][RF_METEO]["previsoes_disponiveis"] == 4
