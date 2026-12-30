"""Converte a saída local do Random Forest para a proposta 0.1, sem publicar."""

import json
from math import fsum

from ai.src.preparar_alvo_energia import validar_referencia
from ai.src.previsao import avaliar_modelos, baseline, persistencia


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
    c = dia["contexto"]
    horas = dia["previsoes"]
    natureza = dia["natureza"]
    if natureza not in ("simulacao_local", "reproducao_retrospetiva"):
        raise ValueError("Esperada uma geração local.")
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
    baseline._validar_calendario(horas, {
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
    if ficticio:
        saida["id_emissao"] = "EXEMPLO:" + saida["id_emissao"]
        saida["exemplo"] = {
            "ficticio": True, "dia_completo": True,
            "valores_de_modelo_executado": False,
            "proposito": "Teste local do formato",
        }
    return saida


def converter_previsoes(dia, *, ficticio=False):
    """Devolve JSON em memória. Usar ficticio=True para valores simulados."""
    try:
        dados = _preparar(dia, ficticio)
        return json.dumps(dados, ensure_ascii=False, allow_nan=False)
    except (KeyError, TypeError, OverflowError) as erro:
        raise ValueError("Estrutura de previsão inválida.") from erro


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
