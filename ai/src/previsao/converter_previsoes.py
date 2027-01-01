"""Converte a saída local do Random Forest para a proposta 0.1, sem publicar."""

import json
from math import ceil, floor, fsum

from ai.src.preparar_alvo_energia import validar_referencia
from ai.src.previsao import avaliar_modelos, baseline, gerar_previsoes, persistencia


def _utc(valor):
    return baseline._ler_utc(valor).isoformat().replace("+00:00", "Z")


def _validar_resumo(dia, n, valores):
    k = len(valores)
    cobertura = dia["cobertura"]
    esperado = {
        "horas_previstas": n,
        "horas_disponiveis": k,
        "horas_indisponiveis": n - k,
        "proporcao": k / n,
    }
    for campo, valor in esperado.items():
        dado = cobertura[campo]
        if not baseline._numero_valido(dado) or dado != valor:
            raise ValueError("Cobertura incoerente.")

    # O painel calcula o total. A proposta torna este campo opcional.
    total = dia["total_diario_mWh"]
    if k < n:
        if total is not None:
            raise ValueError("Total com previsões indisponíveis.")
    elif not baseline._numero_valido(total) or total != fsum(valores):
        raise ValueError("Total diário incoerente.")


def _preparar(dia, ficticio):
    """Constrói apenas os campos de intercâmbio da natureza já verificada."""
    c = dia["contexto"]
    horas = dia["previsoes"]
    natureza = dia["natureza"]
    if dia["unidade"] != "mWh" or type(ficticio) is not bool:
        raise ValueError("Unidade ou indicação de exemplo inválida.")
    if not isinstance(horas, list) or len(horas) not in (23, 24, 25):
        raise ValueError("Dia incompleto ou inválido.")

    no, div = c["no_id"], c["divisao"]
    versao = horas[0]["versao_modelo"]
    for s in (no, div, versao, c["fuso"]):
        if not isinstance(s, str) or not s.strip() or s != s.strip():
            raise ValueError("Identificação inválida.")

    for dados in (dia, c, *horas):
        persistencia._validar_ambito(dados, no, div)
    tensao, potencia = validar_referencia(c)
    referencia = ({"tensao_assumida_v": tensao} if tensao is not None
                  else {"potencia_referencia_mW": potencia})

    # A sequência UTC distingue as duas ocorrências da hora repetida.
    emissao = _utc(dia["emissao_utc"])
    alvo = dia["data_alvo_local"]
    zona = baseline._validar_calendario(horas, {
        "fuso": c["fuso"], "emissao_utc": emissao, "data_alvo_local": alvo,
    })

    metodo = "random_forest_regressor"
    intervalos, valores = [], []
    for h in horas:
        if (h["no_id"], h["divisao"], h["nome_modelo"], h["versao_modelo"]) != (
            no, div, metodo, versao
        ):
            raise ValueError("Previsões de origens diferentes.")
        if type(h["hora_local"]) is not int or "energia_prevista_mWh" not in h:
            raise ValueError("Hora ou campo de energia inválido.")
        if natureza == "operacional":
            inicio = baseline._ler_utc(h["inicio_hora_alvo_utc"])
            if h["inicio_hora_alvo_local"] != inicio.astimezone(zona).isoformat():
                raise ValueError("Início local incompatível com o intervalo UTC.")
        energia, motivo = avaliar_modelos._obter_energia_prevista(h)
        item = {
            "inicio_hora_alvo_utc": _utc(h["inicio_hora_alvo_utc"]),
            "fim_hora_alvo_utc": _utc(h["fim_hora_alvo_utc"]),
            "estado_previsao": h["estado"],
            "energia_prevista": None,
        }
        if energia is None:
            item["motivo_indisponibilidade"] = motivo
        else:
            if energia < 0:
                raise ValueError("Energia prevista negativa.")
            item["energia_prevista"] = energia / 1000
            valores.append(energia)
        intervalos.append(item)

    _validar_resumo(dia, len(horas), valores)

    # Identificador provisório local. A versão é a da implementação.
    saida = {
        "versao_contrato": "proposta-0.1",
        "id_emissao": f"{natureza}:{no}:{div}:{emissao}",
        "no_id": no,
        "fuso": c["fuso"],
        "emissao_utc": emissao,
        "data_alvo_local": alvo,
        "unidade_energia": "Wh",
        "ambito_eletrico": {"tipo": "divisao", "divisao": div},
        "modelo": {
            "id": metodo, "metodo": metodo, "versao": versao,
            "origem_alvo_energia": c["origem_energia"],
            "referencia_energia": referencia,
        },
        "intervalos": intervalos,
    }
    if ficticio or natureza == "operacional":
        saida["id_emissao"] = "EXEMPLO:" + saida["id_emissao"]
        saida["exemplo"] = {
            "ficticio": True, "dia_completo": True,
            "valores_de_modelo_executado": False,
            "proposito": "Teste local do formato",
        }
    return json.dumps(saida, ensure_ascii=False, allow_nan=False)


