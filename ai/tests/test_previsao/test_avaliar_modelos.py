"""
Testes automáticos da avaliação comum dos modelos energéticos.

Verificam a produção das previsões, a separação temporal,
a associação dos alvos e o cálculo das métricas.

Utilizam exclusivamente dados sintéticos controlados.
"""

import csv
from copy import deepcopy
from datetime import datetime, timedelta, timezone

import pytest

from ai.src.previsao import persistencia
from ai.src.previsao.avaliar_modelos import (
    METODOS,
    _avaliar_intervalos,
    avaliar_modelos,
    exportar_resultados_horarios,
    produzir_previsoes,
)

from ai.src.previsao.treinar_modelos import (
    treinar_regressao_linear,
    treinar_random_forest,
)

from ai.tests.test_previsao.test_baseline import (
    criar_entradas,
    adicionar_hora,
)

from ai.tests.test_previsao.test_treinar_modelos import (
    criar_dados,
    CORTE_TREINO,
)


# ============================================================
# 1. Funções auxiliares e dados sintéticos
# ============================================================


def criar_previsao(energia):
    """
    Constrói uma previsão disponível ou indisponível.

    O valor zero permanece válido.
    """

    if energia is None:
        return {
            "estado": "indisponivel",
            "energia_prevista_mWh": None,
            "motivo": "sem_referencia_historica_elegivel",
        }

    return {
        "estado": "disponivel",
        "energia_prevista_mWh": energia,
        "motivo": None,
    }


def criar_experiencia():
    """
    Cria três intervalos sintéticos com resultados conhecidos.

    Os valores permitem calcular manualmente o MAE de
    cada método e verificar a comparação comum.
    """

    contexto = {
        "no_id": "no_teste",
        "divisao": "sala",
        "fuso": "Europe/Lisbon",
        "origem_energia": "corrente_medida_tensao_assumida",
        "tensao_assumida_v": 3.3,
        "potencia_referencia_mW": None,
        "limite_intervalo_segundos": 30,
        "qa_configuracao_id": "configuracao_teste_v1",
        "qa_configuracao_sha256": "a" * 64,
    }

    resultado = {
        "contexto": contexto,
        "qa_tipo_verificacao": "confirmacao_retrospetiva",
        "features": (
            "hora_local",
            "energia_media_mesma_hora_mWh",
        ),
        "emissao_utc": "2026-11-04T20:00:00+00:00",
        "data_alvo_local": "2026-11-05",
        "unidade": "mWh",
        "previsoes": [],
    }

    alvos = []

    # Valores definidos manualmente para permitir
    # a confirmação independente dos erros absolutos.
    valores = [
        # Alvo, Baseline, Regressão Linear, Random Forest
        (2.0, 1.0, 3.0, 2.0),
        (4.0, 6.0, 4.0, 5.0),
        (6.0, 3.0, 8.0, 7.0),
    ]

    for hora, (alvo, base, linear, floresta) in enumerate(valores):

        inicio = datetime(
            2026, 11, 5, hora,
            tzinfo=timezone.utc,
        )

        fim = inicio + timedelta(hours=1)

        identificacao = {
            "no_id": "no_teste",
            "divisao": "sala",
            "inicio_hora_alvo_utc": inicio.isoformat(),
            "fim_hora_alvo_utc": fim.isoformat(),
        }

        resultado["previsoes"].append({
            **identificacao,
            "fuso": "Europe/Lisbon",
            "emissao_utc": resultado["emissao_utc"],
            "data_alvo_local": resultado["data_alvo_local"],
            "hora_local": hora,
            "metodos": {
                "baseline": criar_previsao(base),
                "regressao_linear": criar_previsao(linear),
                "random_forest_regressor": criar_previsao(floresta),
            },
        })

        alvos.append({
            **identificacao,
            "alvo_estado": "disponivel",
            "alvo_energia_mWh": alvo,
            "alvo_segundos_integrados": 3600,
            "alvo_segundos_excluidos": 0,
            "alvo_segundos_sem_intervalo": 0,
            "alvo_cobertura_proporcao": 1.0,
            "alvo_avaliado_em_utc": "2026-11-06T19:55:00+00:00",
            "alvo_origem_energia": contexto["origem_energia"],
            "alvo_tensao_assumida_v": 3.3,
            "alvo_potencia_referencia_mW": None,
            "alvo_limite_intervalo_segundos": 30,
            "alvo_configuracao_id": contexto["qa_configuracao_id"],
            "alvo_configuracao_sha256": contexto[
                "qa_configuracao_sha256"
            ],
            "alvo_tipo_verificacao": "confirmacao_retrospetiva",
        })

    return resultado, alvos


