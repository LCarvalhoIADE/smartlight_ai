"""
Geração local de previsões horárias com o Random Forest de uma divisão.

Indica --no, --divisao e --versao em conjunto para selecionar uma
revisão. Sem estes argumentos utiliza-se o modelo original do no1/sala/v1.

Reutiliza a preparação de entradas, a persistência do modelo
e as validações temporais e energéticas existentes.

Não realiza treino, aquisição, avaliação preditiva ou publicação.
"""

import argparse
import json
import math

from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

from ai.src.previsao import avaliar_modelos, baseline, persistencia
from ai.src.validar_historico import validar_historico
from ai.src.verificar_configuracao_historica import (
    preparar_entradas,
    validar_configuracao,
)


# ============================================================
# 1. Preparação dos históricos locais
# ============================================================

def _blocos(historicos):
    """Aceita um histórico ou uma sequência não vazia de históricos."""
    if isinstance(historicos, dict):
        historicos = [historicos]

    if not isinstance(historicos, (list, tuple)) or not historicos:
        raise ValueError(
            "É necessário pelo menos um histórico."
        )

    for bloco in historicos:
        if not isinstance(bloco, dict) or not isinstance(bloco.get("no"), dict):
            raise ValueError("Faltam os metadados do nó no histórico.")

    return historicos


def _historico(historicos, corte, *, no="no1", divisao="sala"):
    """
    Reúne históricos consecutivos em memória para uma divisão.

    Preserva as leituras necessárias nas fronteiras entre
    ficheiros e mantém as lacunas reais de aquisição.
    """
    historicos = _blocos(historicos)
    for bloco in historicos:
        validar_historico(bloco, no)
        persistencia._validar_ambito(bloco, no, divisao)
        persistencia._validar_ambito(bloco["no"], no, divisao)

    blocos = sorted(
        historicos,
        key=lambda bloco: bloco["de"],
    )

    primeiro = blocos[0]

    for anterior, atual in zip(blocos, blocos[1:]):

        if atual["no"] != primeiro["no"]:
            raise ValueError(
                "Metadados dos históricos incompatíveis."
            )

        if anterior["ate"] + 1 != atual["de"]:
            raise ValueError(
                "Os períodos sobrepõem-se ou não são consecutivos."
            )

    # A Fase 1 continua responsável pela disponibilidade
    # segundo recebido_ts e pela separação dos segmentos.
    # Não interpolar falhas nem eliminar pontos interiores aqui.

    fim = min(
        blocos[-1]["ate"],
        int(corte.timestamp()),
    )

    pontos = []
    for bloco in blocos:
        for leitura in bloco["leituras"]:
            if leitura["divisao"] == divisao and leitura["ts"] <= fim:
                persistencia._validar_ambito(leitura, no, divisao)
                pontos.append(leitura)

    if not pontos:
        raise ValueError(
            f"Sem leituras de {divisao} até ao corte da emissão."
        )

    return {
        "no": primeiro["no"],
        "de": primeiro["de"],
        "ate": fim,
        "mais": False,
        "leituras": sorted(
            pontos,
            key=lambda leitura: leitura["ts"],
        ),
    }


# ============================================================
# 2. Geração das previsões horárias
# ============================================================

