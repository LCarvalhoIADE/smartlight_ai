"""
Testes automáticos da preparação e treino dos modelos
de regressão energética do SmartLight AI.

Utilizam observações sintéticas, sem depender de históricos
reais, aquisições externas ou ficheiros de resultados.
"""

from copy import deepcopy
from datetime import datetime, timedelta, timezone

import pytest

from sklearn.ensemble import RandomForestRegressor
from sklearn.linear_model import LinearRegression

from ai.src.previsao.treinar_modelos import (
    FEATURES_CANDIDATAS,
    TARGET,
    preparar_treino,
    treinar_regressao_linear,
    treinar_random_forest,
)


# ============================================================
# 1. Dados sintéticos auxiliares
# ============================================================

CORTE_TREINO = datetime(
    2026, 11, 4, 19, 55,
    tzinfo=timezone.utc,
)


def criar_linha(hora, energia=None):
    """Constrói uma observação sintética com alvo completo."""

    inicio = datetime(
        2026, 11, 3, hora,
        tzinfo=timezone.utc,
    )

    fim = inicio + timedelta(hours=1)

    if energia is None:
        energia = 2.0 * hora + 1.0

    return {
        "no_id": "no_teste",
        "divisao": "sala",
        "fuso": "Europe/Lisbon",

        "emissao_utc": "2026-11-02T20:00:00+00:00",
        "corte_sensores_utc": "2026-11-02T19:55:00+00:00",

        "inicio_hora_alvo_utc": inicio.isoformat(),
        "fim_hora_alvo_utc": fim.isoformat(),

        "hora_local": hora,
        "energia_ultima_hora_mWh": 3.5,
        "energia_media_mesma_hora_mWh": float(hora ** 2),
        "n_horas_mesma_hora": 1,

        "origem_energia": "corrente_medida_tensao_assumida",
        "tensao_assumida_v": 3.3,
        "potencia_referencia_mW": None,
        "limite_intervalo_segundos": 30,

        "qa_configuracao_id": "configuracao_teste_v1",
        "qa_configuracao_sha256": "a" * 64,
        "qa_tipo_verificacao": "confirmacao_retrospetiva",

        "alvo_estado": "disponivel",
        "alvo_energia_mWh": energia,
        "alvo_avaliado_em_utc": CORTE_TREINO.isoformat(),

        "alvo_segundos_integrados": 3600,
        "alvo_segundos_excluidos": 0,
        "alvo_segundos_sem_intervalo": 0,
        "alvo_cobertura_proporcao": 1.0,

        "alvo_origem_energia": "corrente_medida_tensao_assumida",
        "alvo_tensao_assumida_v": 3.3,
        "alvo_potencia_referencia_mW": None,
        "alvo_limite_intervalo_segundos": 30,

        "alvo_configuracao_id": "configuracao_teste_v1",
        "alvo_configuracao_sha256": "a" * 64,
        "alvo_tipo_verificacao": "confirmacao_retrospetiva",
    }


def criar_dados():
    """Produz um conjunto de observações elegíveis."""

    return [
        criar_linha(hora)
        for hora in range(1, 11)
    ]


# ============================================================
# 2. Preparação das variáveis de entrada
# ============================================================


def test_preparacao_separa_preditores_e_target():
    dados = criar_dados()

    treino = preparar_treino(dados, CORTE_TREINO)

    assert len(treino["X"]) == 10
    assert len(treino["y"]) == 10

    assert TARGET not in treino["X"].columns
    assert treino["y"].name == TARGET


def test_remove_features_constantes():
    dados = criar_dados()

    treino = preparar_treino(dados, CORTE_TREINO)

    assert treino["features"] == (
        "hora_local",
        "energia_media_mesma_hora_mWh",
    )

    assert treino["features_constantes"] == (
        "energia_ultima_hora_mWh",
        "n_horas_mesma_hora",
    )


def test_preserva_features_quando_possuem_variacao():
    dados = criar_dados()

    for indice, linha in enumerate(dados):
        linha["energia_ultima_hora_mWh"] = float(indice)
        linha["n_horas_mesma_hora"] = indice % 7 + 1

    treino = preparar_treino(dados, CORTE_TREINO)

    assert treino["features"] == FEATURES_CANDIDATAS
    assert treino["features_constantes"] == ()


def test_rejeita_todas_as_features_constantes():
    dados = criar_dados()

    with pytest.raises(ValueError, match="constantes"):
        preparar_treino(
            dados,
            CORTE_TREINO,
            features=("energia_ultima_hora_mWh",),
        )


