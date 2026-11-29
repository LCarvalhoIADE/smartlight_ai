"""
Seleciona entradas históricas comprovadamente disponíveis antes da emissão.

Regra: ts <= recebido_ts <= emissão - margem.
Não filtra alvos futuros, não calcula energia e não escreve ficheiros.
Cada exclusão interrompe o segmento da respetiva divisão.
"""

import argparse
import json
import math
from collections import Counter, defaultdict
from copy import deepcopy
from datetime import datetime, timedelta, timezone
from pathlib import Path

from ai.src.validar_historico import validar_historico, validar_timestamp


def calcular_corte(emissao, margem_minutos=5):
    """Recebe um datetime com fuso explícito e devolve o corte em UTC."""
    if (
        not isinstance(emissao, datetime)
        or emissao.tzinfo is None
        or emissao.utcoffset() is None
    ):
        raise ValueError("A emissão deve ter data, hora e fuso explícitos.")

    try:
        valida = (
            type(margem_minutos) in (int, float)
            and math.isfinite(margem_minutos)
            and margem_minutos >= 0
        )
        if valida:
            return emissao.astimezone(timezone.utc) - timedelta(
                minutes=margem_minutos
            )
    except (OverflowError, ValueError):
        pass

    raise ValueError("Margem inválida: use minutos não negativos e finitos.")


def motivo_exclusao(leitura, corte_ts):
    """Devolve um motivo, ou None quando a leitura é elegível."""
    recebido = leitura.get("recebido_ts")
    if recebido is None:
        return "disponibilidade_desconhecida"

    try:
        validar_timestamp(recebido, "recebido_ts")
    except ValueError:
        return "recebido_ts_invalido"

    if recebido < leitura["ts"]:
        return "chegada_anterior_medicao"
    if recebido > corte_ts:
        return "recebida_depois_corte"
    return None


def selecionar(resposta, no_esperado, emissao, margem_minutos=5):
    """
    Devolve segmentos disponíveis e um relatório das exclusões.

    Usar apenas para entradas históricas da previsão. Os alvos de
    avaliação são preparados separadamente, sem aplicar este corte.

    Para calcular energia, processar cada segmento separadamente.
    Nunca concatenar segmentos: isso poderia integrar uma lacuna.
    O cálculo continua sujeito às regras físicas e de cobertura existentes.
    """
    corte = calcular_corte(emissao, margem_minutos)

    # Valida estrutura, nó, período, ts e duplicados numa cópia.
    # A disponibilidade é avaliada abaixo, para que recebido_ts inválido
    # origine uma exclusão identificada em vez de impedir todo o relatório.
    verificacao = deepcopy(resposta)
    if isinstance(verificacao, dict):
        linhas = verificacao.get("leituras")
        if isinstance(linhas, list):
            for linha in linhas:
                if isinstance(linha, dict):
                    linha.pop("recebido_ts", None)
    validar_historico(verificacao, no_esperado)

    grupos = defaultdict(list)
    for indice, leitura in enumerate(resposta["leituras"], start=1):
        grupos[leitura["divisao"]].append((indice, leitura))

    segmentos = []
    excluidas = []
    selecionadas = 0

    for divisao, linhas in sorted(grupos.items()):
        segmento = []
        for indice, leitura in sorted(linhas, key=lambda item: item[1]["ts"]):
            motivo = motivo_exclusao(leitura, corte.timestamp())
            if motivo is None:
                segmento.append(deepcopy(leitura))
                selecionadas += 1
                continue

            if segmento:
                segmentos.append({"divisao": divisao, "leituras": segmento})
                segmento = []

            # O relatório serve para auditoria, não como variável do modelo.
            # Não devolvemos valores dos sensores que chegaram depois do corte.
            excluidas.append({
                "indice_origem": indice,
                "divisao": divisao,
                "ts": leitura["ts"],
                "motivo": motivo,
            })

        if segmento:
            segmentos.append({"divisao": divisao, "leituras": segmento})

    return {
        "no_id": no_esperado,
        "emissao_utc": emissao.astimezone(timezone.utc).isoformat(),
        "corte_utc": corte.isoformat(),
        "margem_minutos": margem_minutos,
        "total": len(resposta["leituras"]),
        "selecionadas": selecionadas,
        "excluidas": excluidas,
        "motivos": dict(Counter(item["motivo"] for item in excluidas)),
        "segmentos": segmentos,
    }


def main():
    """Analisa um JSON local; não modifica nem cria ficheiros."""
    parser = argparse.ArgumentParser(
        description="Seleciona entradas históricas disponíveis antes da emissão."
    )
    parser.add_argument("--origem", type=Path, required=True)
    parser.add_argument("--no", required=True)
    parser.add_argument("--emissao", required=True, help="ISO 8601 com fuso")
    parser.add_argument("--margem-minutos", type=float, default=5)
    parser.add_argument("--detalhes", action="store_true")
    opcoes = parser.parse_args()

    try:
        emissao = datetime.fromisoformat(opcoes.emissao)
        resposta = json.loads(opcoes.origem.read_text(encoding="utf-8-sig"))
        resumo = selecionar(
            resposta, opcoes.no, emissao, opcoes.margem_minutos
        )
    except (ValueError, OSError) as erro:
        parser.exit(1, f"Erro: {erro}\n")

    print(f"Nó: {resumo['no_id']}")
    print(f"Emissão UTC: {resumo['emissao_utc']}")
    print(f"Corte UTC inclusivo: {resumo['corte_utc']}")
    print(f"Margem dos sensores: {resumo['margem_minutos']:g} minutos")
    print(f"Leituras analisadas: {resumo['total']}")
    print(f"Leituras selecionadas: {resumo['selecionadas']}")
    print(f"Leituras excluídas: {len(resumo['excluidas'])}")
    for motivo, quantidade in sorted(resumo["motivos"].items()):
        print(f"  {motivo}: {quantidade}")
    print(f"Segmentos disponíveis: {len(resumo['segmentos'])}")

    if opcoes.detalhes:
        for item in resumo["excluidas"]:
            print(
                f"Leitura {item['indice_origem']} | {item['divisao']} | "
                f"ts={item['ts']} | {item['motivo']}"
            )

    print("Integrar cada segmento separadamente; não unir lacunas.")
    print("A cobertura energética tem de ser recalculada após a seleção.")
    print("Filtro apenas das entradas históricas, nunca dos alvos futuros.")
    print("Original preservado. Nenhum ficheiro criado ou alterado.")


if __name__ == "__main__":
    main()