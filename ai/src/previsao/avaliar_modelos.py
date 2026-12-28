"""
Avaliação temporal dos modelos energéticos do SmartLight AI.

Métodos considerados:
- Baseline histórico.
- Regressão Linear.
- Random Forest Regressor.

A produção das previsões é independente da associação
posterior dos alvos energéticos.

As métricas individuais utilizam todos os pares válidos
de cada método. A comparação principal utiliza apenas
os intervalos válidos comuns aos três métodos.

Todas as energias e métricas são expressas em mWh.
"""

import csv
import math

from collections import Counter
from datetime import datetime, timedelta, timezone
from io import StringIO
from pathlib import Path
from statistics import mean

import pandas as pd

from ai.src.previsao.baseline import prever_baseline

from ai.src.previsao.treinar_modelos import (
    CAMPOS_CONTEXTO,
    FEATURES_AUTORIZADAS,
    TARGET,
)


# ============================================================
# 1. Identificação dos métodos da experiência
# ============================================================

METODOS = (
    "baseline",
    "regressao_linear",
    "random_forest_regressor",
)


# ============================================================
# 2. Validações auxiliares
# ============================================================


def _numero_valido(valor):
    """Aceita apenas números finitos, excluindo booleanos."""

    return (
        isinstance(valor, (int, float))
        and not isinstance(valor, bool)
        and math.isfinite(valor)
    )


def _instante_utc(valor):
    """Normaliza um instante temporal para UTC."""

    if isinstance(valor, str):
        try:
            valor = datetime.fromisoformat(valor)
        except ValueError:
            raise ValueError(
                "Instante temporal inválido."
            ) from None

    if not isinstance(valor, datetime):
        raise ValueError("Instante temporal em falta.")

    if valor.tzinfo is None or valor.utcoffset() is None:
        raise ValueError("O instante deve incluir o fuso horário.")

    return valor.astimezone(timezone.utc)


def _chave_intervalo(linha):
    """
    Identifica uma observação através da instalação,
    divisão e fronteiras reais do intervalo UTC.

    Esta chave distingue as horas locais repetidas
    durante a mudança de hora legal.
    """

    no = linha.get("no_id")
    divisao = linha.get("divisao")

    if not isinstance(no, str) or not no.strip():
        raise ValueError("Identificador do nó inválido.")

    if not isinstance(divisao, str) or not divisao.strip():
        raise ValueError("Identificador da divisão inválido.")

    inicio = _instante_utc(
        linha.get("inicio_hora_alvo_utc")
    )

    fim = _instante_utc(
        linha.get("fim_hora_alvo_utc")
    )

    if fim - inicio != timedelta(hours=1):
        raise ValueError("Intervalo horário inválido.")

    return no, divisao, inicio, fim


def _indexar(linhas):
    """Cria um índice temporal e rejeita intervalos duplicados."""

    indice = {}

    for linha in linhas:
        if not isinstance(linha, dict):
            raise ValueError("Observação inválida.")

        chave = _chave_intervalo(linha)

        if chave in indice:
            raise ValueError("Intervalo temporal duplicado.")

        indice[chave] = linha

    return indice


def _contexto(linha):
    """Obtém a identificação física e energética da observação."""

    contexto = {}

    for campo in CAMPOS_CONTEXTO:
        if campo not in linha:
            raise ValueError(
                f"Campo de contexto ausente: {campo}."
            )

        contexto[campo] = linha[campo]

    return contexto


# ============================================================
# 3. Compatibilidade entre treino e previsão
# ============================================================