@pytest.fixture(scope="module")
def modelos_treinados():
    """
    Ajusta os dois modelos uma única vez para os testes
    de integração deste módulo.
    """

    dados = criar_dados()

    linear = treinar_regressao_linear(
        dados,
        CORTE_TREINO,
    )

    floresta = treinar_random_forest(
        dados,
        CORTE_TREINO,
    )

    return linear, floresta


def criar_validacao():
    """
    Prepara entradas compatíveis com o contexto energético
    dos modelos sintéticos de treino.
    """

    entradas = criar_entradas(
        data_emissao="2026-11-04",
    )

    for linha in entradas["linhas"]:

        linha.update({
            "origem_energia": "corrente_medida_tensao_assumida",
            "tensao_assumida_v": 3.3,
            "potencia_referencia_mW": None,
            "energia_media_mesma_hora_mWh": (
                float(linha["hora_local"] ** 2)
            ),
        })

    # Acrescentar uma referência histórica completa
    # para cada hora local.
    for hora in range(24):

        adicionar_hora(
            entradas,
            f"2026-11-03T{hora:02d}:00:00+00:00",
            float(hora ** 2),
        )

    return entradas


# ============================================================
# 2. Produção das previsões
# ============================================================


def test_produz_previsoes_dos_tres_metodos(modelos_treinados):
    entradas = criar_validacao()
    linear, floresta = modelos_treinados

    resultado = produzir_previsoes(
        entradas,
        linear,
        floresta,
    )

    assert len(resultado["previsoes"]) == 24

    for linha in resultado["previsoes"]:
        assert set(linha["metodos"]) == set(METODOS)

        for metodo in METODOS:
            previsao = linha["metodos"][metodo]

            assert previsao["estado"] == "disponivel"
            assert previsao["energia_prevista_mWh"] is not None


def test_preserva_ordem_das_features(modelos_treinados):
    entradas = criar_validacao()
    linear, floresta = modelos_treinados

    resultado = produzir_previsoes(
        entradas,
        linear,
        floresta,
    )

    assert resultado["features"] == linear["features"]
    assert resultado["features"] == floresta["features"]


def test_features_constantes_nao_sao_obrigatorias(
    modelos_treinados,
):
    """
    As duas features excluídas no treino não existem
    nas entradas sintéticas de validação.
    """

    entradas = criar_validacao()
    linear, floresta = modelos_treinados

    for linha in entradas["linhas"]:
        assert "energia_ultima_hora_mWh" not in linha
        assert "n_horas_mesma_hora" not in linha

    resultado = produzir_previsoes(
        entradas,
        linear,
        floresta,
    )

    for linha in resultado["previsoes"]:
        assert (
            linha["metodos"]["regressao_linear"]["estado"]
            == "disponivel"
        )

        assert (
            linha["metodos"]["random_forest_regressor"]["estado"]
            == "disponivel"
        )


def test_feature_selecionada_ausente_preserva_indisponibilidade(
    modelos_treinados,
):
    entradas = criar_validacao()
    linear, floresta = modelos_treinados

    entradas["linhas"][0]["energia_media_mesma_hora_mWh"] = None

    resultado = produzir_previsoes(
        entradas,
        linear,
        floresta,
    )

    primeira = resultado["previsoes"][0]["metodos"]

    for metodo in (
        "regressao_linear",
        "random_forest_regressor",
    ):
        assert primeira[metodo]["estado"] == "indisponivel"
        assert primeira[metodo]["energia_prevista_mWh"] is None
        assert primeira[metodo]["motivo"] == "feature_ausente"

    # O baseline continua a utilizar a referência histórica
    # disponível nos resumos independentes.
    assert primeira["baseline"]["estado"] == "disponivel"


