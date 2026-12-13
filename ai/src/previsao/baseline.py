"""
Baseline histórico para a previsão energética da iluminação.

Para cada intervalo do dia civil local seguinte, seleciona a
ocorrência histórica completa mais recente da mesma hora local.

Os dados de entrada devem ser preparados e verificados pelos
módulos existentes da Fase 1.

Este módulo não realiza aquisições, integração energética,
treino de modelos ou associação de alvos futuros.
"""

import math

from datetime import datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo


# Identificação da regra utilizada nas previsões.
MODELO = "baseline_mesma_hora_local"
VERSAO_MODELO = "1.0"


# Campos que devem coincidir entre históricos independentes.
# A configuração é utilizada para controlo e rastreabilidade.
CAMPOS_COMPATIBILIDADE = (
    "no_id",
    "divisao",
    "emissao_utc",
    "fuso",
    "data_alvo_local",
    "janela_dias",
    "inicio_janela_utc",
    "fim_janela_exclusivo_utc",
    "corte_sensores_utc",
    "margem_sensores_minutos",
    "origem_energia",
    "tensao_assumida_v",
    "potencia_referencia_mW",
    "limite_intervalo_segundos",
    "qa_configuracao_id",
    "qa_configuracao_sha256",
    "qa_tipo_verificacao",
)


def _ler_utc(valor):
    """Converte um instante ISO 8601 para UTC."""

    if not isinstance(valor, str):
        raise ValueError("O instante deve ser uma string ISO 8601.")

    try:
        instante = datetime.fromisoformat(valor)
    except ValueError:
        raise ValueError(
            f"Instante temporal inválido: {valor}."
        ) from None

    if instante.tzinfo is None:
        raise ValueError("O instante deve incluir o fuso horário.")

    return instante.astimezone(timezone.utc)


def _numero_valido(valor):
    """Aceita apenas números finitos, excluindo booleanos."""

    return (
        isinstance(valor, (int, float))
        and not isinstance(valor, bool)
        and math.isfinite(valor)
    )


def _validar_estrutura(entradas):
    """
    Verifica o contrato mínimo do resultado da Fase 1.

    A função recebe o resultado em memória, incluindo os
    resumos históricos e a identificação da configuração.
    """

    if not isinstance(entradas, dict):
        raise ValueError("As entradas devem ser um dicionário.")

    linhas = entradas.get("linhas")
    resumos = entradas.get("resumos_historicos_janela")

    if not isinstance(linhas, list) or not linhas:
        raise ValueError("Não existem intervalos alvo.")

    if not isinstance(resumos, list):
        raise ValueError("Resumos históricos ausentes ou inválidos.")

    if (
        type(entradas.get("pontos_verificados")) is not int
        or entradas["pontos_verificados"] < 0
    ):
        raise ValueError(
            "Falta a verificação histórica da configuração."
        )

    primeira = linhas[0]

    for linha in linhas:
        if not isinstance(linha, dict):
            raise ValueError("Linha de entrada inválida.")

        # Evita receber acidentalmente o dataset com alvos futuros.
        if any(campo.startswith("alvo_") for campo in linha):
            raise ValueError(
                "O baseline não aceita entradas com alvos futuros."
            )

        for campo in CAMPOS_COMPATIBILIDADE:
            if campo not in linha:
                raise ValueError(
                    f"Campo obrigatório ausente: {campo}."
                )

            if linha[campo] != primeira[campo]:
                raise ValueError(
                    f"Metadados inconsistentes: {campo}."
                )

    for campo in (
        "no_id",
        "divisao",
        "origem_energia",
        "qa_configuracao_id",
        "qa_configuracao_sha256",
        "qa_tipo_verificacao",
    ):
        valor = primeira[campo]

        if not isinstance(valor, str) or not valor.strip():
            raise ValueError(
                f"Identificação ausente ou inválida: {campo}."
            )

    return primeira


def _validar_janela(referencia):
    """
    Confirma os limites temporais fornecidos pela Fase 1.

    A janela representa dias decorridos em UTC.
    O calendário previsto representa o dia civil local seguinte.
    """

    emissao = _ler_utc(referencia["emissao_utc"])
    corte = _ler_utc(referencia["corte_sensores_utc"])

    inicio = _ler_utc(referencia["inicio_janela_utc"])
    fim = _ler_utc(referencia["fim_janela_exclusivo_utc"])

    dias = referencia["janela_dias"]
    margem = referencia["margem_sensores_minutos"]

    if type(dias) is not int or dias <= 0:
        raise ValueError("A janela histórica deve ser positiva.")

    if not _numero_valido(margem) or margem < 0:
        raise ValueError("Margem dos sensores inválida.")

    if corte != emissao - timedelta(minutes=margem):
        raise ValueError("Corte dos sensores incompatível.")

    fim_esperado = corte.replace(
        minute=0,
        second=0,
        microsecond=0,
    )

    if fim != fim_esperado:
        raise ValueError("Fim da janela histórica incompatível.")

    if inicio != fim - timedelta(days=dias):
        raise ValueError("Duração da janela histórica incompatível.")

    return inicio, fim, corte