def _validar_treino(treino, nome, linhas):
    """
    Confirma que o modelo pertence à experiência considerada.

    A lista e a ordem das features são recuperadas diretamente
    do resultado do treino, sem nova seleção.
    """

    if treino.get("nome_modelo") != nome:
        raise ValueError("Modelo de treino incompatível.")

    if treino.get("target") != TARGET:
        raise ValueError("Target de treino incompatível.")

    if treino.get("unidade") != "mWh":
        raise ValueError("Unidade de treino incompatível.")

    modelo = treino.get("modelo")

    if modelo is None or not callable(getattr(modelo, "predict", None)):
        raise ValueError("Modelo de previsão inválido.")

    features = treino.get("features")

    if not isinstance(features, (tuple, list)) or not features:
        raise ValueError("Features de treino ausentes.")

    if len(features) != len(set(features)):
        raise ValueError("Features de treino duplicadas.")

    if any(campo not in FEATURES_AUTORIZADAS for campo in features):
        raise ValueError("Feature de treino não autorizada.")

    nomes_modelo = getattr(modelo, "feature_names_in_", None)

    if nomes_modelo is None:
        raise ValueError("Modelo sem identificação das features.")

    if tuple(nomes_modelo) != tuple(features):
        raise ValueError("Ordem das features incompatível.")

    corte_treino = _instante_utc(
        treino.get("corte_treino_utc")
    )

    intervalos = treino.get("intervalos_treino")

    if not isinstance(intervalos, (tuple, list)) or not intervalos:
        raise ValueError("Intervalos de treino ausentes.")

    intervalos_treino = set(intervalos)

    if len(intervalos_treino) != len(intervalos):
        raise ValueError("Intervalos de treino duplicados.")

    for intervalo in intervalos_treino:
        if _instante_utc(intervalo[3]) > corte_treino:
            raise ValueError("Alvo de treino posterior ao corte.")

    for linha in linhas:

        if _contexto(linha) != treino.get("contexto"):
            raise ValueError(
                "Contexto físico ou energético incompatível."
            )

        if _chave_intervalo(linha) in intervalos_treino:
            raise ValueError(
                "Sobreposição entre treino e avaliação."
            )

        corte_previsao = _instante_utc(
            linha.get("corte_sensores_utc")
        )

        if corte_treino > corte_previsao:
            raise ValueError(
                "O treino utiliza informação posterior ao corte."
            )

    return tuple(features)


# ============================================================
# 4. Produção das previsões dos modelos treinados
# ============================================================


def _prever_modelo(treino, nome, linhas, *, motivo_exclusao=None):
    """
    Aplica um modelo ajustado sem consultar os alvos futuros.

    Apenas exige as features efetivamente utilizadas no treino.

    As previsões negativas finitas são preservadas para
    avaliação experimental, sem truncamento para zero.
    """

    features = _validar_treino(treino, nome, linhas)

    registos = []
    posicoes = []
    previsoes = []

    for indice, linha in enumerate(linhas):

        previsao = {
            "estado": "indisponivel",
            "energia_prevista_mWh": None,
            "motivo": None,
        }

        previsoes.append(previsao)

        if motivo_exclusao is not None:
            motivo = motivo_exclusao(linha)
            if motivo is not None:
                previsao["motivo"] = motivo
                continue

        # A ausência de uma coluna selecionada indica
        # incompatibilidade na estrutura do dataset.
        for campo in features:
            if campo not in linha:
                raise ValueError(
                    f"Feature obrigatória ausente: {campo}."
                )

        valores = {
            campo: linha[campo]
            for campo in features
        }

        if any(valor is None for valor in valores.values()):
            previsao["motivo"] = "feature_ausente"
            continue

        if not all(
            _numero_valido(valor)
            for valor in valores.values()
        ):
            previsao["motivo"] = "feature_invalida"
            continue

        if (
            any(valor < 0 for valor in valores.values())
            or valores.get("meteo_cloud_cover", 0) > 100
        ):
            previsao["motivo"] = "feature_invalida"
            continue

        if "hora_local" in valores:
            hora = valores["hora_local"]

            if type(hora) is not int or not 0 <= hora <= 23:
                previsao["motivo"] = "feature_invalida"
                continue

        if "n_horas_mesma_hora" in valores:
            if type(valores["n_horas_mesma_hora"]) is not int:
                previsao["motivo"] = "feature_invalida"
                continue

        registos.append(valores)
        posicoes.append(indice)

    # Um conjunto sem entradas elegíveis continua a produzir
    # o calendário completo com estados de indisponibilidade.
    if not registos:
        return previsoes

    X = pd.DataFrame(
        registos,
        columns=list(features),
    )

    resultados = treino["modelo"].predict(X)

    for indice, valor in zip(
        posicoes,
        resultados,
        strict=True,
    ):
        energia = float(valor)

        if not math.isfinite(energia):
            previsoes[indice]["motivo"] = "previsao_nao_finita"
            continue

        previsoes[indice].update({
            "estado": "disponivel",
            "energia_prevista_mWh": energia,
            "motivo": None,
        })

    return previsoes


# ============================================================
# 5. Produção conjunta das previsões
# ============================================================


