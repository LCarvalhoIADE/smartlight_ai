"""
Preparação e treino dos modelos de regressão do SmartLight AI.

Este módulo recebe dados previamente preparados e associados
aos alvos energéticos pelos módulos da Fase 1.

Responsabilidades:
- Selecionar exclusivamente os preditores autorizados.
- Respeitar a disponibilidade temporal dos alvos de treino.
- Excluir observações sem dados suficientes.
- Identificar features constantes no treino.
- Ajustar os modelos de regressão.

Não realiza aquisições, alterações aos históricos ou exportações.
"""

import math
import platform

from collections import Counter
from datetime import datetime, timezone

import numpy as np
import pandas as pd
import sklearn

from sklearn.ensemble import RandomForestRegressor
from sklearn.linear_model import LinearRegression


# ============================================================
# 1. Definição das variáveis autorizadas
# ============================================================

FEATURES_CANDIDATAS = (
    "hora_local",
    "energia_ultima_hora_mWh",
    "energia_media_mesma_hora_mWh",
    "n_horas_mesma_hora",
)

# A meteorologia exige seleção explícita. Os valores por omissão
# e a ordem dos preditores dos ensaios anteriores mantêm-se.
FEATURES_METEO = ("meteo_cloud_cover", "meteo_shortwave_radiation")
FEATURES_AUTORIZADAS = FEATURES_CANDIDATAS + FEATURES_METEO

TARGET = "alvo_energia_mWh"


# Estes campos identificam o contexto elétrico da experiência.
# São utilizados para controlo e nunca como preditores.
CAMPOS_CONTEXTO = (
    "no_id",
    "divisao",
    "fuso",
    "origem_energia",
    "tensao_assumida_v",
    "potencia_referencia_mW",
    "limite_intervalo_segundos",
    "qa_configuracao_id",
    "qa_configuracao_sha256",
)


# ============================================================
# 2. Funções auxiliares de validação
# ============================================================


def _numero_valido(valor):
    """Aceita números finitos, excluindo valores booleanos."""

    return (
        isinstance(valor, (int, float))
        and not isinstance(valor, bool)
        and math.isfinite(valor)
    )


def _instante_utc(valor):
    """Normaliza um instante com fuso horário para UTC."""

    if isinstance(valor, str):
        try:
            valor = datetime.fromisoformat(valor)
        except ValueError:
            raise ValueError(
                "Instante temporal inválido."
            ) from None

    if not isinstance(valor, datetime):
        raise ValueError("É necessário um instante temporal válido.")

    if valor.tzinfo is None or valor.utcoffset() is None:
        raise ValueError("O instante deve incluir o fuso horário.")

    return valor.astimezone(timezone.utc)


def _identificar_intervalo(linha):
    """Identifica inequivocamente uma observação energética."""

    return (
        linha["no_id"],
        linha["divisao"],
        _instante_utc(linha["inicio_hora_alvo_utc"]),
        _instante_utc(linha["fim_hora_alvo_utc"]),
    )


def _obter_contexto(linha):
    """Extrai os metadados necessários ao controlo da experiência."""

    contexto = {}

    for campo in CAMPOS_CONTEXTO:
        if campo not in linha:
            raise ValueError(
                f"Campo de contexto ausente: {campo}."
            )

        contexto[campo] = linha[campo]

    for campo in (
        "no_id",
        "divisao",
        "fuso",
        "origem_energia",
        "qa_configuracao_id",
        "qa_configuracao_sha256",
    ):
        valor = contexto[campo]

        if not isinstance(valor, str) or not valor.strip():
            raise ValueError(
                f"Identificação inválida: {campo}."
            )

    return contexto


