"""Comparação temporal em memória, independente do Random Forest persistido.

O seletor da Fase 1 valida os documentos com ecmwf=True. Aqui verificamos
a proveniência e os limites retidos nas linhas, antes de usar os valores.
As funções de resumo recebem pares (resultado da previsão, alvos posteriores).
"""

from collections import Counter, defaultdict
from datetime import datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from ai.src.preparar_alvo_energia import validar_referencia
from ai.src.previsao import avaliar_modelos as avaliacao
from ai.src.previsao import treinar_modelos as treino
from ai.src.previsao.persistencia import _validar_ambito


BASE = ("hora_local", "energia_media_mesma_hora_mWh")
COM_METEO = BASE + treino.FEATURES_METEO
VARIANTES = {
    "regressao_linear": "regressao_linear_meteo",
    "random_forest_regressor": "random_forest_regressor_meteo",
}
METODOS = avaliacao.METODOS + tuple(VARIANTES.values())
MARGEM_MINUTOS = 5
IDADE_MAXIMA_HORAS = 12


def _validar_divisao(linha):
    """O âmbito elétrico do no5 é agregado, mesmo quando indica sala."""
    if not isinstance(linha, dict):
        raise ValueError("Observação inválida.")
    _validar_ambito(linha, linha.get("no_id"), linha.get("divisao"))


def _validar_hora(linha):
    """Confere a hora civil a partir do intervalo UTC, incluindo a hora repetida."""
    _, _, inicio, _ = avaliacao._chave_intervalo(linha)
    try:
        zona = ZoneInfo(linha.get("fuso"))
    except (ZoneInfoNotFoundError, TypeError, ValueError):
        raise ValueError("Fuso horário inválido.") from None
    emissao = treino._instante_utc(linha.get("emissao_utc")).astimezone(zona)
    local = inicio.astimezone(zona)
    dia = local.date().isoformat()
    if (
        emissao.time() != time(20)
        or local.date() != emissao.date() + timedelta(days=1)
        or linha.get("data_alvo_local", dia) != dia
        or local.minute or local.second or local.microsecond
        or type(linha.get("hora_local")) is not int
        or linha["hora_local"] != local.hour
    ):
        raise ValueError("Emissão ou hora local incompatível com o intervalo UTC.")


def _validar_entrada(linha, tipo):
    _validar_divisao(linha)
    _validar_hora(linha)
    if (
        not isinstance(tipo, str) or not tipo.strip()
        or linha.get("qa_tipo_verificacao") != tipo
    ):
        raise ValueError("Verificação da configuração incompatível.")
    emissao = treino._instante_utc(linha["emissao_utc"])
    corte = treino._instante_utc(linha.get("corte_sensores_utc"))
    if (
        corte != emissao - timedelta(minutes=MARGEM_MINUTOS)
        or linha.get("margem_sensores_minutos", MARGEM_MINUTOS) != MARGEM_MINUTOS
    ):
        raise ValueError("O corte dos sensores deve ser cinco minutos antes da emissão.")
    fim = linha.get("fim_janela_exclusivo_utc")
    ultima = linha.get("ultima_hora_historica_utc")
    if (
        (fim is not None and treino._instante_utc(fim) > corte)
        or (ultima is not None and treino._instante_utc(ultima) > corte - timedelta(hours=1))
    ):
        raise ValueError("Histórico posterior ao corte dos sensores.")


def _motivo_meteo(linha):
    """A mesma regra vale para o treino comum e as duas variantes meteorológicas."""
    if linha.get("estado_meteorologia") != "disponivel":
        return "meteorologia_indisponivel"
    if (
        linha.get("qa_meteo_modelo") != "ecmwf_ifs"
        or linha.get("qa_meteo_aquisicao") != "automatica"
        or linha.get("meteo_tipo", "previsao_meteorologica") != "previsao_meteorologica"
        or "atraso_assumido_horas" in linha
        or "disponibilidade_estimada_utc" in linha
    ):
        return "origem_meteorologica_incompativel"

    emissao = treino._instante_utc(linha["emissao_utc"])
    dia = emissao.astimezone(ZoneInfo(linha["fuso"])).date()
    run = datetime.combine(dia, time(6), tzinfo=timezone.utc)
    try:
        execucao = treino._instante_utc(linha.get("qa_meteo_run_utc"))
        corte = treino._instante_utc(linha.get("corte_meteo_utc"))
        disponivel = treino._instante_utc(linha.get("meteo_disponivel_desde_utc"))
    except ValueError:
        return "instante_meteorologico_invalido"

    if execucao != run or disponivel <= run:
        return "execucao_meteorologica_incompativel"
    if (
        corte != emissao - timedelta(minutes=MARGEM_MINUTOS)
        or linha.get("margem_meteo_minutos") != MARGEM_MINUTOS
        or linha.get("idade_maxima_meteo_h") != IDADE_MAXIMA_HORAS
    ):
        return "limites_meteorologicos_incompativeis"
    if disponivel < emissao - timedelta(hours=IDADE_MAXIMA_HORAS):
        return "meteorologia_demasiado_antiga"
    if disponivel > corte:
        return "meteorologia_tardia"

    # Exigir os dois valores mesmo se um deles foi constante no treino.
    for campo in treino.FEATURES_METEO:
        valor = linha.get(campo)
        if valor is None:
            return "meteorologia_ausente"
        if not treino._numero_valido(valor) or valor < 0:
            return "meteorologia_invalida"
    if linha["meteo_cloud_cover"] > 100:
        return "meteorologia_invalida"
    return None