def produzir_previsoes(entradas, linear, floresta):
    """
    Produz previsões dos três métodos para a mesma emissão.

    Parâmetros
    ----------
    entradas:
        Dataset de entradas preparado e verificado pela Fase 1,
        sem associação dos alvos futuros.

    linear:
        Resultado de treinar_regressao_linear().

    floresta:
        Resultado de treinar_random_forest().

    Retorno
    -------
    dict:
        Observações horárias com as previsões dos três métodos,
        identificação da experiência e contexto energético.
    """

    if not isinstance(entradas, dict):
        raise ValueError("Dataset de entradas inválido.")

    linhas = entradas.get("linhas")

    if not isinstance(linhas, list) or not linhas:
        raise ValueError("Não existem entradas para previsão.")

    for linha in linhas:
        if not isinstance(linha, dict):
            raise ValueError("Entrada inválida.")

        if any(campo.startswith("alvo_") for campo in linha):
            raise ValueError(
                "As entradas contêm alvos futuros."
            )

    _indexar(linhas)

    # Os dois modelos devem representar a mesma experiência.
    for campo in (
        "features",
        "contexto",
        "intervalos_treino",
        "corte_treino_utc",
    ):
        if linear.get(campo) != floresta.get(campo):
            raise ValueError(
                f"Treinos incompatíveis: {campo}."
            )

    # Reutiliza o baseline aprovado, sem modificar a sua lógica.
    resultado_base = prever_baseline(entradas)

    indice_base = _indexar(
        resultado_base["previsoes"]
    )

    if set(indice_base) != set(_indexar(linhas)):
        raise ValueError(
            "Calendário do baseline incompatível."
        )

    previsoes_lineares = _prever_modelo(
        linear,
        "regressao_linear",
        linhas,
    )

    previsoes_floresta = _prever_modelo(
        floresta,
        "random_forest_regressor",
        linhas,
    )

    resultado = []

    for indice, linha in enumerate(linhas):
        chave = _chave_intervalo(linha)
        base = indice_base[chave]

        observacao = {
            "no_id": linha["no_id"],
            "divisao": linha["divisao"],
            "fuso": linha["fuso"],
            "emissao_utc": linha["emissao_utc"],
            "data_alvo_local": linha["data_alvo_local"],
            "inicio_hora_alvo_utc": linha["inicio_hora_alvo_utc"],
            "fim_hora_alvo_utc": linha["fim_hora_alvo_utc"],
            "hora_local": linha["hora_local"],

            "metodos": {
                "baseline": {
                    "estado": base["estado"],
                    "energia_prevista_mWh": (
                        base["energia_prevista_mWh"]
                    ),
                    "motivo": base["motivo"],
                    "hora_historica_utc": (
                        base["hora_historica_utc"]
                    ),
                    "indice_fonte_historica": (
                        base["indice_fonte_historica"]
                    ),
                },

                "regressao_linear": previsoes_lineares[indice],

                "random_forest_regressor": (
                    previsoes_floresta[indice]
                ),
            },
        }

        resultado.append(observacao)

    return {
        "contexto": _contexto(linhas[0]),
        "qa_tipo_verificacao": linhas[0]["qa_tipo_verificacao"],
        "features": tuple(linear["features"]),
        "emissao_utc": linhas[0]["emissao_utc"],
        "data_alvo_local": linhas[0]["data_alvo_local"],
        "unidade": "mWh",
        "previsoes": resultado,
    }


# ============================================================
# 6. Verificação dos alvos posteriores
# ============================================================


def _validar_contexto_alvo(alvo, contexto, tipo_verificacao):
    """Confirma a compatibilidade energética do alvo."""

    campos = (
        ("origem_energia", "alvo_origem_energia"),
        ("tensao_assumida_v", "alvo_tensao_assumida_v"),
        ("potencia_referencia_mW", "alvo_potencia_referencia_mW"),
        ("limite_intervalo_segundos", "alvo_limite_intervalo_segundos"),
        ("qa_configuracao_id", "alvo_configuracao_id"),
        ("qa_configuracao_sha256", "alvo_configuracao_sha256"),
    )

    for entrada, campo_alvo in campos:
        if campo_alvo not in alvo:
            raise ValueError(
                f"Metadado do alvo ausente: {campo_alvo}."
            )

        if alvo[campo_alvo] != contexto[entrada]:
            raise ValueError(
                f"Contexto do alvo incompatível: {campo_alvo}."
            )

    if alvo.get("alvo_tipo_verificacao") != tipo_verificacao:
        raise ValueError(
            "Tipo de verificação do alvo incompatível."
        )