def _validar_compatibilidade_alvo(linha):
    """
    Confirma que a entrada e o alvo representam o mesmo
    contexto físico e a mesma referência energética.
    """

    correspondencias = (
        ("origem_energia", "alvo_origem_energia"),
        ("tensao_assumida_v", "alvo_tensao_assumida_v"),
        ("potencia_referencia_mW", "alvo_potencia_referencia_mW"),
        ("limite_intervalo_segundos", "alvo_limite_intervalo_segundos"),
        ("qa_configuracao_id", "alvo_configuracao_id"),
        ("qa_configuracao_sha256", "alvo_configuracao_sha256"),
        ("qa_tipo_verificacao", "alvo_tipo_verificacao"),
    )

    for entrada, alvo in correspondencias:
        if entrada not in linha or alvo not in linha:
            raise ValueError(
                f"Metadados de compatibilidade ausentes: {alvo}."
            )

        if linha[entrada] != linha[alvo]:
            raise ValueError(
                f"Incompatibilidade entre entrada e alvo: {alvo}."
            )


def _validar_features(features):
    """
    Impede a inclusão de alvos futuros ou campos de controlo
    entre as variáveis utilizadas pelo modelo.
    """

    if not isinstance(features, (list, tuple)) or not features:
        raise ValueError("A lista de features está vazia ou inválida.")

    if len(features) != len(set(features)):
        raise ValueError("Existem features duplicadas.")

    for campo in features:
        if campo not in FEATURES_AUTORIZADAS:
            raise ValueError(
                f"Feature não autorizada: {campo}."
            )

    return tuple(features)


# ============================================================
# 3. Preparação das observações
# ============================================================


