"""Simula em memória o POST de uma emissão fictícia para previsoes.php."""

import json
from collections.abc import Callable
from dataclasses import dataclass

from ai.src.adquirir_previsao_meteorologica import agora_utc, instante_utc
from ai.src.previsao import baseline
from ai.src.previsao.converter_previsoes import (
    _utc,
    converter_exemplo_operacional,
    converter_previsoes,
)


LIMITE_PEDIDO = 200_000  # Limite do servidor em bytes.
LIMITE_RESPOSTA = 4_096  # Limite local para a confirmação da emissão.


@dataclass(frozen=True)
class TransporteSimulado:
    """Adaptador explícito para uma função de teste, sem cliente de rede.

    A função recebe o dicionário do pedido e devolve um par com o
    código HTTP inteiro e o corpo da resposta em bytes UTF-8.
    """

    responder: Callable[[dict], tuple[int, bytes]]


def _validar_texto(valor, limite):
    # O servidor usa strlen, que conta bytes e não caracteres.
    if not isinstance(valor, str) or not 1 <= len(valor.encode("utf-8")) <= limite:
        raise ValueError("Campo de texto incompatível com o servidor.")


def _validar_transporte(transporte):
    if not isinstance(transporte, TransporteSimulado) or not callable(
        transporte.responder
    ):
        raise TypeError("É necessário um transporte simulado.")


def _validar_corpo(corpo):
    if len(corpo) > LIMITE_PEDIDO:
        raise ValueError("O pedido excede o limite de bytes do servidor.")

    dados = json.loads(corpo.decode("utf-8"), object_pairs_hook=_sem_duplicados)
    identificador = dados["id_emissao"]
    _validar_texto(dados["versao_contrato"], 32)
    _validar_texto(identificador, 190)
    _validar_texto(dados["no_id"], 32)
    _validar_texto(dados["fuso"], 40)
    _validar_texto(dados["ambito_eletrico"]["divisao"], 32)
    for hora in dados["intervalos"]:
        if hora["estado_previsao"] == "indisponivel":
            _validar_texto(hora["motivo_indisponibilidade"], 100)

    if (
        not identificador.startswith("EXEMPLO:")
        or not isinstance(dados.get("exemplo"), dict)
        or dados["exemplo"].get("ficticio") is not True
    ):
        raise ValueError("A emissão tem de estar identificada como fictícia.")
    return dados


def _preparar_pedido(dia, conversor, **opcoes):
    # O conversor valida o âmbito, o calendário e a energia. Preservar
    # o JSON original em Wh, sem arredondar nem voltar a serializar.
    try:
        texto = conversor(dia, **opcoes)
        corpo = texto.encode("utf-8")
    except (ValueError, TypeError, KeyError, OverflowError, OSError):
        raise ValueError("Dia incompatível com o conversor de previsões.") from None

    try:
        dados = _validar_corpo(corpo)
    except (KeyError, TypeError, json.JSONDecodeError, RecursionError):
        raise ValueError("Estrutura de pedido inválida.") from None

    pedido = {
        "metodo": "POST",
        "caminho": "/previsoes.php",
        "cabecalhos": {
            "Content-Type": "application/json",
            "Accept": "application/json",
            "X-Chave": "EXEMPLO-FICTICIO",
        },
        "corpo": corpo,
        "timeout_segundos": 10,
        "permitir_redirecionamentos": False,
    }
    return pedido, dados


def _sem_duplicados(pares):
    objeto = dict(pares)
    if len(objeto) != len(pares):
        raise ValueError("Campos JSON duplicados.")
    return objeto