def _obter_energia_alvo(alvo):
    """
    Devolve a energia e o motivo de exclusão, quando aplicável.

    Apenas alvos completos podem participar no cálculo do MAE.
    """

    estado = alvo.get("alvo_estado")

    if not isinstance(estado, str) or not estado.strip():
        raise ValueError("Estado do alvo ausente.")

    if estado != "disponivel":
        return None, estado

    if (
        alvo.get("alvo_segundos_integrados") != 3600
        or alvo.get("alvo_cobertura_proporcao") != 1.0
        or alvo.get("alvo_segundos_excluidos") != 0
        or alvo.get("alvo_segundos_sem_intervalo") != 0
    ):
        return None, "alvo_incompleto"

    energia = alvo.get("alvo_energia_mWh")

    if energia is None:
        return None, "energia_alvo_ausente"

    if not _numero_valido(energia) or energia < 0:
        raise ValueError("Energia alvo inválida.")

    fim = _instante_utc(alvo.get("fim_hora_alvo_utc"))

    avaliacao = _instante_utc(
        alvo.get("alvo_avaliado_em_utc")
    )

    if avaliacao < fim:
        raise ValueError(
            "Alvo disponível antes do fim do intervalo."
        )

    return energia, None


def _obter_energia_prevista(previsao):
    """Distingue uma previsão indisponível de uma previsão zero."""

    estado = previsao.get("estado")
    energia = previsao.get("energia_prevista_mWh")
    motivo = previsao.get("motivo")

    if estado == "indisponivel":

        if energia is not None:
            raise ValueError(
                "Previsão indisponível com energia preenchida."
            )

        if not isinstance(motivo, str) or not motivo.strip():
            raise ValueError(
                "Previsão indisponível sem motivo."
            )

        return None, motivo

    if estado != "disponivel":
        raise ValueError("Estado de previsão desconhecido.")

    if not _numero_valido(energia):
        raise ValueError("Previsão disponível com valor inválido.")

    if motivo is not None:
        raise ValueError(
            "Previsão disponível com motivo de exclusão."
        )

    # Os valores negativos finitos são preservados na
    # avaliação experimental dos modelos.
    return energia, None


# ============================================================
# 7. Avaliação individual e comparação comum
# ============================================================


def _avaliar_intervalos(resultado, alvos, metodos):
    """Associa apenas os métodos pedidos, sem calcular MAE ou interseções."""
    if not isinstance(resultado, dict):
        raise ValueError("Resultado de previsão inválido.")

    previsoes = resultado.get("previsoes")

    if not isinstance(previsoes, list) or not previsoes:
        raise ValueError("Não existem previsões para avaliar.")

    if not isinstance(alvos, (list, tuple)):
        raise ValueError("Estrutura de alvos inválida.")

    if resultado.get("unidade") != "mWh":
        raise ValueError("Unidade energética incompatível.")

    contexto = resultado["contexto"]
    tipo_verificacao = resultado["qa_tipo_verificacao"]

    indice_previsoes = _indexar(previsoes)
    indice_alvos = _indexar(alvos)

    # Um alvo exterior ao calendário pode indicar associação
    # com outra emissão, divisão ou instalação.
    if set(indice_alvos) - set(indice_previsoes):
        raise ValueError(
            "Existem alvos exteriores ao calendário previsto."
        )

    erros = {
        nome: {}
        for nome in metodos
    }

    valores = {
        nome: {}
        for nome in metodos
    }

    exclusoes = {
        nome: Counter()
        for nome in metodos
    }

    detalhes = []
    alvos_validos = 0

    for chave, linha in sorted(indice_previsoes.items()):

        if (
            linha["no_id"] != contexto["no_id"]
            or linha["divisao"] != contexto["divisao"]
        ):
            raise ValueError(
                "Identificação da previsão incompatível."
            )

        if (
            _instante_utc(linha["emissao_utc"])
            != _instante_utc(resultado["emissao_utc"])
            or linha["fuso"] != contexto["fuso"]
            or linha["data_alvo_local"] != resultado["data_alvo_local"]
        ):
            raise ValueError(
                "Contexto temporal da previsão incompatível."
            )

        if set(linha["metodos"]) != set(metodos):
            raise ValueError("Conjunto de métodos incompatível.")

        alvo = indice_alvos.get(chave)

        if alvo is None:
            energia_alvo = None
            motivo_alvo = "alvo_ausente"

        else:
            _validar_contexto_alvo(
                alvo,
                contexto,
                tipo_verificacao,
            )

            energia_alvo, motivo_alvo = _obter_energia_alvo(alvo)

        if energia_alvo is not None:
            alvos_validos += 1

        detalhe = {
            "no_id": linha["no_id"],
            "divisao": linha["divisao"],
            "inicio_hora_alvo_utc": chave[2].isoformat(),
            "fim_hora_alvo_utc": chave[3].isoformat(),
            "hora_local": linha["hora_local"],
            "alvo_energia_mWh": energia_alvo,
            "motivo_alvo": motivo_alvo,
            "metodos": {},
        }

        for nome in metodos:
            previsao = linha["metodos"][nome]

            energia, motivo = _obter_energia_prevista(previsao)

            if energia is not None:
                valores[nome][chave] = energia

            erro = None

            if energia is None:
                motivo_exclusao = motivo

            elif energia_alvo is None:
                motivo_exclusao = motivo_alvo

            else:
                motivo_exclusao = None
                erro = abs(energia_alvo - energia)

                if not math.isfinite(erro):
                    raise ValueError("Erro absoluto não finito.")

                erros[nome][chave] = erro

            if motivo_exclusao is not None:
                exclusoes[nome][motivo_exclusao] += 1

            detalhe["metodos"][nome] = {
                "estado": previsao["estado"],
                "energia_prevista_mWh": energia,
                "erro_absoluto_mWh": erro,
                "motivo_exclusao": motivo_exclusao,
            }

        detalhes.append(detalhe)

    return detalhes, alvos_validos, erros, valores, exclusoes