def ajustar_pares(linhas, corte):
    """Ajusta quatro modelos a uma única seleção de observações elegíveis."""
    if not isinstance(linhas, (list, tuple)) or not linhas:
        raise ValueError("Não existem observações para treino.")
    if not isinstance(linhas[0], dict):
        raise ValueError("Observação de treino inválida.")
    contexto = treino._obter_contexto(linhas[0])
    validar_referencia(contexto)
    tipo = linhas[0].get("qa_tipo_verificacao")
    for linha in linhas:
        _validar_entrada(linha, tipo)

    completo = treino.preparar_treino(
        linhas, corte, COM_METEO, motivo_exclusao=_motivo_meteo
    )
    selecionadas = completo["features"]
    if not set(treino.FEATURES_METEO).intersection(selecionadas):
        raise ValueError("As duas variáveis meteorológicas são constantes no treino.")

    # Projetar a mesma matriz preserva o target, a ordem, o corte e os intervalos.
    base = tuple(campo for campo in BASE if campo in selecionadas)
    if not base:
        raise ValueError("Todos os preditores de base são constantes no treino.")
    simples = {
        **completo,
        "X": completo["X"].loc[:, list(base)],
        "features": base,
        "features_constantes": tuple(campo for campo in BASE if campo not in base),
    }

    ajustes = {}
    for nome, ajustar in (
        ("regressao_linear", treino._ajustar_regressao_linear),
        ("random_forest_regressor", treino._ajustar_random_forest),
    ):
        ajustes[nome] = ajustar(simples)
        ajustes[VARIANTES[nome]] = ajustar(completo)
    for ajuste in ajustes.values():
        ajuste["contexto"] = contexto.copy()
        ajuste["qa_tipo_verificacao"] = tipo
    return ajustes


def _validar_pares(ajustes):
    """Recusa trocas de modelos, cortes ou amostras entre os quatro ajustes."""
    if not isinstance(ajustes, dict) or set(ajustes) != set(METODOS[1:]):
        raise ValueError("São necessários os quatro ajustes da experiência.")

    referencia = ajustes["regressao_linear"]
    for nome, ajuste in ajustes.items():
        for campo in (
            "contexto", "intervalos_treino", "corte_treino_utc", "qa_tipo_verificacao"
        ):
            if ajuste.get(campo) != referencia.get(campo):
                raise ValueError(f"Ajustes incompatíveis: {campo}.")
        candidatos = BASE if nome in VARIANTES else COM_METEO
        esperadas = tuple(
            c for c in candidatos if c not in ajuste["features_constantes"]
        )
        if (
            ajuste["features"] != esperadas
            or tuple(c for c in esperadas if c in BASE) != referencia["features"]
            or (nome not in VARIANTES and esperadas == referencia["features"])
        ):
            raise ValueError("Preditores incompatíveis com a variante.")

    rf = ajustes["random_forest_regressor"]
    rf_meteo = ajustes["random_forest_regressor_meteo"]
    if ajustes["regressao_linear_meteo"]["features"] != rf_meteo["features"]:
        raise ValueError("Preditores meteorológicos diferentes entre modelos.")
    if not (
        rf["parametros"] == rf_meteo["parametros"]
        == rf["modelo"].get_params() == rf_meteo["modelo"].get_params()
    ):
        raise ValueError("Hiperparâmetros diferentes entre os Random Forest.")
    return referencia