def converter_previsoes(dia, *, ficticio=False):
    """Devolve JSON em memória. Usar ficticio=True para valores simulados."""
    try:
        if dia["natureza"] not in ("simulacao_local", "reproducao_retrospetiva"):
            raise ValueError("Esperada uma geração local.")
        return _preparar(dia, ficticio)
    except (KeyError, TypeError, OverflowError) as erro:
        raise ValueError("Estrutura de previsão inválida.") from erro


def _validar_auditoria(dia, auditoria, contexto):
    # O gerador não produz datas de publicação nem outras autorizações.
    for dados, campo in (
        (dia, "publicacao_autorizada"), (auditoria, "autoriza_publicacao"),
    ):
        if not isinstance(dados, dict) or dados.get(campo) is not False:
            raise ValueError("Falta a proibição explícita de publicação.")
        if any("publica" in chave for chave in dados.keys() - {campo}):
            raise ValueError("Metadados de publicação incompatíveis com o ensaio.")

    persistencia._validar_ambito(auditoria, contexto["no_id"], contexto["divisao"])
    if (
        auditoria["tipo_verificacao"] != "configuracao_operacional"
        or auditoria["configuracao_id"] != contexto["qa_configuracao_id"]
        or any(auditoria[k] != contexto[k] for k in ("no_id", "divisao", "fuso"))
    ):
        raise ValueError("Verificação de outra instalação ou configuração.")

    revisao = auditoria["revisao_operacional"]
    total = auditoria["pontos_verificados"]
    historicos = auditoria["pontos_historicos"]
    ativos = auditoria["pontos_ativos"]
    if (
        any(type(n) is not int for n in (revisao, total, historicos, ativos))
        or revisao <= 0 or total <= 0 or min(historicos, ativos) < 0
        or historicos + ativos != total
    ):
        raise ValueError("Revisão ou contagens de pontos incoerentes.")


def _validar_limites_pontos(auditoria, inicio, fim, corte, desde, limite):
    """Verifica plausibilidade sem reconstruir os segmentos ou os timestamps."""
    inicio_ts = int(inicio.timestamp())
    fim_ts = int(fim.timestamp())
    primeiro_ativo = ceil(desde.timestamp())

    # Cada segundo estritamente interior pode contribuir uma vez.
    interiores = fim_ts - inicio_ts - 1
    anteriores = min(interiores, max(0, primeiro_ativo - inicio_ts - 1))

    # Em pontos_necessarios, um par consecutivo exige a < fim e b > inicio.
    # O apoio anterior e o ponto no início excluem-se mutuamente. No fim
    # só pode contar o primeiro apoio, no máximo até ao corte dos sensores.
    primeiro_possivel = inicio_ts + 1 - limite
    ultimo_possivel = min(fim_ts - 1 + limite, floor(corte.timestamp()))
    max_historicos = (
        anteriores
        + int(primeiro_possivel < primeiro_ativo)
        + int(fim_ts < primeiro_ativo)
    )
    max_ativos = (
        interiores - anteriores
        + int(inicio_ts >= primeiro_ativo)
        + int(ultimo_possivel >= primeiro_ativo)
    )

    # Os máximos podem disputar a mesma fronteira. Um apoio exterior
    # também exige um segundo ponto do mesmo segmento dentro da janela.
    historicos = auditoria["pontos_historicos"]
    ativos = auditoria["pontos_ativos"]
    if (
        auditoria["pontos_verificados"] > interiores + 2
        or historicos > max_historicos
        or ativos > max_ativos
        or (ativos == 0 and primeiro_ativo <= inicio_ts)
        or (historicos == 0 and primeiro_ativo >= fim_ts)
    ):
        raise ValueError("Contagens incompatíveis com a janela e a ativação.")