def test_feature_zero_permanece_valida(modelos_treinados):
    entradas = criar_validacao()
    linear, floresta = modelos_treinados

    entradas["linhas"][0]["energia_media_mesma_hora_mWh"] = 0.0

    resultado = produzir_previsoes(
        entradas,
        linear,
        floresta,
    )

    primeira = resultado["previsoes"][0]["metodos"]

    assert primeira["regressao_linear"]["estado"] == "disponivel"

    assert (
        primeira["random_forest_regressor"]["estado"]
        == "disponivel"
    )


def test_rejeita_alvos_futuros_na_producao(modelos_treinados):
    entradas = criar_validacao()
    linear, floresta = modelos_treinados

    entradas["linhas"][0]["alvo_energia_mWh"] = 100.0

    with pytest.raises(ValueError, match="alvos futuros"):
        produzir_previsoes(
            entradas,
            linear,
            floresta,
        )


def test_producao_preserva_entradas(modelos_treinados):
    entradas = criar_validacao()
    copia = deepcopy(entradas)

    linear, floresta = modelos_treinados

    produzir_previsoes(
        entradas,
        linear,
        floresta,
    )

    assert entradas == copia


def test_rejeita_ordem_incompativel_das_features(
    modelos_treinados,
):
    entradas = criar_validacao()

    linear, floresta = deepcopy(modelos_treinados)

    ordem_invertida = tuple(reversed(linear["features"]))

    linear["features"] = ordem_invertida
    floresta["features"] = ordem_invertida

    with pytest.raises(ValueError, match="Ordem"):
        produzir_previsoes(
            entradas,
            linear,
            floresta,
        )


def test_rejeita_modelos_com_treinos_diferentes(
    modelos_treinados,
):
    entradas = criar_validacao()

    linear, floresta = deepcopy(modelos_treinados)

    floresta["intervalos_treino"] = (
        floresta["intervalos_treino"][:-1]
    )

    with pytest.raises(ValueError, match="Treinos incompatíveis"):
        produzir_previsoes(
            entradas,
            linear,
            floresta,
        )


def test_rejeita_treino_posterior_ao_corte_de_previsao(
    modelos_treinados,
):
    entradas = criar_validacao()

    linear, floresta = deepcopy(modelos_treinados)

    for treino in (linear, floresta):
        treino["corte_treino_utc"] = (
            "2026-11-04T20:05:00+00:00"
        )

    with pytest.raises(ValueError, match="posterior ao corte"):
        produzir_previsoes(
            entradas,
            linear,
            floresta,
        )


# ============================================================
# 3. Verificação matemática do MAE
# ============================================================


def test_calcula_mae_conhecido():
    resultado, alvos = criar_experiencia()

    avaliacao = avaliar_modelos(resultado, alvos)
    metricas = avaliacao["metricas"]

    # Baseline: (1 + 2 + 3) / 3 = 2.
    assert metricas["baseline"]["mae_individual_mWh"] == (
        pytest.approx(2.0)
    )

    # Regressão Linear: (1 + 0 + 2) / 3 = 1.
    assert metricas["regressao_linear"]["mae_individual_mWh"] == (
        pytest.approx(1.0)
    )

    # Random Forest: (0 + 1 + 1) / 3 = 2/3.
    assert (
        metricas["random_forest_regressor"]["mae_individual_mWh"]
        == pytest.approx(2 / 3)
    )

    assert avaliacao["intervalos_comuns"] == 3
    assert avaliacao["cobertura_comum"] == 1.0