def test_permite_selecao_de_features_autorizadas():
    dados = criar_dados()

    treino = preparar_treino(
        dados,
        CORTE_TREINO,
        features=("hora_local",),
    )

    assert treino["features"] == ("hora_local",)
    assert list(treino["X"].columns) == ["hora_local"]


@pytest.mark.parametrize(
    "campo",
    [
        "alvo_energia_mWh",
        "alvo_estado",
        "qa_configuracao_id",
        "qa_configuracao_sha256",
        "presenca",
        "led_pct",
        "corrente_ma",
        "campo_desconhecido",
    ],
)
def test_rejeita_features_nao_autorizadas(campo):
    dados = criar_dados()

    with pytest.raises(ValueError, match="não autorizada"):
        preparar_treino(
            dados,
            CORTE_TREINO,
            features=("hora_local", campo),
        )


def test_rejeita_features_duplicadas():
    dados = criar_dados()

    with pytest.raises(ValueError, match="duplicadas"):
        preparar_treino(
            dados,
            CORTE_TREINO,
            features=("hora_local", "hora_local"),
        )


def test_rejeita_lista_vazia_de_features():
    dados = criar_dados()

    with pytest.raises(ValueError):
        preparar_treino(
            dados,
            CORTE_TREINO,
            features=[],
        )


# ============================================================
# 3. Dados ausentes e qualidade energética
# ============================================================


def test_exclui_linha_com_feature_ausente():
    dados = criar_dados()

    dados[0]["energia_media_mesma_hora_mWh"] = None

    treino = preparar_treino(dados, CORTE_TREINO)

    assert len(treino["X"]) == 9
    assert len(treino["y"]) == 9

    diagnostico = treino["diagnostico"]

    assert diagnostico["total_excluidas"] == 1
    assert diagnostico["motivos_exclusao"]["feature_ausente"] == 1


def test_preserva_feature_com_energia_zero():
    dados = criar_dados()

    dados[0]["energia_media_mesma_hora_mWh"] = 0.0

    treino = preparar_treino(dados, CORTE_TREINO)

    assert len(treino["X"]) == 10

    assert (
        treino["X"].iloc[0]["energia_media_mesma_hora_mWh"]
        == 0.0
    )


def test_preserva_target_com_energia_zero():
    dados = criar_dados()

    dados[0][TARGET] = 0.0

    treino = preparar_treino(dados, CORTE_TREINO)

    assert treino["y"].iloc[0] == 0.0
    assert len(treino["y"]) == 10


def test_exclui_target_ausente():
    dados = criar_dados()

    dados[0][TARGET] = None

    treino = preparar_treino(dados, CORTE_TREINO)

    assert len(treino["y"]) == 9

    assert (
        treino["diagnostico"]["motivos_exclusao"]
        ["energia_alvo_ausente"] == 1
    )


def test_exclui_alvo_indisponivel():
    dados = criar_dados()

    dados[0]["alvo_estado"] = "sem_cobertura"

    treino = preparar_treino(dados, CORTE_TREINO)

    assert len(treino["y"]) == 9

    assert (
        treino["diagnostico"]["motivos_exclusao"]
        ["alvo_indisponivel"] == 1
    )


@pytest.mark.parametrize(
    "campo, valor",
    [
        ("alvo_segundos_integrados", 3599),
        ("alvo_cobertura_proporcao", 0.99),
        ("alvo_segundos_excluidos", 15),
        ("alvo_segundos_sem_intervalo", 30),
    ],
)
def test_exclui_alvos_incompletos(campo, valor):
    dados = criar_dados()

    dados[0][campo] = valor

    treino = preparar_treino(dados, CORTE_TREINO)

    assert len(treino["y"]) == 9

    assert (
        treino["diagnostico"]["motivos_exclusao"]
        ["alvo_incompleto"] == 1
    )


@pytest.mark.parametrize(
    "valor",
    [
        -1.0,
        float("nan"),
        float("inf"),
        float("-inf"),
        True,
        "10.0",
    ],
)
def test_rejeita_target_invalido(valor):
    dados = criar_dados()

    dados[0][TARGET] = valor

    with pytest.raises(ValueError):
        preparar_treino(dados, CORTE_TREINO)


@pytest.mark.parametrize(
    "valor",
    [
        -1.0,
        float("nan"),
        float("inf"),
        True,
        "5.0",
    ],
)
def test_rejeita_feature_invalida(valor):
    dados = criar_dados()

    dados[0]["energia_media_mesma_hora_mWh"] = valor

    with pytest.raises(ValueError):
        preparar_treino(dados, CORTE_TREINO)