def _validar_resposta(resposta, identificador, natureza):
    if not isinstance(resposta, tuple) or len(resposta) != 2:
        raise RuntimeError("Resposta do transporte simulado inválida.")

    codigo, corpo = resposta
    if type(codigo) is not int or not 100 <= codigo <= 599:
        raise RuntimeError("Código HTTP inválido.")
    if 300 <= codigo < 400:
        raise RuntimeError(f"Redirecionamento HTTP {codigo} recusado.")
    if codigo != 200:
        raise RuntimeError(f"Envio simulado recusado com HTTP {codigo}.")

    if not isinstance(corpo, bytes) or not 1 <= len(corpo) <= LIMITE_RESPOSTA:
        raise RuntimeError("Corpo da confirmação inválido ou demasiado grande.")

    try:
        dados = json.loads(corpo.decode("utf-8"), object_pairs_hook=_sem_duplicados)
    except (ValueError, RecursionError):
        raise RuntimeError("JSON de confirmação inválido ou ambíguo.") from None

    if not isinstance(dados, dict) or set(dados) != {"estado", "id_emissao"}:
        raise RuntimeError("Campos da confirmação inválidos.")
    if dados["estado"] not in ("guardada", "repetida"):
        raise RuntimeError("Estado de confirmação desconhecido.")
    if dados["id_emissao"] != identificador:
        raise RuntimeError("A confirmação não corresponde à emissão enviada.")

    # O servidor reconhece uma repetição pelo identificador, sem
    # comparar os conteúdos da emissão anterior e da atual.
    return {
        "natureza": natureza,
        "codigo_http": codigo,
        "estado": dados["estado"],
        "id_emissao": identificador,
    }


def _simular(pedido, identificador, transporte, natureza):
    try:
        resposta = transporte.responder(pedido)
    except TimeoutError:
        raise RuntimeError("Tempo limite do envio simulado excedido.") from None
    except Exception:
        # A exceção do transporte pode conter cabeçalhos ou o corpo.
        raise RuntimeError("Falha no transporte simulado.") from None

    return _validar_resposta(resposta, identificador, natureza)


def simular_envio(dia, *, transporte):
    """Simula uma única tentativa com um dia sintético e um TransporteSimulado."""
    _validar_transporte(transporte)
    if not isinstance(dia, dict) or dia.get("natureza") != "simulacao_local":
        raise ValueError("O envio simulado exige uma simulação local.")

    pedido, dados = _preparar_pedido(dia, converter_previsoes, ficticio=True)
    return _simular(pedido, dados["id_emissao"], transporte, "simulacao_local")


def simular_envio_operacional(dia, *, tolerancia, transporte):
    """Ensaia uma única entrega fictícia dentro da janela da emissão."""
    _validar_transporte(transporte)
    pedido, dados = _preparar_pedido(
        dia, converter_exemplo_operacional, tolerancia=tolerancia
    )

    # Conferir o próprio corpo que vai ser entregue, sem o voltar a serializar.
    nominal = _utc(dia["emissao_utc"])
    identificador = f"EXEMPLO:operacional:no1:sala:{nominal}"
    if (
        dados["id_emissao"] != identificador
        or dados.get("emissao_utc") != nominal
        or dados.get("data_alvo_local") != dia["data_alvo_local"]
        or dados["no_id"] != "no1"
        or dados["ambito_eletrico"] != {"tipo": "divisao", "divisao": "sala"}
        or dados["exemplo"].get("dia_completo") is not True
        or dados["exemplo"].get("valores_de_modelo_executado") is not False
    ):
        raise ValueError("O exemplo não corresponde à emissão operacional.")
    if not any(h["estado_previsao"] == "disponivel" for h in dados["intervalos"]):
        raise ValueError("A emissão não tem previsões disponíveis.")

    # A preparação também consome tempo da tolerância após a emissão nominal.
    gerado = baseline._ler_utc(dia["gerado_em_utc"])
    limite = baseline._ler_utc(nominal) + tolerancia
    if not gerado <= instante_utc(agora_utc()) <= limite:
        raise ValueError("Envio simulado fora da janela de processamento.")

    resultado = _simular(pedido, identificador, transporte, "simulacao_operacional")
    return {**resultado, "publicacao_autorizada": False}