def test_mae_zero_quando_previsoes_sao_exatas():
    resultado, alvos = criar_experiencia()

    for linha, alvo in zip(
        resultado["previsoes"],
        alvos,
        strict=True,
    ):
        for metodo in METODOS:
            linha["metodos"][metodo] = criar_previsao(
                alvo["alvo_energia_mWh"]
            )

    avaliacao = avaliar_modelos(resultado, alvos)

    for metodo in METODOS:
        metricas = avaliacao["metricas"][metodo]

        assert metricas["mae_individual_mWh"] == 0.0
        assert metricas["mae_comum_mWh"] == 0.0


def test_energia_zero_e_um_par_valido():
    resultado, alvos = criar_experiencia()

    alvos[0]["alvo_energia_mWh"] = 0.0

    resultado["previsoes"][0]["metodos"]["baseline"] = (
        criar_previsao(0.0)
    )

    avaliacao = avaliar_modelos(resultado, alvos)

    assert avaliacao["intervalos_comuns"] == 3

    assert (
        avaliacao["detalhes"][0]["metodos"]["baseline"]
        ["erro_absoluto_mWh"] == 0.0
    )


def test_previsoes_negativas_sao_incluidas_no_mae():
    resultado, alvos = criar_experiencia()

    resultado["previsoes"][0]["metodos"]["regressao_linear"] = (
        criar_previsao(-2.0)
    )

    avaliacao = avaliar_modelos(resultado, alvos)

    metricas = avaliacao["metricas"]["regressao_linear"]

    # Erros absolutos: |2 - (-2)|, |4 - 4| e |6 - 8|.
    # MAE = (4 + 0 + 2) / 3 = 2.
    assert metricas["mae_individual_mWh"] == pytest.approx(2.0)
    assert metricas["mae_comum_mWh"] == pytest.approx(2.0)

    assert metricas["previsoes_negativas"] == 1
    assert metricas["negativas_incluidas_mae_individual"] == 1
    assert metricas["negativas_incluidas_mae_comum"] == 1
    assert metricas["minimo_previsto_mWh"] == -2.0


# ============================================================
# 4. Ausências e comparação sobre intervalos comuns
# ============================================================


def test_comparacao_utiliza_apenas_intervalos_comuns():
    resultado, alvos = criar_experiencia()

    # O baseline fica indisponível no primeiro intervalo.
    resultado["previsoes"][0]["metodos"]["baseline"] = (
        criar_previsao(None)
    )

    avaliacao = avaliar_modelos(resultado, alvos)

    metricas = avaliacao["metricas"]

    assert avaliacao["intervalos_comuns"] == 2

    assert avaliacao["cobertura_comum"] == pytest.approx(2 / 3)

    assert metricas["baseline"]["pares_validos"] == 2
    assert metricas["regressao_linear"]["pares_validos"] == 3
    assert metricas["random_forest_regressor"]["pares_validos"] == 3

    # O Random Forest possui erros individuais de 0, 1 e 1.
    # Na comparação comum ficam apenas os erros 1 e 1.
    assert (
        metricas["random_forest_regressor"]["mae_individual_mWh"]
        == pytest.approx(2 / 3)
    )

    assert (
        metricas["random_forest_regressor"]["mae_comum_mWh"]
        == pytest.approx(1.0)
    )

    assert len(avaliacao["intervalos_fora_comparacao"]) == 1


def test_preserva_motivo_da_indisponibilidade():
    resultado, alvos = criar_experiencia()

    resultado["previsoes"][0]["metodos"]["baseline"] = (
        criar_previsao(None)
    )

    avaliacao = avaliar_modelos(resultado, alvos)

    motivo = "sem_referencia_historica_elegivel"

    assert (
        avaliacao["metricas"]["baseline"]
        ["motivos_exclusao"][motivo] == 1
    )

    assert (
        avaliacao["intervalos_fora_comparacao"][0]
        ["motivos"]["baseline"] == motivo
    )


def test_sem_pares_devolve_mae_indisponivel():
    resultado, alvos = criar_experiencia()

    for linha in resultado["previsoes"]:
        for metodo in METODOS:
            linha["metodos"][metodo] = criar_previsao(None)

    avaliacao = avaliar_modelos(resultado, alvos)

    assert avaliacao["intervalos_comuns"] == 0
    assert avaliacao["cobertura_comum"] == 0.0

    for metodo in METODOS:
        metricas = avaliacao["metricas"][metodo]

        assert metricas["mae_individual_mWh"] is None
        assert metricas["mae_comum_mWh"] is None
        assert metricas["pares_validos"] == 0
        assert metricas["minimo_previsto_mWh"] is None