def _validar_calendario(linhas, referencia):
    """
    Confirma os intervalos reais do dia civil local seguinte.

    A progressão em UTC preserva as duas ocorrências da hora
    repetida no outono e omite a hora inexistente na primavera.
    """

    zona = ZoneInfo(referencia["fuso"])

    emissao = _ler_utc(referencia["emissao_utc"])
    emissao_local = emissao.astimezone(zona)

    if emissao_local.time() != time(20):
        raise ValueError("A emissão deve ocorrer às 20h locais.")

    dia_alvo = emissao_local.date() + timedelta(days=1)

    if referencia["data_alvo_local"] != dia_alvo.isoformat():
        raise ValueError("Data alvo incompatível com a emissão.")

    inicio_local = datetime.combine(
        dia_alvo,
        time.min,
        tzinfo=zona,
    )

    fim_local = datetime.combine(
        dia_alvo + timedelta(days=1),
        time.min,
        tzinfo=zona,
    )

    instante = inicio_local.astimezone(timezone.utc)
    fim = fim_local.astimezone(timezone.utc)

    for linha in linhas:
        inicio_hora = _ler_utc(
            linha.get("inicio_hora_alvo_utc")
        )

        fim_hora = _ler_utc(
            linha.get("fim_hora_alvo_utc")
        )

        if instante >= fim or inicio_hora != instante:
            raise ValueError(
                "Calendário alvo incompleto, duplicado ou desordenado."
            )

        if fim_hora != instante + timedelta(hours=1):
            raise ValueError("Intervalo alvo inválido.")

        hora_local = instante.astimezone(zona).hour

        if linha.get("hora_local") != hora_local:
            raise ValueError("Hora local incompatível com o UTC.")

        instante = fim_hora

    if instante != fim:
        raise ValueError("Faltam intervalos do dia civil alvo.")

    return zona


def _reunir_resumos(fontes, referencia, inicio, fim, corte):
    """
    Reúne resumos horários produzidos independentemente.

    Os históricos originais nunca são concatenados. Assim,
    o baseline não cria intervalos através de lacunas.

    Horas sobrepostas são rejeitadas para impedir duplicações
    ou escolhas ambíguas entre fontes.
    """

    por_instante = {}

    for indice, fonte in enumerate(fontes):
        for resumo in fonte["resumos_historicos_janela"]:

            if not isinstance(resumo, dict):
                raise ValueError("Resumo histórico inválido.")

            instante = _ler_utc(resumo.get("hora_utc"))

            if (
                instante.minute != 0
                or instante.second != 0
                or instante.microsecond != 0
            ):
                raise ValueError(
                    "O resumo deve começar numa hora inteira."
                )

            # Ignora horas exteriores à janela autorizada.
            if not inicio <= instante < fim:
                continue

            if instante in por_instante:
                raise ValueError(
                    f"Sobreposição de resumos em {instante.isoformat()}."
                )

            # A disponibilidade deve ter sido estabelecida
            # pela preparação energética da Fase 1.
            if resumo.get("finalidade") != "entrada_historica":
                raise ValueError(
                    "Finalidade do resumo histórico desconhecida."
                )

            if _ler_utc(resumo.get("corte_utc")) != corte:
                raise ValueError(
                    "Corte de disponibilidade incompatível."
                )

            if (
                _ler_utc(resumo.get("emissao_utc"))
                != _ler_utc(referencia["emissao_utc"])
            ):
                raise ValueError("Emissão histórica incompatível.")

            # Mantém a identidade elétrica do consumo.
            for campo in (
                "no_id",
                "divisao",
                "origem_energia",
                "tensao_assumida_v",
                "potencia_referencia_mW",
                "limite_intervalo_segundos",
            ):
                if campo not in resumo:
                    raise ValueError(
                        f"Campo ausente no resumo: {campo}."
                    )

                if resumo[campo] != referencia[campo]:
                    raise ValueError(
                        f"Resumo histórico incompatível: {campo}."
                    )

            por_instante[instante] = (resumo, indice)

    return por_instante


