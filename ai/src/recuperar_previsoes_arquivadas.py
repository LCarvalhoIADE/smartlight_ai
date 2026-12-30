"""
Recupera previsões meteorológicas arquivadas para dias já passados.

Pede à Open-Meteo a execução do modelo de uma hora fixa de cada dia
e guarda o resultado no formato da aquisição diária.
Não treina modelos e não emite previsões energéticas.
"""

import argparse
import json
import time as pausa_de_relogio
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from ai.src.adquirir_previsao_meteorologica import (
    AI_DIR,
    adquirir,
    guardar,
    identificar_no,
)

ENDPOINT = "https://single-runs-api.open-meteo.com/v1/forecast"
DOC_ATRASO = "https://open-meteo.com/en/docs/single-runs-api"


def pedir(parametros):
    pedido = Request(
        ENDPOINT + "?" + urlencode(parametros),
        headers={"Accept": "application/json"},
    )

    try:
        with urlopen(pedido, timeout=60) as resposta:
            return json.loads(resposta.read().decode("utf-8"))

    except HTTPError as erro:
        raise ValueError(f"Open-Meteo devolveu HTTP {erro.code}.") from None

    except (URLError, OSError, TimeoutError):
        raise ValueError("Não foi possível contactar a Open-Meteo.") from None

    except (UnicodeError, ValueError):
        raise ValueError("A resposta não contém JSON válido.") from None


def cortar(resposta, inicio, fim):
    """Mantém só os instantes entre o início e o fim, inclusive."""
    horario = resposta.get("hourly") if isinstance(resposta, dict) else None
    tempos = horario.get("time") if isinstance(horario, dict) else None

    if not isinstance(tempos, list) or not all(
        isinstance(v, list) and len(v) == len(tempos)
        for v in horario.values()
    ):
        raise ValueError("A resposta não tem uma série horária válida.")

    indices = [
        i for i, t in enumerate(tempos)
        if inicio <= datetime.fromisoformat(t) <= fim
    ]

    cortada = dict(resposta)
    cortada["hourly"] = {
        campo: [valores[i] for i in indices]
        for campo, valores in horario.items()
    }
    return cortada


def recuperar_dia(historico, no_id, dia, hora_run=6, modelo="ecmwf_ifs",
                  atraso_horas=8, destino=None, tempo_real=False):
    """Guarda a previsão que existia antes da emissão das 20:00 de um dia."""
    identificar_no(historico, no_id)

    if tempo_real:
        dia = datetime.now(timezone.utc).date()
    run = datetime.combine(dia, time(hora_run), tzinfo=timezone.utc)
    disponivel = run + timedelta(hours=atraso_horas)
    relogio = (lambda: datetime.now(timezone.utc)) if tempo_real else (lambda: disponivel)
    usados = []

    def consultar(parametros):
        inicio = datetime.fromisoformat(parametros["start_hour"])
        fim = datetime.fromisoformat(parametros["end_hour"])
        horas = int((fim - run.replace(tzinfo=None)).total_seconds() / 3600) + 1

        pedido = {
            chave: valor for chave, valor in parametros.items()
            if chave not in ("start_hour", "end_hour")
        }
        pedido.update(
            models=modelo,
            run=run.strftime("%Y-%m-%dT%H:%M"),
            forecast_hours=horas,
        )
        usados.append(pedido)
        return cortar(pedir(pedido), inicio, fim)

    inicio_real = datetime.now(timezone.utc)
    documento = adquirir(
        historico, no_id, consultar=consultar, relogio=relogio
    )
    fim_real = datetime.now(timezone.utc)

    documento["aquisicao"].update(
        fonte="Open-Meteo Single Runs API",
        endpoint=ENDPOINT,
        selecao_modelo=modelo,
        run_modelo_utc=run.isoformat(),
        recuperacao_retrospetiva=not tempo_real,
        consulta_real_inicio_utc=inicio_real.isoformat(),
        consulta_real_fim_utc=fim_real.isoformat(),
        disponibilidade_estimada_utc=None if tempo_real else disponivel.isoformat(),
        disponibilidade_comprovada_utc=fim_real.isoformat() if tempo_real else None,
        atraso_assumido_horas=None if tempo_real else atraso_horas,
        atraso_documentado_horas="4 a 6",
        fonte_atraso_documentado=DOC_ATRASO,
        parametros=usados[0],
    )
    if tempo_real:
        aquisicao = documento["aquisicao"]
        aquisicao["tipo_aquisicao"] = "automatica"
        del aquisicao["atraso_assumido_horas"]
        del aquisicao["disponibilidade_estimada_utc"]

    if destino is None and tempo_real:
        marca = fim_real.strftime("%Y%m%dT%H%M%S%fZ")
        destino = AI_DIR / "data/raw" / f"{no_id}_previsao_meteo_ecmwf06_{marca}.json"
    elif destino is None:
        marca = disponivel.strftime("%Y%m%dT%H%M%S%fZ")
        destino = AI_DIR / "data/raw" / f"{no_id}_previsao_meteo_{marca}.json"

    return guardar(documento, destino)


def main():
    parser = argparse.ArgumentParser(
        description="Recupera previsões meteorológicas arquivadas."
    )
    parser.add_argument("--historico", type=Path, required=True)
    parser.add_argument("--no", required=True)
    parser.add_argument("--de", type=date.fromisoformat)
    parser.add_argument("--ate", type=date.fromisoformat)
    parser.add_argument("--agora", action="store_true")
    parser.add_argument("--hora-run", type=int, default=6)
    parser.add_argument("--modelo", default="ecmwf_ifs")
    parser.add_argument("--atraso-horas", type=int, default=8)
    parser.add_argument("--pausa", type=float, default=1.0)
    opcoes = parser.parse_args()

    historico = json.loads(opcoes.historico.read_text(encoding="utf-8-sig"))

    if opcoes.agora:
        try:
            caminho = recuperar_dia(
                historico, opcoes.no, None, opcoes.hora_run,
                opcoes.modelo, tempo_real=True,
            )
        except (ValueError, OSError) as erro:
            print(f"Erro: {erro}")
            raise SystemExit(1)
        print(f"Nó: {opcoes.no}")
        print(f"JSON guardado em: {caminho}")
        return

    if opcoes.de is None or opcoes.ate is None:
        parser.error("indicar --de e --ate, ou --agora")

    dia = opcoes.de
    while dia <= opcoes.ate:
        try:
            caminho = recuperar_dia(
                historico, opcoes.no, dia, opcoes.hora_run,
                opcoes.modelo, opcoes.atraso_horas,
            )
            print(f"{dia} guardado em {caminho.name}")
        except (ValueError, OSError) as erro:
            print(f"{dia} ignorado. {erro}")

        dia += timedelta(days=1)
        pausa_de_relogio.sleep(opcoes.pausa)


if __name__ == "__main__":
    main()