def test_sem_intersecao_preserva_metricas_individuais():
    resultado, alvos = criar_experiencia()

    # Cada método fica indisponível num intervalo diferente.
    for indice, metodo in enumerate(METODOS):
        resultado["previsoes"][indice]["metodos"][metodo] = (
            criar_previsao(None)
        )

    avaliacao = avaliar_modelos(resultado, alvos)

    assert avaliacao["intervalos_comuns"] == 0
    assert avaliacao["cobertura_comum"] == 0.0

    for metodo in METODOS:
        metricas = avaliacao["metricas"][metodo]

        assert metricas["pares_validos"] == 2
        assert metricas["mae_individual_mWh"] is not None
        assert metricas["mae_comum_mWh"] is None


def test_ausencia_de_alvos_preserva_previsoes():
    resultado, _ = criar_experiencia()

    avaliacao = avaliar_modelos(resultado, [])

    assert avaliacao["alvos_validos"] == 0
    assert avaliacao["intervalos_comuns"] == 0

    for metodo in METODOS:
        metricas = avaliacao["metricas"][metodo]

        assert metricas["previsoes_disponiveis"] == 3
        assert metricas["pares_validos"] == 0
        assert metricas["mae_individual_mWh"] is None
        assert metricas["motivos_exclusao"]["alvo_ausente"] == 3


def test_alvo_parcial_e_excluido():
    resultado, alvos = criar_experiencia()

    alvos[0]["alvo_estado"] = "cobertura_parcial"
    alvos[0]["alvo_energia_mWh"] = None

    avaliacao = avaliar_modelos(resultado, alvos)

    assert avaliacao["alvos_validos"] == 2
    assert avaliacao["intervalos_comuns"] == 2

    for metodo in METODOS:
        assert avaliacao["metricas"][metodo]["pares_validos"] == 2


@pytest.mark.parametrize(
    "campo, valor",
    [
        ("alvo_segundos_integrados", 3599),
        ("alvo_segundos_excluidos", 15),
        ("alvo_segundos_sem_intervalo", 30),
        ("alvo_cobertura_proporcao", 0.99),
    ],
)
def test_rejeita_cobertura_incompleta_na_metrica(campo, valor):
    resultado, alvos = criar_experiencia()

    alvos[0][campo] = valor

    avaliacao = avaliar_modelos(resultado, alvos)

    assert avaliacao["intervalos_comuns"] == 2

    for metodo in METODOS:
        assert (
            avaliacao["metricas"][metodo]
            ["motivos_exclusao"]["alvo_incompleto"] == 1
        )


# ============================================================
# 5. Associação temporal e compatibilidade
# ============================================================


def test_associacao_independente_da_ordem_dos_alvos():
    resultado, alvos = criar_experiencia()

    primeiro = avaliar_modelos(resultado, alvos)

    alvos.reverse()

    segundo = avaliar_modelos(resultado, alvos)

    assert primeiro == segundo


def test_rejeita_alvos_duplicados():
    resultado, alvos = criar_experiencia()

    alvos.append(deepcopy(alvos[0]))

    with pytest.raises(ValueError, match="duplicado"):
        avaliar_modelos(resultado, alvos)


def test_rejeita_previsoes_duplicadas():
    resultado, alvos = criar_experiencia()

    resultado["previsoes"].append(
        deepcopy(resultado["previsoes"][0])
    )

    with pytest.raises(ValueError, match="duplicado"):
        avaliar_modelos(resultado, alvos)


def test_rejeita_intervalo_alvo_exterior():
    resultado, alvos = criar_experiencia()

    alvos[0]["inicio_hora_alvo_utc"] = (
        "2026-11-06T00:00:00+00:00"
    )

    alvos[0]["fim_hora_alvo_utc"] = (
        "2026-11-06T01:00:00+00:00"
    )

    with pytest.raises(ValueError, match="exteriores"):
        avaliar_modelos(resultado, alvos)