def preparar_treino(
    linhas,
    corte_treino,
    features=FEATURES_CANDIDATAS,
    *,
    motivo_exclusao=None,
):
    """
    Prepara os preditores e o target para treino.

    Parâmetros
    ----------
    linhas:
        Linhas associadas produzidas pela Fase 1.

    corte_treino:
        Instante máximo até ao qual os alvos de treino
        podem estar disponíveis.

    features:
        Conjunto de preditores autorizados.

    motivo_exclusao:
        Regra adicional da experiência, aplicada apenas depois de
        verificar a disponibilidade temporal e a qualidade do alvo.

    Retorno
    -------
    dict:
        Matriz de preditores, target, identificação dos
        intervalos, contexto e diagnóstico da preparação.

    As features constantes são identificadas exclusivamente
    nas observações de treino utilizáveis.
    """

    if not isinstance(linhas, (list, tuple)) or not linhas:
        raise ValueError("Não existem observações para treino.")

    features = _validar_features(features)
    corte = _instante_utc(corte_treino)

    if not isinstance(linhas[0], dict):
        raise ValueError("Observação de treino inválida.")

    contexto = _obter_contexto(linhas[0])

    registos = []
    exclusoes = Counter()
    intervalos_vistos = set()

    for linha in linhas:

        if not isinstance(linha, dict):
            raise ValueError("Observação de treino inválida.")

        if _obter_contexto(linha) != contexto:
            raise ValueError(
                "O treino contém contextos físicos incompatíveis."
            )

        _validar_compatibilidade_alvo(linha)

        intervalo = _identificar_intervalo(linha)

        # O mesmo alvo não pode ser contado repetidamente
        # através de diferentes emissões.
        if intervalo in intervalos_vistos:
            raise ValueError(
                "Intervalo alvo duplicado no treino."
            )

        intervalos_vistos.add(intervalo)

        emissao = _instante_utc(linha.get("emissao_utc"))

        corte_sensores = _instante_utc(
            linha.get("corte_sensores_utc")
        )

        inicio = intervalo[2]
        fim = intervalo[3]

        if not corte_sensores <= emissao < inicio < fim:
            raise ValueError(
                "Sequência temporal incompatível."
            )

        # Um alvo posterior ao corte não pode contribuir
        # para o ajuste do modelo.
        if fim > corte:
            exclusoes["intervalo_posterior_ao_corte"] += 1
            continue

        if linha.get("alvo_estado") != "disponivel":
            exclusoes["alvo_indisponivel"] += 1
            continue

        avaliacao = _instante_utc(
            linha.get("alvo_avaliado_em_utc")
        )

        if avaliacao > corte:
            exclusoes["alvo_avaliado_apos_corte"] += 1
            continue

        if avaliacao < fim:
            raise ValueError(
                "Alvo disponível antes do fim do intervalo."
            )

        # Apenas alvos energéticos completos entram no treino.
        if (
            linha.get("alvo_segundos_integrados") != 3600
            or linha.get("alvo_cobertura_proporcao") != 1.0
            or linha.get("alvo_segundos_excluidos") != 0
            or linha.get("alvo_segundos_sem_intervalo") != 0
        ):
            exclusoes["alvo_incompleto"] += 1
            continue

        energia = linha.get(TARGET)

        if energia is None:
            exclusoes["energia_alvo_ausente"] += 1
            continue

        if not _numero_valido(energia) or energia < 0:
            raise ValueError("Energia alvo inválida.")

        if motivo_exclusao is not None:
            motivo = motivo_exclusao(linha)
            if motivo is not None:
                exclusoes[motivo] += 1
                continue

        valores = {}

        for campo in features:
            if campo not in linha:
                raise ValueError(
                    f"Coluna de entrada ausente: {campo}."
                )

            valores[campo] = linha[campo]

        # A ausência de histórico não representa consumo zero.
        if any(valor is None for valor in valores.values()):
            exclusoes["feature_ausente"] += 1
            continue

        if not all(
            _numero_valido(valor)
            for valor in valores.values()
        ):
            raise ValueError("Feature com valor inválido.")

        for campo, valor in valores.items():
            if valor < 0:
                raise ValueError(
                    f"Feature com valor negativo: {campo}."
                )

        if valores.get("meteo_cloud_cover", 0) > 100:
            raise ValueError("Nebulosidade fora do intervalo de 0 a 100%.")

        if "hora_local" in valores:
            hora = valores["hora_local"]

            if type(hora) is not int or not 0 <= hora <= 23:
                raise ValueError("Hora local inválida.")

        if "n_horas_mesma_hora" in valores:
            if type(valores["n_horas_mesma_hora"]) is not int:
                raise ValueError(
                    "A quantidade de horas deve ser inteira."
                )

        registos.append({
            "intervalo": intervalo,
            "emissao": emissao,
            "valores": valores,
            "target": energia,
        })

    if not registos:
        raise ValueError(
            "Não existem observações elegíveis para treino."
        )

    # Preserva a ordem temporal sem modificar as entradas.
    registos.sort(
        key=lambda registo: (
            registo["intervalo"][2],
            registo["emissao"],
        )
    )

    matriz = pd.DataFrame(
        [registo["valores"] for registo in registos],
        columns=list(features),
    )

    target = pd.Series(
        [registo["target"] for registo in registos],
        name=TARGET,
        dtype=float,
    )

    # A seleção é aprendida exclusivamente no treino.
    constantes = tuple(
        campo
        for campo in features
        if matriz[campo].nunique() <= 1
    )

    selecionadas = tuple(
        campo
        for campo in features
        if campo not in constantes
    )

    if not selecionadas:
        raise ValueError(
            "Todas as features são constantes no treino."
        )

    matriz_final = matriz.loc[:, list(selecionadas)].copy()

    return {
        "X": matriz_final,
        "y": target,
        "features": selecionadas,
        "features_constantes": constantes,
        "contexto": contexto,
        "corte_treino_utc": corte.isoformat(),
        "intervalos": tuple(
            registo["intervalo"] for registo in registos
        ),
        "diagnostico": {
            "total_entradas": len(linhas),
            "total_utilizadas": len(registos),
            "total_excluidas": len(linhas) - len(registos),
            "motivos_exclusao": dict(exclusoes),
        },
    }


# ============================================================
# 4. Treino da Regressão Linear
# ============================================================


def treinar_regressao_linear(
    linhas,
    corte_treino,
    features=FEATURES_CANDIDATAS,
):
    """
    Ajusta uma Regressão Linear ao conjunto de treino elegível.

    A variável dependente é a energia horária em mWh.

    O modelo permanece em memória. Os conjuntos de validação
    e teste não participam no ajuste dos coeficientes.
    """

    treino = preparar_treino(
        linhas,
        corte_treino,
        features,
    )

    return _ajustar_regressao_linear(treino)


