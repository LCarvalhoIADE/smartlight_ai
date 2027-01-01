"""Verifica em memória a configuração operacional para o no1/sala/v1.

A declaração ativa referencia a identidade física do registo histórico.
A assinatura não atesta a versão do firmware. Uma alteração relevante
exige suspender a declaração até à reavaliação pelo responsável.
"""

from datetime import time, timedelta
from math import ceil, floor
from zoneinfo import ZoneInfo

from ai.src.adquirir_previsao_meteorologica import instante_utc
from ai.src.previsao import persistencia
from ai.src.selecionar_leituras_disponiveis import calcular_corte
from ai.src.selecionar_previsao_meteorologica import ler_instante
from ai.src.verificar_configuracao_historica import pontos_necessarios


def _validar_declaracao(ativa, emissao, idade_maxima):
    """Verifica a vigência à hora nominal, independentemente do relógio atual."""
    if not isinstance(ativa, dict) or ativa.get("estado") != "ativa":
        raise ValueError("É necessária uma configuração operacional ativa.")

    revisao = ativa.get("revisao")
    if type(revisao) is not int or revisao < 1:
        raise ValueError("Revisão operacional inválida.")

    responsavel = ativa.get("responsavel_confirmacao")
    if not isinstance(responsavel, str) or not responsavel.strip():
        raise ValueError("Falta o responsável pela confirmação.")

    if ativa.get("reavaliacao_firmware_pendente", False) is not False:
        raise ValueError("A alteração de firmware exige reavaliação.")

    if not isinstance(idade_maxima, timedelta) or idade_maxima <= timedelta(0):
        raise ValueError("A idade máxima deve ser uma duração positiva.")

    desde = ler_instante(ativa.get("ativa_desde_utc"))
    ultima = ler_instante(ativa.get("ultima_verificacao_utc"))
    if not desde <= ultima <= emissao:
        raise ValueError("Início ou verificação incompatível com a emissão.")
    if emissao - ultima > idade_maxima:
        raise ValueError("A verificação operacional expirou.")

    fim = ativa.get("desativada_em_utc")
    if fim is not None and ler_instante(fim) <= emissao:
        raise ValueError("Configuração já desativada na emissão.")

    return desde, ultima


def _validar_identidade(historico, registo, ativa, contexto_modelo):
    """Confere a identidade da instalação sem abrir o artefacto."""
    no, divisao = "no1", "sala"
    persistencia._validar_ambito(historico, no, divisao)
    metadados = historico.get("no")
    persistencia._validar_ambito(metadados, no, divisao)
    persistencia._validar_ambito(ativa, no, divisao)

    # A seleção explícita reutiliza validar_configuracao e compara o
    # contexto físico e energético com o perfil original do v1.
    selecao = persistencia.SelecaoRF(
        no=no, divisao=divisao, versao="v1", registo=registo,
        fuso=metadados.get("fuso"),
    )
    _, perfil, periodo = persistencia._selecionar(None, selecao)
    esperado = perfil["contexto"]
    if not isinstance(contexto_modelo, dict) or contexto_modelo != esperado:
        raise ValueError("Contexto incompatível com o Random Forest no1/sala/v1.")

    identidade = {
        "no_id": no,
        "divisao": divisao,
        "fuso": esperado["fuso"],
        "configuracao_id": esperado["qa_configuracao_id"],
        "configuracao_sha256": esperado["qa_configuracao_sha256"],
    }
    if any(ativa.get(campo) != valor for campo, valor in identidade.items()):
        raise ValueError("A declaração ativa não corresponde à identidade física.")

    for dados in (metadados, ativa):
        if dados.get("sensor_luz") not in (None, registo["sensor_luz"]):
            raise ValueError("Sensor de luminosidade incompatível.")

    # A declaração referencia o circuito. Não pode redefinir a instalação
    # ou as regras energéticas com uma segunda descrição do equipamento.
    campos_declaracao = {
        "estado", "revisao", "ativa_desde_utc", "ultima_verificacao_utc",
        "responsavel_confirmacao", "desativada_em_utc", "sensor_luz",
        "reavaliacao_firmware_pendente", "ambito_eletrico", "ambito_energia",
    }
    if ativa.keys() - identidade.keys() - campos_declaracao:
        raise ValueError("Campo não previsto na declaração operacional.")

    return periodo