@pytest.mark.parametrize(
    "campo, valor",
    [
        ("no_id", "outro_no"),
        ("divisao", "quarto"),
        ("alvo_origem_energia", "estimativa_pwm_potencia_assumida"),
        ("alvo_tensao_assumida_v", 5.0),
        ("alvo_potencia_referencia_mW", 17.9),
        ("alvo_limite_intervalo_segundos", 60),
        ("alvo_configuracao_id", "outra_configuracao"),
        ("alvo_configuracao_sha256", "b" * 64),
        ("alvo_tipo_verificacao", "outra_verificacao"),
    ],
)
def test_rejeita_alvos_incompativeis(campo, valor):
    resultado, alvos = criar_experiencia()

    alvos[0][campo] = valor

    with pytest.raises(ValueError):
        avaliar_modelos(resultado, alvos)


def test_rejeita_alvo_avaliado_antes_do_fim():
    resultado, alvos = criar_experiencia()

    alvos[0]["alvo_avaliado_em_utc"] = (
        "2026-11-05T00:30:00+00:00"
    )

    with pytest.raises(ValueError, match="antes do fim"):
        avaliar_modelos(resultado, alvos)


def test_rejeita_timestamp_sem_fuso():
    resultado, alvos = criar_experiencia()

    alvos[0]["inicio_hora_alvo_utc"] = (
        "2026-11-05T00:00:00"
    )

    with pytest.raises(ValueError, match="fuso"):
        avaliar_modelos(resultado, alvos)


def test_associa_instantes_equivalentes_com_fusos_diferentes():
    resultado, alvos = criar_experiencia()

    # Os instantes representam o mesmo intervalo em UTC.
    alvos[0]["inicio_hora_alvo_utc"] = (
        "2026-11-05T01:00:00+01:00"
    )

    alvos[0]["fim_hora_alvo_utc"] = (
        "2026-11-05T02:00:00+01:00"
    )

    avaliacao = avaliar_modelos(resultado, alvos)

    assert avaliacao["intervalos_comuns"] == 3


# ============================================================
# 6. Integridade dos resultados
# ============================================================


@pytest.mark.parametrize(
    "valor",
    [
        float("nan"),
        float("inf"),
        float("-inf"),
        True,
        "10.0",
    ],
)
def test_rejeita_previsao_disponivel_com_valor_invalido(valor):
    resultado, alvos = criar_experiencia()

    previsao = resultado["previsoes"][0]["metodos"]["baseline"]

    previsao["energia_prevista_mWh"] = valor

    with pytest.raises(ValueError):
        avaliar_modelos(resultado, alvos)


def test_rejeita_previsao_indisponivel_com_energia():
    resultado, alvos = criar_experiencia()

    previsao = resultado["previsoes"][0]["metodos"]["baseline"]

    previsao["estado"] = "indisponivel"
    previsao["motivo"] = "sem_historico"
    previsao["energia_prevista_mWh"] = 0.0

    with pytest.raises(ValueError):
        avaliar_modelos(resultado, alvos)


def test_rejeita_indisponibilidade_sem_motivo():
    resultado, alvos = criar_experiencia()

    previsao = resultado["previsoes"][0]["metodos"]["baseline"]

    previsao["estado"] = "indisponivel"
    previsao["energia_prevista_mWh"] = None
    previsao["motivo"] = None

    with pytest.raises(ValueError):
        avaliar_modelos(resultado, alvos)


def test_rejeita_energia_alvo_negativa():
    resultado, alvos = criar_experiencia()

    alvos[0]["alvo_energia_mWh"] = -1.0

    with pytest.raises(ValueError):
        avaliar_modelos(resultado, alvos)


def test_rejeita_unidade_incompativel():
    resultado, alvos = criar_experiencia()

    resultado["unidade"] = "kWh"

    with pytest.raises(ValueError):
        avaliar_modelos(resultado, alvos)