def _ajustar_regressao_linear(treino):
    """Ajusta a regressão à matriz já selecionada no treino."""
    X = treino["X"]
    y = treino["y"]

    modelo = LinearRegression()

    modelo.fit(X, y)

    return {
        "modelo": modelo,
        "nome_modelo": "regressao_linear",
        "versao_modelo": "1.0",
        "target": TARGET,
        "unidade": "mWh",
        "features": treino["features"],
        "features_constantes": treino["features_constantes"],
        "contexto": treino["contexto"],
        "corte_treino_utc": treino["corte_treino_utc"],
        "intervalos_treino": treino["intervalos"],
        "diagnostico": treino["diagnostico"],
        "intercecao": float(modelo.intercept_),
        "coeficientes": {
            campo: float(coeficiente)
            for campo, coeficiente in zip(
                treino["features"],
                modelo.coef_,
            )
        },
    }
# ============================================================
# 5. Identificação do ambiente de treino
# ============================================================


def _versoes_dependencias():
    """
    Regista as versões das principais dependências utilizadas.

    Esta informação permite identificar o ambiente em que
    a experiência foi executada e facilita a sua reprodução.
    """

    return {
        "python": platform.python_version(),
        "numpy": np.__version__,
        "pandas": pd.__version__,
        "scikit_learn": sklearn.__version__,
    }


# ============================================================
# 6. Treino do Random Forest Regressor
# ============================================================


def treinar_random_forest(
    linhas,
    corte_treino,
    features=FEATURES_CANDIDATAS,
):
    """
    Ajusta um Random Forest Regressor aos dados elegíveis.

    Reutiliza a preparação comum dos modelos para garantir
    que a seleção das observações, o tratamento de ausências
    e a identificação das features constantes seguem as
    mesmas regras aplicadas à Regressão Linear.

    Parâmetros
    ----------
    linhas:
        Observações com entradas e alvos associados,
        produzidas pelos módulos existentes da Fase 1.

    corte_treino:
        Instante máximo de disponibilidade dos alvos
        autorizados para o treino.

    features:
        Preditores candidatos autorizados pela experiência.

    Retorno
    -------
    dict:
        Modelo ajustado, features utilizadas, parâmetros,
        versões das dependências e metadados de controlo.

    A configuração experimental é fixa e não depende dos
    resultados da validação ou do conjunto de teste.
    """

    # --------------------------------------------------------
    # 6.1. Reutilizar a preparação comum dos dados
    # --------------------------------------------------------

    treino = preparar_treino(
        linhas=linhas,
        corte_treino=corte_treino,
        features=features,
    )

    return _ajustar_random_forest(treino)


def _ajustar_random_forest(treino):
    """Usa a mesma configuração em todas as variantes da experiência."""
    X = treino["X"]
    y = treino["y"]

    # --------------------------------------------------------
    # 6.2. Configuração experimental aprovada
    # --------------------------------------------------------

    modelo = RandomForestRegressor(
        n_estimators=100,
        max_depth=3,
        min_samples_leaf=2,
        random_state=42,
        n_jobs=1,
    )

    # --------------------------------------------------------
    # 6.3. Ajustar o modelo exclusivamente com o treino
    # --------------------------------------------------------

    modelo.fit(X, y)

    # --------------------------------------------------------
    # 6.4. Preservar a configuração efetivamente utilizada
    # --------------------------------------------------------

    parametros = modelo.get_params(deep=False)

    # --------------------------------------------------------
    # 6.5. Devolver o modelo e a rastreabilidade da experiência
    # --------------------------------------------------------

    return {
        "modelo": modelo,
        "nome_modelo": "random_forest_regressor",
        "versao_modelo": "1.0",
        "target": TARGET,
        "unidade": "mWh",

        # A ordem das features deve ser reutilizada
        # durante a validação e a previsão.
        "features": treino["features"],
        "features_constantes": treino["features_constantes"],

        # Identificação do contexto energético e temporal.
        "contexto": treino["contexto"],
        "corte_treino_utc": treino["corte_treino_utc"],
        "intervalos_treino": treino["intervalos"],

        # Diagnóstico das observações utilizadas e excluídas.
        "diagnostico": treino["diagnostico"],

        # Configuração completa devolvida pelo estimador.
        "parametros": parametros,

        # Identificação do ambiente experimental.
        "versoes_dependencias": _versoes_dependencias(),
    }