def _verificar_cobertura(pontos, periodo, desde):
    """Conta só os pontos que dependem da confirmação histórica."""
    if not pontos:
        raise ValueError("Não existem pontos elegíveis para a verificação.")

    # O primeiro segundo inteiro ativo pertence à declaração operacional,
    # inclusive na sobreposição. Ambos os limites históricos são inclusivos.
    primeiro_ativo = ceil(desde.timestamp())
    anteriores = sum(ts < primeiro_ativo for ts in pontos)
    if anteriores:
        inicio, fim = periodo
        if min(pontos) < inicio.timestamp():
            raise ValueError("Há pontos anteriores à configuração confirmada.")
        if floor(fim.timestamp()) + 1 < primeiro_ativo:
            raise ValueError("Falta continuidade entre os períodos confirmados.")

    return anteriores


def verificar_configuracao_operacional(
    historico, registo, ativa, contexto_modelo, emissao_utc, *, idade_maxima
):
    """Devolve uma auditoria física independente da proveniência do treino.

    Recebe um histórico reunido, o registo histórico, a declaração ativa
    e o contexto do modelo v1. A emissão é um datetime com fuso explícito
    ou texto ISO 8601 com fuso. A idade máxima é um timedelta positivo.
    Não altera as fontes, não gera previsões e não autoriza a publicação.
    """
    emissao = (
        ler_instante(emissao_utc)
        if isinstance(emissao_utc, str)
        else instante_utc(emissao_utc)
    )
    desde, ultima = _validar_declaracao(ativa, emissao, idade_maxima)
    periodo = _validar_identidade(historico, registo, ativa, contexto_modelo)
    if periodo[1] > emissao:
        raise ValueError("A confirmação histórica é posterior à emissão.")

    regras = persistencia._formato()["preparacao"]
    zona = ZoneInfo(contexto_modelo["fuso"])
    if emissao.astimezone(zona).time() != time(regras["hora_emissao_local"]):
        raise ValueError("A emissão nominal deve ocorrer às 20h locais.")

    # Tal como no dataset, a janela é medida em UTC, mesmo nas mudanças de hora.
    corte = calcular_corte(emissao, regras["margem_sensores_minutos"])
    fim = corte.replace(minute=0, second=0, microsecond=0)
    inicio = fim - timedelta(days=regras["janela_dias"])
    no, divisao = contexto_modelo["no_id"], contexto_modelo["divisao"]
    pontos = pontos_necessarios(
        historico, no, divisao, inicio, fim, corte,
        contexto_modelo["limite_intervalo_segundos"],
    )
    for leitura in historico["leituras"]:
        if leitura["divisao"] == divisao and leitura["ts"] in pontos:
            persistencia._validar_ambito(leitura, no, divisao)

    anteriores = _verificar_cobertura(pontos, periodo, desde)
    return {
        "tipo_verificacao": "configuracao_operacional",
        "configuracao_id": ativa["configuracao_id"],
        "revisao_operacional": ativa["revisao"],
        "no_id": no,
        "divisao": divisao,
        "fuso": contexto_modelo["fuso"],
        "ativa_desde_utc": desde.isoformat(),
        "ultima_verificacao_utc": ultima.isoformat(),
        "emissao_utc": emissao.isoformat(),
        "corte_sensores_utc": corte.isoformat(),
        "inicio_janela_utc": inicio.isoformat(),
        "fim_janela_exclusivo_utc": fim.isoformat(),
        "pontos_verificados": len(pontos),
        "pontos_historicos": anteriores,
        "pontos_ativos": len(pontos) - anteriores,
        "autoriza_publicacao": False,
    }