def test_rejeita_coluna_obrigatoria_ausente():
    dados = criar_dados()

    del dados[0]["energia_media_mesma_hora_mWh"]

    with pytest.raises(ValueError, match="Coluna"):
        preparar_treino(dados, CORTE_TREINO)


def test_rejeita_conjunto_sem_observacoes_elegiveis():
    dados = criar_dados()

    for linha in dados:
        linha["alvo_estado"] = "sem_cobertura"

    with pytest.raises(ValueError, match="elegíveis"):
        preparar_treino(dados, CORTE_TREINO)


# ============================================================
# 4. Separação temporal e prevenção de fuga de informação
# ============================================================


def test_exclui_alvo_avaliado_apos_corte():
    dados = criar_dados()

    dados[0]["alvo_avaliado_em_utc"] = (
        CORTE_TREINO + timedelta(seconds=1)
    ).isoformat()

    treino = preparar_treino(dados, CORTE_TREINO)

    assert len(treino["y"]) == 9

    assert (
        treino["diagnostico"]["motivos_exclusao"]
        ["alvo_avaliado_apos_corte"] == 1
    )


def test_aceita_alvo_avaliado_exatamente_no_corte():
    dados = criar_dados()

    treino = preparar_treino(dados, CORTE_TREINO)

    assert len(treino["y"]) == 10


def test_exclui_intervalo_posterior_ao_corte():
    dados = criar_dados()

    dados[0]["inicio_hora_alvo_utc"] = (
        "2026-11-05T01:00:00+00:00"
    )

    dados[0]["fim_hora_alvo_utc"] = (
        "2026-11-05T02:00:00+00:00"
    )

    treino = preparar_treino(dados, CORTE_TREINO)

    assert len(treino["y"]) == 9

    assert (
        treino["diagnostico"]["motivos_exclusao"]
        ["intervalo_posterior_ao_corte"] == 1
    )


def test_rejeita_alvo_disponivel_antes_do_fim_da_hora():
    dados = criar_dados()

    dados[0]["alvo_avaliado_em_utc"] = (
        "2026-11-03T01:30:00+00:00"
    )

    with pytest.raises(ValueError):
        preparar_treino(dados, CORTE_TREINO)


def test_rejeita_corte_dos_sensores_posterior_a_emissao():
    dados = criar_dados()

    dados[0]["corte_sensores_utc"] = (
        "2026-11-02T20:05:00+00:00"
    )

    with pytest.raises(ValueError):
        preparar_treino(dados, CORTE_TREINO)


def test_rejeita_emissao_posterior_ao_inicio_do_alvo():
    dados = criar_dados()

    dados[0]["emissao_utc"] = (
        "2026-11-03T01:30:00+00:00"
    )

    with pytest.raises(ValueError):
        preparar_treino(dados, CORTE_TREINO)


def test_rejeita_corte_sem_fuso_horario():
    dados = criar_dados()

    corte = datetime(2026, 11, 4, 19, 55)

    with pytest.raises(ValueError, match="fuso"):
        preparar_treino(dados, corte)


def test_rejeita_intervalos_duplicados():
    dados = criar_dados()

    dados.append(deepcopy(dados[0]))

    with pytest.raises(ValueError, match="duplicado"):
        preparar_treino(dados, CORTE_TREINO)


def test_rejeita_mesmo_alvo_com_emissoes_distintas():
    dados = criar_dados()

    repetida = deepcopy(dados[0])

    repetida["emissao_utc"] = (
        "2026-11-01T20:00:00+00:00"
    )

    repetida["corte_sensores_utc"] = (
        "2026-11-01T19:55:00+00:00"
    )

    dados.append(repetida)

    with pytest.raises(ValueError, match="duplicado"):
        preparar_treino(dados, CORTE_TREINO)


def test_ordenacao_cronologica_das_observacoes():
    dados = criar_dados()

    dados.reverse()

    treino = preparar_treino(dados, CORTE_TREINO)

    assert list(treino["X"]["hora_local"]) == list(
        range(1, 11)
    )

    assert list(treino["y"]) == [
        2.0 * hora + 1.0
        for hora in range(1, 11)
    ]


# ============================================================
# 5. Compatibilidade física e energética
# ============================================================