def _prever_dia(linhas, rf, emissao):
    """
    Aplica o modelo recuperado às entradas de um dia civil.

    Preserva o calendário completo, incluindo os dias com
    mudança de hora, e sinaliza previsões indisponíveis.
    """

    if not linhas:
        raise ValueError(
            "Calendário de entradas vazio."
        )

    if tuple(rf["features"]) != persistencia.FEATURES:
        raise ValueError(
            "Ordem das features incompatível com o formato."
        )

    referencia = linhas[0]
    regras = rf["preparacao"]

    campos = (
        "versao_dataset",
        "janela_dias",
        "margem_sensores_minutos",
        "qa_tipo_verificacao",
    )

    for linha in linhas:

        # A geração deve receber exclusivamente entradas.
        if any(campo.startswith("alvo_") for campo in linha):
            raise ValueError(
                "As entradas não podem conter alvos futuros."
            )

        if any(
            linha.get(campo) != regras[campo]
            for campo in campos
        ):
            raise ValueError(
                "Regras de preparação incompatíveis."
            )

        if (
            baseline._ler_utc(linha["emissao_utc"]) != emissao
            or linha["data_alvo_local"]
            != referencia["data_alvo_local"]
        ):
            raise ValueError(
                "Emissão ou dia-alvo incompatível."
            )

        baseline._validar_janela(linha)

    # A validação do calendário em UTC preserva os 23, 24
    # ou 25 intervalos reais do dia civil local.

    zona = baseline._validar_calendario(
        linhas,
        referencia,
    )

    # Reutiliza as verificações existentes relativas ao
    # treino, contexto energético, features, cortes temporais
    # e tratamento de resultados não finitos.

    brutas = avaliar_modelos._prever_modelo(
        rf,
        "random_forest_regressor",
        linhas,
    )

    previsoes = []
    energias = []

    for linha, bruta in zip(
        linhas,
        brutas,
        strict=True,
    ):

        # Trabalhar sobre uma cópia preserva os resultados
        # brutos utilizados na avaliação experimental.
        item = dict(bruta)

        if item["estado"] == "disponivel":

            energia = item["energia_prevista_mWh"]

            if energia < 0:
                item.update({
                    "estado": "indisponivel",
                    "energia_prevista_mWh": None,
                    "motivo": "previsao_negativa",
                })
            else:
                # Energia igual a zero é válida.
                energias.append(energia)

        inicio = baseline._ler_utc(
            linha["inicio_hora_alvo_utc"]
        )

        previsoes.append({
            "no_id": linha["no_id"],
            "divisao": linha["divisao"],
            "nome_modelo": rf["nome_modelo"],
            "versao_modelo": rf["versao_modelo"],
            "inicio_hora_alvo_utc": inicio.isoformat(),
            "fim_hora_alvo_utc": linha["fim_hora_alvo_utc"],
            "inicio_hora_alvo_local": (
                inicio.astimezone(zona).isoformat()
            ),
            "hora_local": linha["hora_local"],
            **item,
        })

    # ========================================================
    # 3. Cobertura e total diário
    # ========================================================

    quantidade = len(previsoes)
    validas = len(energias)

    total_diario = None

    if validas == quantidade:
        total_diario = math.fsum(energias)

    gerado = datetime.now(timezone.utc)

    criado = datetime.fromisoformat(
        rf["criado_em_utc"]
    )

    # A utilização posterior de uma emissão histórica
    # constitui uma reprodução retrospetiva.

    natureza = (
        "reproducao_retrospetiva"
        if emissao < max(criado, gerado)
        else "simulacao_local"
    )

    return {
        "natureza": natureza,
        "emissao_utc": emissao.isoformat(),
        "corte_sensores_utc": (
            referencia["corte_sensores_utc"]
        ),
        "corte_treino_utc": rf["corte_treino_utc"],
        "modelo_criado_em_utc": rf["criado_em_utc"],
        "formato_modelo": rf["formato"],
        "gerado_em_utc": gerado.isoformat(),
        "data_alvo_local": referencia["data_alvo_local"],
        "contexto": dict(rf["contexto"]),
        "unidade": rf["unidade"],
        "cobertura": {
            "horas_previstas": quantidade,
            "horas_disponiveis": validas,
            "horas_indisponiveis": quantidade - validas,
            "proporcao": validas / quantidade,
        },
        "total_diario_mWh": total_diario,
        "previsoes": previsoes,
    }


# ============================================================
# 4. Interface reutilizável
# ============================================================

def _carregar_modelo(historicos, registo, sha256_esperado, no, divisao, versao):
    """Seleciona o artefacto antes de aplicar as suas regras de preparação."""
    if no is None and divisao is None and versao is None:
        # Preservar a interface original baseada na assinatura da configuração.
        persistencia._validar_ambito(registo, "no1", "sala")
        assinatura = validar_configuracao(registo, "no1", "sala")[2]
        return persistencia.carregar_rf(
            sha256_esperado,
            configuracao_sha256=assinatura,
        )

    if no is None or divisao is None or versao is None:
        raise ValueError("Indica o nó, a divisão e a revisão em conjunto.")

    # A configuração histórica pode não incluir o fuso. A persistência
    # valida o fuso do nó contra a configuração e o contexto do modelo.
    metadados = _blocos(historicos)[0]["no"]
    if metadados.get("no_id") != no:
        raise ValueError("O histórico não corresponde ao nó selecionado.")

    selecao = persistencia.SelecaoRF(
        no=no,
        divisao=divisao,
        versao=versao,
        registo=registo,
        fuso=metadados.get("fuso"),
    )
    return persistencia.carregar_rf(sha256_esperado, selecao=selecao)