def _validar_instantes(dia, auditoria, regras, perfil, tolerancia):
    ler = baseline._ler_utc
    inicio = ler(dia["inicio_processamento_utc"])
    gerado = ler(dia["gerado_em_utc"])
    _, emissao, limite = gerar_previsoes._janela_operacional(
        inicio, regras["hora_emissao_local"], tolerancia
    )
    if (
        ler(dia["emissao_utc"]) != emissao
        or ler(auditoria["emissao_utc"]) != emissao
        or not inicio <= gerado <= limite
    ):
        raise ValueError("Processamento incompatível com a emissão nominal.")

    # Confirmar os limites da janela UTC que foi efetivamente auditada.
    primeiro, fim, corte = baseline._validar_janela({
        **auditoria,
        "janela_dias": regras["janela_dias"],
        "margem_sensores_minutos": regras["margem_sensores_minutos"],
    })
    treino = ler(dia["corte_treino_utc"])
    criado = ler(dia["modelo_criado_em_utc"])
    if (
        ler(dia["corte_sensores_utc"]) != corte
        or treino != ler(perfil["corte_treino_utc"])
    ):
        raise ValueError("Cortes incompatíveis com a janela ou o perfil.")
    gerar_previsoes._validar_tempos_modelo(treino, criado, corte, emissao)

    desde = ler(auditoria["ativa_desde_utc"])
    ultima = ler(auditoria["ultima_verificacao_utc"])
    if not desde <= ultima <= emissao:
        raise ValueError("Vigência incompatível com a emissão.")
    _validar_limites_pontos(
        auditoria, primeiro, fim, corte, desde,
        perfil["contexto"]["limite_intervalo_segundos"],
    )


def converter_exemplo_operacional(dia, *, tolerancia):
    """Converte uma geração sintética do no1/sala/v1 num exemplo em memória."""
    try:
        contexto = dia["contexto"]
        auditoria = dia["verificacao_operacional"]
        perfil = persistencia._perfil(contexto["qa_configuracao_sha256"])
        formato = persistencia._formato()
        regras = formato["preparacao"]
        if (
            dia["natureza"] != "operacional"
            or dia["tipo_verificacao_treino"] != regras["qa_tipo_verificacao"]
            or dia["formato_modelo"] != formato["formato"]
            or contexto != perfil["contexto"]
            or dia["previsoes"][0]["versao_modelo"] != perfil["versao_modelo"]
        ):
            raise ValueError("Geração incompatível com o perfil operacional.")
        _validar_auditoria(dia, auditoria, contexto)
        _validar_instantes(dia, auditoria, regras, perfil, tolerancia)
        return _preparar(dia, ficticio=True)
    except (KeyError, IndexError, TypeError, ValueError, OverflowError, OSError):
        # Os erros de leitura de instantes podem incluir valores recebidos.
        raise ValueError("Geração inválida para o ensaio operacional.") from None


if __name__ == "__main__":
    import argparse
    import sys

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ficticio", action="store_true", help="Valores simulados.")
    opts = parser.parse_args()
    try:
        print(converter_previsoes(json.load(sys.stdin), ficticio=opts.ficticio))
    except ValueError as erro:
        parser.error(str(erro))