@pytest.mark.parametrize(
    "campo, valor",
    [
        ("no_id", "outro_no"),
        ("divisao", "quarto"),
        ("fuso", "Europe/Zurich"),
        ("tensao_assumida_v", 5.0),
        ("potencia_referencia_mW", 17.9),
        ("origem_energia", "estimativa_pwm_potencia_assumida"),
        ("qa_configuracao_id", "outra_configuracao"),
        ("qa_configuracao_sha256", "b" * 64),
        ("limite_intervalo_segundos", 60),
    ],
)
def test_rejeita_contextos_incompativeis(campo, valor):
    dados = criar_dados()

    dados[1][campo] = valor

    with pytest.raises(ValueError):
        preparar_treino(dados, CORTE_TREINO)


@pytest.mark.parametrize(
    "campo, valor",
    [
        ("alvo_origem_energia", "outra_origem"),
        ("alvo_tensao_assumida_v", 5.0),
        ("alvo_potencia_referencia_mW", 18.5),
        ("alvo_limite_intervalo_segundos", 60),
        ("alvo_configuracao_id", "outra_configuracao"),
        ("alvo_configuracao_sha256", "b" * 64),
        ("alvo_tipo_verificacao", "outra_verificacao"),
    ],
)
def test_rejeita_incompatibilidade_entre_entrada_e_alvo(
    campo,
    valor,
):
    dados = criar_dados()

    dados[0][campo] = valor

    with pytest.raises(ValueError, match="Incompatibilidade"):
        preparar_treino(dados, CORTE_TREINO)


def test_rejeita_ausencia_de_configuracao():
    dados = criar_dados()

    del dados[0]["qa_configuracao_id"]

    with pytest.raises(ValueError):
        preparar_treino(dados, CORTE_TREINO)


# ============================================================
# 6. Preservação e diagnóstico
# ============================================================


def test_preparacao_nao_modifica_dados_originais():
    dados = criar_dados()

    copia = deepcopy(dados)

    preparar_treino(dados, CORTE_TREINO)

    assert dados == copia


def test_diagnostico_contabiliza_exclusoes():
    dados = criar_dados()

    dados[0]["energia_media_mesma_hora_mWh"] = None
    dados[1]["alvo_estado"] = "sem_cobertura"
    dados[2][TARGET] = None

    treino = preparar_treino(dados, CORTE_TREINO)

    diagnostico = treino["diagnostico"]

    assert diagnostico["total_entradas"] == 10
    assert diagnostico["total_utilizadas"] == 7
    assert diagnostico["total_excluidas"] == 3

    assert diagnostico["motivos_exclusao"] == {
        "feature_ausente": 1,
        "alvo_indisponivel": 1,
        "energia_alvo_ausente": 1,
    }


def test_rejeita_conjunto_vazio():
    with pytest.raises(ValueError):
        preparar_treino([], CORTE_TREINO)


# ============================================================
# 7. Treino da Regressão Linear
# ============================================================


def test_treina_regressao_linear():
    dados = criar_dados()

    resultado = treinar_regressao_linear(
        dados,
        CORTE_TREINO,
    )

    assert isinstance(
        resultado["modelo"],
        LinearRegression,
    )

    assert resultado["nome_modelo"] == "regressao_linear"
    assert resultado["target"] == "alvo_energia_mWh"
    assert resultado["unidade"] == "mWh"


def test_regressao_aprende_relacao_linear_conhecida():
    """
    Os dados sintéticos seguem a relação:

        energia = 2 * hora_local + 1

    O modelo deve recuperar os coeficientes conhecidos.
    """

    dados = criar_dados()

    resultado = treinar_regressao_linear(
        dados,
        CORTE_TREINO,
        features=("hora_local",),
    )

    assert resultado["intercecao"] == pytest.approx(1.0)

    assert (
        resultado["coeficientes"]["hora_local"]
        == pytest.approx(2.0)
    )


def test_regressao_utiliza_apenas_features_selecionadas():
    dados = criar_dados()

    resultado = treinar_regressao_linear(
        dados,
        CORTE_TREINO,
    )

    assert resultado["modelo"].n_features_in_ == 2

    assert tuple(
        resultado["modelo"].feature_names_in_
    ) == resultado["features"]

    assert TARGET not in resultado["features"]


def test_regressao_preserva_rastreabilidade():
    dados = criar_dados()

    resultado = treinar_regressao_linear(
        dados,
        CORTE_TREINO,
    )

    assert resultado["contexto"]["no_id"] == "no_teste"
    assert resultado["contexto"]["divisao"] == "sala"
    assert resultado["contexto"]["tensao_assumida_v"] == 3.3

    assert len(resultado["intervalos_treino"]) == 10

    assert (
        resultado["corte_treino_utc"]
        == CORTE_TREINO.isoformat()
    )