def _selecionar_referencias(resumos, zona):
    """
    Seleciona a ocorrência completa mais recente de cada hora local.

    A comparação cronológica é sempre realizada em UTC,
    incluindo as mudanças de hora legal.
    """

    referencias = {}

    for instante, (resumo, indice) in resumos.items():

        # Uma hora parcial não pode servir como referência.
        if resumo.get("hora_completa") is not True:
            continue

        if resumo.get("segundos_integrados") != 3600:
            raise ValueError(
                "Hora marcada como completa sem 3600 segundos."
            )

        energia = resumo.get("energia_horaria_disponivel_mWh")

        # Uma energia igual a zero é válida.
        if energia is None:
            continue

        if not _numero_valido(energia) or energia < 0:
            raise ValueError("Energia histórica inválida.")

        hora_local = instante.astimezone(zona).hour

        anterior = referencias.get(hora_local)

        if anterior is None or instante > anterior["instante"]:
            referencias[hora_local] = {
                "instante": instante,
                "energia_mWh": energia,
                "indice_fonte": indice,
            }

    return referencias


def prever_baseline(entradas, *entradas_adicionais):
    """
    Produz previsões horárias através do baseline histórico.

    Parâmetros
    ----------
    entradas:
        Resultado em memória de preparar_entradas() após
        a verificação da configuração histórica.

    entradas_adicionais:
        Resultados independentes da mesma emissão, divisão,
        configuração e referência energética.

    Retorno
    -------
    dict:
        Previsões horárias, cobertura e total diário quando
        todos os intervalos possuem uma referência válida.

    A ausência de histórico elegível produz uma previsão
    indisponível, preservando a distinção entre zero e ausência.
    """

    fontes = (entradas, *entradas_adicionais)

    referencia = _validar_estrutura(entradas)

    inicio, fim, corte = _validar_janela(referencia)

    zona = _validar_calendario(
        entradas["linhas"],
        referencia,
    )

    # Confirma a compatibilidade das fontes adicionais antes
    # de reunir quaisquer resumos históricos.
    for fonte in entradas_adicionais:
        outra = _validar_estrutura(fonte)

        for campo in CAMPOS_COMPATIBILIDADE:
            if referencia[campo] != outra[campo]:
                raise ValueError(
                    f"Fontes históricas incompatíveis: {campo}."
                )

        _validar_calendario(fonte["linhas"], outra)

    resumos = _reunir_resumos(
        fontes,
        referencia,
        inicio,
        fim,
        corte,
    )

    referencias = _selecionar_referencias(resumos, zona)

    previsoes = []

    for entrada in entradas["linhas"]:
        hora_local = entrada["hora_local"]

        historica = referencias.get(hora_local)

        previsao = {
            "modelo": MODELO,
            "versao_modelo": VERSAO_MODELO,
            "no_id": entrada["no_id"],
            "divisao": entrada["divisao"],
            "emissao_utc": entrada["emissao_utc"],
            "fuso": entrada["fuso"],
            "data_alvo_local": entrada["data_alvo_local"],
            "inicio_hora_alvo_utc": entrada["inicio_hora_alvo_utc"],
            "fim_hora_alvo_utc": entrada["fim_hora_alvo_utc"],
            "hora_local": hora_local,
            "origem_energia": entrada["origem_energia"],
            "tensao_assumida_v": entrada["tensao_assumida_v"],
            "potencia_referencia_mW": entrada["potencia_referencia_mW"],
            "qa_configuracao_id": entrada["qa_configuracao_id"],
            "qa_configuracao_sha256": entrada["qa_configuracao_sha256"],
            "qa_tipo_verificacao": entrada["qa_tipo_verificacao"],
            "estado": "indisponivel",
            "energia_prevista_mWh": None,
            "hora_historica_utc": None,
            "indice_fonte_historica": None,
            "motivo": "sem_referencia_historica_elegivel",
        }

        if historica is not None:
            previsao.update({
                "estado": "disponivel",
                "energia_prevista_mWh": historica["energia_mWh"],
                "hora_historica_utc": (
                    historica["instante"].isoformat()
                ),
                "indice_fonte_historica": historica["indice_fonte"],
                "motivo": None,
            })

        previsoes.append(previsao)

    total_horas = len(previsoes)

    disponiveis = sum(
        linha["estado"] == "disponivel"
        for linha in previsoes
    )

    # Apenas um dia integralmente previsto pode apresentar
    # um total diário completo.
    total_diario = None

    if disponiveis == total_horas:
        total_diario = math.fsum(
            linha["energia_prevista_mWh"]
            for linha in previsoes
        )

    return {
        "modelo": MODELO,
        "versao_modelo": VERSAO_MODELO,
        "previsoes": previsoes,
        "cobertura": {
            "horas_previstas": total_horas,
            "horas_disponiveis": disponiveis,
            "horas_indisponiveis": total_horas - disponiveis,
            "proporcao": disponiveis / total_horas,
        },
        "total_diario_mWh": total_diario,
    }