def prever_pares(entradas, ajustes):
    """Produz as cinco séries sem receber alvos nem carregar um artefacto."""
    referencia = _validar_pares(ajustes)
    if not isinstance(entradas, dict) or not entradas.get("linhas"):
        raise ValueError("Não existem entradas para previsão.")
    _validar_divisao(entradas)
    linhas = entradas["linhas"]
    for linha in linhas:
        _validar_entrada(linha, referencia["qa_tipo_verificacao"])
    for resumo in entradas.get("resumos_historicos_janela", []):
        _validar_divisao(resumo)

    resultado = avaliacao.produzir_previsoes(
        entradas, referencia, ajustes["random_forest_regressor"]
    )
    for entrada, hora in zip(linhas, resultado["previsoes"], strict=True):
        for campo in ("qa_meteo_modelo", "qa_meteo_aquisicao", "qa_meteo_run_utc"):
            hora[campo] = entrada.get(campo)

    for nome, variante in VARIANTES.items():
        previsoes = avaliacao._prever_modelo(
            ajustes[variante], nome, linhas, motivo_exclusao=_motivo_meteo
        )
        for hora, previsao in zip(resultado["previsoes"], previsoes, strict=True):
            hora["metodos"][variante] = previsao
    resultado["features_meteo"] = ajustes["regressao_linear_meteo"]["features"]
    return resultado


def _resumir_grupo(detalhes, metodos):
    """Agrega erros horários, sem ponderar igualmente dias de coberturas diferentes."""
    total = len(detalhes)
    comuns = {i for i, d in enumerate(detalhes) if d["comparacao_comum"]}
    metricas = {}
    for nome in metodos:
        valores = {}
        erros = {}
        exclusoes = Counter()
        for i, detalhe in enumerate(detalhes):
            par = detalhe["metodos"][nome]
            if par["energia_prevista_mWh"] is not None:
                valores[i] = par["energia_prevista_mWh"]
            if par["erro_absoluto_mWh"] is not None:
                erros[i] = par["erro_absoluto_mWh"]
            else:
                exclusoes[par["motivo_exclusao"]] += 1
        metricas[nome] = avaliacao._metricas_metodo(
            total, valores, erros, comuns, exclusoes
        )

    def ganho(antes, depois):
        if not comuns:
            return None
        return metricas[antes]["mae_comum_mWh"] - metricas[depois]["mae_comum_mWh"]

    for nome in metodos:
        metricas[nome]["ganho_vs_baseline_mWh"] = ganho("baseline", nome)

    resumo = {
        "total_intervalos": total,
        "alvos_validos": sum(d["alvo_energia_mWh"] is not None for d in detalhes),
        "intervalos_comuns": len(comuns),
        "cobertura_comum": len(comuns) / total,
        "metricas": metricas,
    }
    if metodos == METODOS:
        resumo["ganho_meteorologia_mWh"] = {
            nome: ganho(nome, variante) for nome, variante in VARIANTES.items()
        }
    return resumo


def _resumir(emissoes, metodos):
    detalhes = []
    contexto = None
    por_hora = defaultdict(list)
    for resultado, alvos in emissoes:
        _validar_divisao(resultado)
        _validar_divisao(resultado["contexto"])
        atual = treino._obter_contexto(resultado["contexto"])
        if contexto is None:
            contexto = atual
            validar_referencia(contexto)
            tipo = resultado.get("qa_tipo_verificacao")
            if not isinstance(tipo, str) or not tipo.strip():
                raise ValueError("Falta a verificação da configuração.")
        if atual != contexto or resultado.get("qa_tipo_verificacao") != tipo:
            raise ValueError("Contextos de avaliação incompatíveis.")

        for alvo in alvos:
            _validar_divisao(alvo)
        for linha in resultado["previsoes"]:
            _validar_divisao(linha)
            _validar_hora(linha)

        horas, *_ = avaliacao._avaliar_intervalos(resultado, alvos, metodos)
        for hora in horas:
            hora["emissao_utc"] = resultado["emissao_utc"]
            hora["comparacao_comum"] = all(
                p["erro_absoluto_mWh"] is not None for p in hora["metodos"].values()
            )
            por_hora[hora["hora_local"]].append(hora)
        detalhes.extend(horas)

    if not detalhes:
        raise ValueError("Não existem emissões para avaliar.")
    # Verifica também duplicações entre emissões, após normalização para UTC.
    indice = avaliacao._indexar(detalhes)
    return {
        "contexto": contexto,
        "qa_tipo_verificacao": tipo,
        "unidade": "mWh",
        "global": _resumir_grupo(detalhes, metodos),
        "por_hora_local": {
            h: _resumir_grupo(grupo, metodos) for h, grupo in sorted(por_hora.items())
        },
        "detalhes": [indice[chave] for chave in sorted(indice)],
    }


def resumir_experiencia(emissoes):
    """Avalia pares (prever_pares(...), alvos) na interseção das cinco séries."""
    return _resumir(emissoes, METODOS)


def resumir_referencia(emissoes):
    """Avalia pares (produzir_previsoes(...), alvos), sem exigir meteorologia."""
    return _resumir(emissoes, avaliacao.METODOS)