def test_avaliacao_preserva_dados_originais():
    resultado, alvos = criar_experiencia()

    copia_resultado = deepcopy(resultado)
    copia_alvos = deepcopy(alvos)

    avaliar_modelos(resultado, alvos)

    assert resultado == copia_resultado
    assert alvos == copia_alvos


# Exportação local. Só são usados dados sintéticos e uma pasta temporária.


@pytest.fixture
def destino_csv(tmp_path, monkeypatch):
    pasta = tmp_path / "ai" / "outputs"
    pasta.mkdir(parents=True)
    monkeypatch.setattr(persistencia, "RAIZ", tmp_path)

    def consultar_git(*args, relativo):
        assert relativo == "ai/outputs/horas.csv"
        return {("ls-files", "--error-unmatch"): 1, ("check-ignore", "-q"): 0}[args]

    monkeypatch.setattr(persistencia, "_git", consultar_git)
    return pasta / "horas.csv"


def test_csv_preserva_pares_motivos_e_entrada(destino_csv):
    previsoes, alvos = criar_experiencia()
    primeira, segunda, terceira = previsoes["previsoes"]
    alvos[0]["alvo_energia_mWh"] = 0
    primeira["metodos"]["baseline"] = criar_previsao(0)
    negativa = -0.216713381234567
    primeira["metodos"]["regressao_linear"] = criar_previsao(negativa)
    segunda["metodos"]["baseline"] = criar_previsao(None)
    alvos[2]["alvo_estado"] = "cobertura_parcial"
    avaliacao = avaliar_modelos(previsoes, alvos[::-1])
    original = deepcopy(avaliacao)

    texto = exportar_resultados_horarios(avaliacao, experiencia="ensaio, A")
    assert not destino_csv.exists()
    criado = exportar_resultados_horarios(avaliacao, destino_csv, experiencia="ensaio, A")
    assert criado == destino_csv
    assert criado.read_bytes() == texto.encode("utf-8")
    assert avaliacao == original
    with destino_csv.open(encoding="utf-8", newline="") as f:
        linhas = list(csv.DictReader(f))

    assert len(linhas) == 9
    indice = {(l["inicio_hora_alvo_utc"], l["metodo"]): l for l in linhas}
    for hora in original["detalhes"]:
        for metodo in METODOS:
            linha = indice[hora["inicio_hora_alvo_utc"], metodo]
            assert linha["experiencia"] == "ensaio, A"
            assert (linha["no_id"], linha["divisao"]) == ("no_teste", "sala")
            assert linha["emissao_utc"] == original["emissao_utc"]
            assert linha["fim_hora_alvo_utc"] == hora["fim_hora_alvo_utc"]
            assert linha["fuso"] == "Europe/Lisbon"
            assert linha["unidade"] == "mWh"
            assert linha["comparacao_comum"] == str(hora["comparacao_comum"])

    zero = indice[primeira["inicio_hora_alvo_utc"], "baseline"]
    assert float(zero["energia_prevista_mWh"]) == float(zero["alvo_energia_mWh"]) == 0
    assert float(zero["erro_absoluto_mWh"]) == 0
    assert zero["par_valido"] == "True"
    linear = indice[primeira["inicio_hora_alvo_utc"], "regressao_linear"]
    assert float(linear["energia_prevista_mWh"]) == negativa
    assert float(linear["erro_absoluto_mWh"]) == original["detalhes"][0][
        "metodos"
    ]["regressao_linear"]["erro_absoluto_mWh"]

    falta = indice[segunda["inicio_hora_alvo_utc"], "baseline"]
    assert falta["estado_previsao"] == "indisponivel"
    assert falta["energia_prevista_mWh"] == falta["erro_absoluto_mWh"] == ""
    assert falta["motivo_exclusao"] == "sem_referencia_historica_elegivel"
    assert falta["par_valido"] == "False"
    individual = indice[segunda["inicio_hora_alvo_utc"], "regressao_linear"]
    assert individual["par_valido"] == "True"
    assert individual["comparacao_comum"] == "False"

    parcial = indice[terceira["inicio_hora_alvo_utc"], "baseline"]
    assert parcial["estado_previsao"] == "disponivel"
    assert parcial["alvo_energia_mWh"] == parcial["erro_absoluto_mWh"] == ""
    assert parcial["motivo_alvo"] == parcial["motivo_exclusao"] == "cobertura_parcial"
    assert parcial["par_valido"] == "False"