def test_treino_nao_modifica_dados_originais():
    dados = criar_dados()

    copia = deepcopy(dados)

    treinar_regressao_linear(
        dados,
        CORTE_TREINO,
    )

    assert dados == copia


def test_regressao_e_reproduzivel():
    dados = criar_dados()

    primeiro = treinar_regressao_linear(
        dados,
        CORTE_TREINO,
    )

    segundo = treinar_regressao_linear(
        dados,
        CORTE_TREINO,
    )

    assert primeiro["intercecao"] == pytest.approx(
        segundo["intercecao"]
    )

    assert primeiro["coeficientes"] == pytest.approx(
        segundo["coeficientes"]
    )


def test_target_posterior_ao_corte_nao_influencia_modelo():
    """
    Uma observação indisponível no corte recebe um valor
    extremo para verificar se influencia o ajuste.
    """

    dados = criar_dados()

    dados[0]["alvo_avaliado_em_utc"] = (
        CORTE_TREINO + timedelta(hours=1)
    ).isoformat()

    dados[0][TARGET] = 1000000.0

    resultado = treinar_regressao_linear(
        dados,
        CORTE_TREINO,
        features=("hora_local",),
    )

    assert resultado["diagnostico"]["total_utilizadas"] == 9

    assert resultado["intercecao"] == pytest.approx(1.0)

    assert (
        resultado["coeficientes"]["hora_local"]
        == pytest.approx(2.0)
    )
    # ============================================================
    # 8. Treino do Random Forest Regressor
    # ============================================================


def test_treina_random_forest():
    """Confirma a criação e o ajuste do estimador."""

    dados = criar_dados()

    resultado = treinar_random_forest(
        dados,
        CORTE_TREINO,
    )

    modelo = resultado["modelo"]

    assert isinstance(modelo, RandomForestRegressor)

    assert resultado["nome_modelo"] == "random_forest_regressor"
    assert resultado["versao_modelo"] == "1.0"
    assert resultado["target"] == TARGET
    assert resultado["unidade"] == "mWh"

    # estimators_ apenas existe após o ajuste.
    assert len(modelo.estimators_) == 100


def test_random_forest_configuracao_aprovada():
    """Verifica os hiperparâmetros definidos para o ensaio."""

    dados = criar_dados()

    resultado = treinar_random_forest(
        dados,
        CORTE_TREINO,
    )

    parametros = resultado["parametros"]

    assert parametros["n_estimators"] == 100
    assert parametros["max_depth"] == 3
    assert parametros["min_samples_leaf"] == 2
    assert parametros["random_state"] == 42
    assert parametros["n_jobs"] == 1

    assert parametros == resultado["modelo"].get_params(
        deep=False
    )


def test_random_forest_respeita_profundidade_maxima():
    """Confirma o limite de profundidade nas árvores ajustadas."""

    dados = criar_dados()

    resultado = treinar_random_forest(
        dados,
        CORTE_TREINO,
    )

    modelo = resultado["modelo"]

    for arvore in modelo.estimators_:
        assert arvore.get_depth() <= 3


def test_random_forest_regista_versoes():
    """Confirma o registo das dependências da experiência."""

    dados = criar_dados()

    resultado = treinar_random_forest(
        dados,
        CORTE_TREINO,
    )

    versoes = resultado["versoes_dependencias"]

    for dependencia in (
        "python",
        "numpy",
        "pandas",
        "scikit_learn",
    ):
        assert dependencia in versoes
        assert isinstance(versoes[dependencia], str)
        assert versoes[dependencia].strip()


def test_random_forest_reutiliza_preparacao_comum():
    """
    Confirma que os dois modelos utilizam as mesmas
    observações elegíveis e as mesmas features.
    """

    dados = criar_dados()

    dados[0]["energia_media_mesma_hora_mWh"] = None
    dados[1]["alvo_estado"] = "sem_cobertura"

    linear = treinar_regressao_linear(
        dados,
        CORTE_TREINO,
    )

    floresta = treinar_random_forest(
        dados,
        CORTE_TREINO,
    )

    assert floresta["features"] == linear["features"]

    assert (
        floresta["features_constantes"]
        == linear["features_constantes"]
    )

    assert (
        floresta["intervalos_treino"]
        == linear["intervalos_treino"]
    )

    assert floresta["diagnostico"] == linear["diagnostico"]
    assert floresta["contexto"] == linear["contexto"]

    assert (
        floresta["corte_treino_utc"]
        == linear["corte_treino_utc"]
    )