def _metricas_metodo(total, energias, erros_individuais, comuns, exclusoes):
    """Calcula os indicadores de um método diretamente sobre os intervalos."""
    negativos = {
        chave: energia
        for chave, energia in energias.items()
        if energia < 0
    }

    mae_individual = (
        mean(erros_individuais.values())
        if erros_individuais else None
    )

    mae_comum = (
        mean(
            erros_individuais[chave]
            for chave in sorted(comuns)
        )
        if comuns else None
    )

    return {
        "previsoes_disponiveis": len(energias),
        "previsoes_indisponiveis": total - len(energias),
        "cobertura_previsoes": len(energias) / total,
        "pares_validos": len(erros_individuais),
        "pares_excluidos": total - len(erros_individuais),
        "cobertura_avaliacao": len(erros_individuais) / total,
        "mae_individual_mWh": mae_individual,
        "mae_comum_mWh": mae_comum,
        "previsoes_negativas": len(negativos),
        "negativas_incluidas_mae_individual": (
            len(set(negativos) & set(erros_individuais))
        ),
        "negativas_incluidas_mae_comum": (
            len(set(negativos) & comuns)
        ),
        "minimo_previsto_mWh": (
            min(energias.values()) if energias else None
        ),
        "motivos_exclusao": dict(exclusoes),
    }


def avaliar_modelos(resultado, alvos):
    """
    Avalia as previsões através do erro absoluto médio.

    A associação utiliza o nó, divisão e limites UTC
    de cada intervalo.

    O MAE individual utiliza os pares válidos de cada método.
    O MAE comum utiliza exclusivamente os pares válidos
    simultaneamente para os três métodos.

    A ausência de pares produz MAE igual a None.
    """

    detalhes, alvos_validos, erros, valores, exclusoes = _avaliar_intervalos(
        resultado, alvos, METODOS
    )
    contexto = resultado["contexto"]

    # --------------------------------------------------------
    # Interseção dos intervalos elegíveis dos três métodos
    # --------------------------------------------------------

    comuns = set.intersection(
        *(set(erros[nome]) for nome in METODOS)
    )

    total = len(detalhes)
    metricas = {}

    for nome in METODOS:
        metricas[nome] = _metricas_metodo(
            total, valores[nome], erros[nome], comuns, exclusoes[nome]
        )

    # Identifica explicitamente os intervalos que ficaram
    # fora da comparação principal e os respetivos motivos.
    fora_comparacao = []

    for detalhe in detalhes:
        chave = _chave_intervalo(detalhe)

        detalhe["comparacao_comum"] = chave in comuns

        if chave not in comuns:
            fora_comparacao.append({
                "no_id": detalhe["no_id"],
                "divisao": detalhe["divisao"],
                "inicio_hora_alvo_utc": detalhe["inicio_hora_alvo_utc"],
                "fim_hora_alvo_utc": detalhe["fim_hora_alvo_utc"],
                "motivo_alvo": detalhe["motivo_alvo"],
                "motivos": {
                    nome: detalhe["metodos"][nome]["motivo_exclusao"]
                    for nome in METODOS
                    if detalhe["metodos"][nome]["motivo_exclusao"]
                    is not None
                },
            })

    return {
        "contexto": dict(contexto),
        "emissao_utc": resultado["emissao_utc"],
        "data_alvo_local": resultado["data_alvo_local"],
        "unidade": "mWh",
        "total_intervalos": total,
        "alvos_validos": alvos_validos,
        "intervalos_comuns": len(comuns),
        "cobertura_comum": len(comuns) / total,
        "intervalos_fora_comparacao": fora_comparacao,
        "metricas": metricas,
        "detalhes": detalhes,
    }