def test_csv_so_rf_sem_comparacao_nem_metodos_ficticios(destino_csv):
    resultado, alvos = criar_experiencia()
    rf = "random_forest_regressor"
    for hora in resultado["previsoes"]:
        hora["metodos"] = {rf: hora["metodos"][rf]}

    with pytest.raises(ValueError, match="Conjunto de métodos"):
        avaliar_modelos(resultado, alvos)
    detalhes, *_ = _avaliar_intervalos(resultado, alvos, (rf,))
    exportar_resultados_horarios({**resultado, "detalhes": detalhes}, destino_csv)
    with destino_csv.open(encoding="utf-8", newline="") as f:
        linhas = list(csv.DictReader(f))
    assert len(linhas) == len(detalhes)
    assert all(l["metodo"] == rf and l["comparacao_comum"] == "" for l in linhas)
    assert all(l["experiencia"] == l["ambito_energia"] == "" for l in linhas)


def test_csv_emissoes_distintas_e_hora_local_repetida(destino_csv):
    previsoes, alvos = criar_experiencia()
    for i, (hora, alvo) in enumerate(zip(previsoes["previsoes"], alvos, strict=True)):
        instante = datetime(2026, 10, 25, i, tzinfo=timezone.utc)
        for registo in (hora, alvo):
            registo["inicio_hora_alvo_utc"] = instante.isoformat()
            registo["fim_hora_alvo_utc"] = (instante + timedelta(hours=1)).isoformat()
        hora["hora_local"] = (1, 1, 2)[i]
        hora["data_alvo_local"] = previsoes["data_alvo_local"] = "2026-10-25"
        hora["emissao_utc"] = previsoes["emissao_utc"] = "2026-10-24T19:00:00+00:00"
    a = avaliar_modelos(previsoes, alvos)
    b = avaliar_modelos(*criar_experiencia())
    exportar_resultados_horarios([a, b], destino_csv)
    with destino_csv.open(encoding="utf-8", newline="") as f:
        linhas = list(csv.DictReader(f))
    assert len(linhas) == 18
    assert {l["emissao_utc"] for l in linhas} == {a["emissao_utc"], b["emissao_utc"]}
    repetidas = {l["inicio_hora_alvo_utc"] for l in linhas
                 if l["data_alvo_local"] == "2026-10-25" and l["hora_local"] == "1"}
    assert len(repetidas) == 2


def test_csv_preserva_ficheiro_existente(destino_csv):
    destino_csv.write_bytes(b"preservar")
    with pytest.raises(FileExistsError):
        exportar_resultados_horarios(avaliar_modelos(*criar_experiencia()), destino_csv)
    assert destino_csv.read_bytes() == b"preservar"


def test_csv_recusa_duplicados_e_destino_exterior(destino_csv):
    avaliacao = avaliar_modelos(*criar_experiencia())
    with pytest.raises(ValueError, match="duplicados"):
        exportar_resultados_horarios([avaliacao, avaliacao], destino_csv)
    fora = destino_csv.parent.parent / "fora.csv"
    with pytest.raises(ValueError, match="outputs"):
        exportar_resultados_horarios(avaliacao, fora)
    assert not destino_csv.exists() and not fora.exists()


@pytest.mark.parametrize("codigos", [(0,), (1, 1), (1, 128)])
def test_csv_recusa_destino_sem_protecao(destino_csv, monkeypatch, codigos):
    respostas = iter(codigos)
    monkeypatch.setattr(persistencia, "_git", lambda *a, **k: next(respostas))
    with pytest.raises(PermissionError):
        exportar_resultados_horarios(avaliar_modelos(*criar_experiencia()), destino_csv)
    assert not destino_csv.exists()