def test_random_forest_preserva_ordem_das_features():
    """A ordem das colunas deve coincidir com a do treino."""

    dados = criar_dados()

    resultado = treinar_random_forest(
        dados,
        CORTE_TREINO,
    )

    modelo = resultado["modelo"]

    assert tuple(modelo.feature_names_in_) == resultado["features"]

    assert resultado["features"] == (
        "hora_local",
        "energia_media_mesma_hora_mWh",
    )

    assert modelo.n_features_in_ == 2


def test_random_forest_preserva_entradas_originais():
    """O treino não deve modificar as observações recebidas."""

    dados = criar_dados()
    copia = deepcopy(dados)

    treinar_random_forest(
        dados,
        CORTE_TREINO,
    )

    assert dados == copia


def test_random_forest_e_reproduzivel():
    """
    Verifica a reprodução das previsões com a mesma
    amostra e a mesma semente aleatória.
    """

    dados = criar_dados()

    preparado = preparar_treino(
        dados,
        CORTE_TREINO,
    )

    primeiro = treinar_random_forest(
        dados,
        CORTE_TREINO,
    )

    segundo = treinar_random_forest(
        dados,
        CORTE_TREINO,
    )

    X = preparado["X"]

    previsoes_1 = primeiro["modelo"].predict(X)
    previsoes_2 = segundo["modelo"].predict(X)

    assert previsoes_1 == pytest.approx(previsoes_2)


def test_random_forest_exclui_features_constantes():
    """Confirma a utilização da seleção efetuada no treino."""

    dados = criar_dados()

    resultado = treinar_random_forest(
        dados,
        CORTE_TREINO,
    )

    assert resultado["features_constantes"] == (
        "energia_ultima_hora_mWh",
        "n_horas_mesma_hora",
    )

    for campo in resultado["features_constantes"]:
        assert campo not in resultado["features"]


def test_random_forest_preserva_target_zero():
    """Um consumo energético zero constitui um alvo válido."""

    dados = criar_dados()

    for linha in dados:
        linha[TARGET] = 0.0

    preparado = preparar_treino(
        dados,
        CORTE_TREINO,
    )

    resultado = treinar_random_forest(
        dados,
        CORTE_TREINO,
    )

    previsoes = resultado["modelo"].predict(
        preparado["X"]
    )

    assert len(previsoes) == 10
    assert all(valor == 0.0 for valor in previsoes)


def test_random_forest_rejeita_feature_nao_autorizada():
    """Confirma que o target não pode ser utilizado como entrada."""

    dados = criar_dados()

    with pytest.raises(ValueError, match="não autorizada"):
        treinar_random_forest(
            dados,
            CORTE_TREINO,
            features=("hora_local", TARGET),
        )


def test_random_forest_rejeita_contextos_incompativeis():
    """Impede a mistura de instalações diferentes."""

    dados = criar_dados()

    dados[1]["no_id"] = "outro_no"

    with pytest.raises(ValueError):
        treinar_random_forest(
            dados,
            CORTE_TREINO,
        )


def test_random_forest_nao_aprende_com_alvos_posteriores():
    """
    Um alvo indisponível no corte recebe um valor extremo.

    O modelo deve produzir o mesmo resultado que produziria
    se essa observação estivesse ausente do conjunto de treino.
    """

    dados = criar_dados()

    referencia = deepcopy(dados[1:])

    dados[0]["alvo_avaliado_em_utc"] = (
        CORTE_TREINO + timedelta(seconds=1)
    ).isoformat()

    dados[0][TARGET] = 1000000.0

    primeiro = treinar_random_forest(
        dados,
        CORTE_TREINO,
    )

    segundo = treinar_random_forest(
        referencia,
        CORTE_TREINO,
    )

    preparado = preparar_treino(
        referencia,
        CORTE_TREINO,
    )

    X = preparado["X"]

    assert primeiro["diagnostico"]["total_utilizadas"] == 9

    assert (
        primeiro["diagnostico"]["motivos_exclusao"]
        ["alvo_avaliado_apos_corte"] == 1
    )

    assert (
        primeiro["intervalos_treino"]
        == segundo["intervalos_treino"]
    )

    previsoes_1 = primeiro["modelo"].predict(X)
    previsoes_2 = segundo["modelo"].predict(X)

    assert previsoes_1 == pytest.approx(previsoes_2)