# ============================================================
# 8. Exportação local para análise
# ============================================================


def exportar_resultados_horarios(avaliacoes, destino=None, *, experiencia=None):
    """Grava os detalhes de uma ou mais emissões, sem recalcular métricas.

    Sem destino, devolve o CSV em memória. Com destino, devolve o caminho
    do novo ficheiro após confirmar a proteção local.
    O identificador da experiência pode vir de cada avaliação ou do
    chamador. Uma comparação comum que não foi realizada fica em branco.
    """
    memoria = StringIO(newline="")
    csv_out = csv.writer(memoria)
    csv_out.writerow((
        "experiencia", "no_id", "divisao", "ambito_energia", "origem_energia",
        "metodo", "emissao_utc", "data_alvo_local", "inicio_hora_alvo_utc",
        "fim_hora_alvo_utc", "hora_local", "fuso", "unidade",
        "energia_prevista_mWh", "alvo_energia_mWh", "erro_absoluto_mWh",
        "estado_previsao", "motivo_alvo", "motivo_exclusao",
        "par_valido", "comparacao_comum",
    ))
    if isinstance(avaliacoes, dict):
        avaliacoes = [avaliacoes]

    vistos = set()
    for avaliacao in avaliacoes:
        contexto = avaliacao["contexto"]
        nome = avaliacao.get("experiencia", experiencia)
        emissao = _instante_utc(avaliacao["emissao_utc"]).isoformat()
        if avaliacao["unidade"] != "mWh":
            raise ValueError("Unidade energética incompatível.")
        for hora in avaliacao["detalhes"]:
            intervalo = _chave_intervalo(hora)
            for metodo, par in hora["metodos"].items():
                chave = nome, emissao, intervalo, metodo
                if chave in vistos:
                    raise ValueError("Método e intervalo duplicados na emissão.")
                vistos.add(chave)
                erro = par["erro_absoluto_mWh"]
                csv_out.writerow((
                    nome, hora["no_id"], hora["divisao"],
                    contexto.get("ambito_energia"), contexto.get("origem_energia"),
                    metodo, emissao, avaliacao["data_alvo_local"],
                    intervalo[2].isoformat(), intervalo[3].isoformat(),
                    hora["hora_local"], contexto["fuso"], avaliacao["unidade"],
                    par["energia_prevista_mWh"], hora["alvo_energia_mWh"], erro,
                    par["estado"], hora["motivo_alvo"], par["motivo_exclusao"],
                    erro is not None, hora.get("comparacao_comum"),
                ))

    if not vistos:
        raise ValueError("Não existem resultados horários para exportar.")

    if destino is None:
        return memoria.getvalue()

    from ai.src.previsao import persistencia

    destino = Path(destino).absolute()
    raiz = persistencia.RAIZ
    if (
        destino.suffix.lower() != ".csv"
        or not destino.is_relative_to(raiz / "ai/outputs")
        or destino.resolve() != destino
        or destino.is_symlink()
    ):
        raise ValueError("Indica um CSV local dentro de ai/outputs.")
    if destino.exists():
        raise FileExistsError(destino)

    relativo = destino.relative_to(raiz).as_posix()
    if (
        persistencia._git("ls-files", "--error-unmatch", relativo=relativo) != 1
        or persistencia._git("check-ignore", "-q", relativo=relativo) != 0
    ):
        raise PermissionError("O CSV deve estar ignorado e fora do índice Git.")

    # Abrir fora do try garante que uma colisão nunca apaga o ficheiro anterior.
    novo = destino.open("x", encoding="utf-8", newline="")
    try:
        with novo:
            novo.write(memoria.getvalue())
    except BaseException:
        destino.unlink(missing_ok=True)
        raise
    return destino