def gerar_previsoes(
    historicos,
    registo,
    data_emissao,
    *,
    sha256_esperado,
    no=None,
    divisao=None,
    versao=None,
):
    """
    Gera previsões locais utilizando o modelo guardado.

    Recebe um histórico ou uma sequência de históricos,
    a configuração confirmada, a data local da emissão
    em AAAA-MM-DD e o SHA-256 de confiança do artefacto.
    Para selecionar uma revisão, indicar no, divisao e versao em conjunto.
    A omissão dos três argumentos identifica o no1/sala/v1.
    """

    rf = _carregar_modelo(
        historicos, registo, sha256_esperado, no, divisao, versao
    )

    contexto = rf["contexto"]
    no = contexto["no_id"]
    divisao = contexto["divisao"]
    fuso = contexto["fuso"]
    regras = rf["preparacao"]

    emissao = datetime.combine(
        date.fromisoformat(data_emissao),
        time(regras["hora_emissao_local"]),
        tzinfo=ZoneInfo(fuso),
    ).astimezone(timezone.utc)

    corte = emissao - timedelta(
        minutes=regras["margem_sensores_minutos"]
    )

    historico = _historico(historicos, corte, no=no, divisao=divisao)
    metadados = historico["no"]
    if metadados.get("fuso") != fuso or registo.get("fuso", fuso) != fuso:
        raise ValueError("Fuso incompatível com o modelo selecionado.")
    if metadados.get("sensor_luz") not in (None, registo.get("sensor_luz")):
        raise ValueError("Sensor de luz incompatível com a configuração.")

    # O modelo selecionado utiliza exclusivamente
    # a hora local e o histórico energético.
    # A lista de documentos meteorológicos fica vazia.

    lote = preparar_entradas(
        historico,
        [],
        no,
        divisao,
        data_emissao,
        registo,
        janela_dias=regras["janela_dias"],
        margem_sensores_minutos=regras["margem_sensores_minutos"],
        limite_intervalo=contexto["limite_intervalo_segundos"],
    )

    return _prever_dia(
        lote["linhas"],
        rf,
        emissao,
    )


# ============================================================
# 5. Interface de linha de comandos
# ============================================================

def _ler_json(caminho):
    """Lê um ficheiro JSON local."""

    return json.loads(
        caminho.read_text(encoding="utf-8-sig")
    )


def main():

    parser = argparse.ArgumentParser(
        description=__doc__,
    )

    parser.add_argument(
        "--historico",
        type=Path,
        nargs="+",
        required=True,
        help="Um ou mais históricos locais em JSON.",
    )

    parser.add_argument(
        "--configuracao",
        type=Path,
        required=True,
        help="Configuração histórica confirmada.",
    )

    parser.add_argument(
        "--data-emissao",
        required=True,
        metavar="AAAA-MM-DD",
        help="Data local de referência da emissão.",
    )

    parser.add_argument(
        "--sha256",
        required=True,
        help="SHA-256 de confiança do modelo guardado.",
    )

    parser.add_argument("--no", help="Identificador do nó.")
    parser.add_argument("--divisao", help="Divisão do nó selecionado.")
    parser.add_argument("--versao", help="Revisão do artefacto, por exemplo v1.")

    opcoes = parser.parse_args()

    try:
        resultado = gerar_previsoes(
            [
                _ler_json(caminho)
                for caminho in opcoes.historico
            ],
            _ler_json(opcoes.configuracao),
            opcoes.data_emissao,
            sha256_esperado=opcoes.sha256,
            no=opcoes.no,
            divisao=opcoes.divisao,
            versao=opcoes.versao,
        )

        # A saída é exclusivamente local.
        # Não são publicados nem gravados resultados.

        print(
            json.dumps(
                resultado,
                ensure_ascii=False,
                indent=2,
                allow_nan=False,
            )
        )

    except (
        OSError,
        ValueError,
        KeyError,
        TypeError,
        OverflowError,
    ) as erro:
        parser.error(str(erro))


if __name__ == "__main__":
    main()
