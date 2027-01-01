"""Envio em memória de dias sintéticos, sem rede, históricos ou modelos reais."""

import json
from copy import deepcopy
from datetime import datetime, timezone
from traceback import format_exception
from unittest.mock import Mock, patch

import pytest

from ai.src.previsao import enviar_previsoes as envio, gerar_previsoes
from ai.src.previsao.converter_previsoes import converter_previsoes
from ai.tests.test_previsao.test_converter_previsoes import criar


def dia_sintetico(data="2026-12-07", n=24, falta=False):
    # A natureza da geração depende do relógio e da criação do modelo.
    with patch.object(gerar_previsoes, "datetime", wraps=datetime) as relogio:
        relogio.now.return_value = datetime(2026, 12, 6, 19, 56, tzinfo=timezone.utc)
        return criar(data, n, falta)


def confirmar(pedido):
    identificador = json.loads(pedido["corpo"])["id_emissao"]
    dados = {"estado": "guardada", "id_emissao": identificador}
    return 200, json.dumps(dados, ensure_ascii=False).encode("utf-8")


@pytest.fixture
def transporte():
    return envio.TransporteSimulado(Mock(side_effect=confirmar))


@pytest.fixture
def confirmacao():
    texto = converter_previsoes(dia_sintetico(), ficticio=True)
    return {"estado": "guardada", "id_emissao": json.loads(texto)["id_emissao"]}


def verificar_rejeicao(resposta, mensagem=None):
    responder = Mock(return_value=resposta)
    transporte = envio.TransporteSimulado(responder)
    dia = dia_sintetico()
    with pytest.raises(RuntimeError, match=mensagem) as erro:
        envio.simular_envio(dia, transporte=transporte)
    responder.assert_called_once()
    assert "DADO_RESERVADO" not in "".join(format_exception(erro.value))


@pytest.mark.parametrize("data,n,falta", [
    ("2027-03-28", 23, False),
    ("2026-12-07", 24, True),
    ("2027-10-31", 25, False),
])
def test_pedido_preserva_json_do_conversor(data, n, falta, transporte, monkeypatch):
    monkeypatch.setenv("SMARTLIGHT_API_CHAVE", "IGNORAR_NA_SIMULACAO")
    dia = dia_sintetico(data, n, falta)
    dia["previsoes"][0].update(alvo_energia_mWh=55, erro_absoluto_mWh=37)
    if falta:
        dia["previsoes"][2]["motivo"] = "Previsão indisponível"
        dia["previsoes"][3]["energia_prevista_mWh"] = 0.123456789012345
    original = deepcopy(dia)
    esperado = converter_previsoes(dia, ficticio=True).encode("utf-8")

    with patch.object(
        envio, "converter_previsoes", wraps=converter_previsoes
    ) as converter:
        resultado = envio.simular_envio(dia, transporte=transporte)

    converter.assert_called_once_with(dia, ficticio=True)
    transporte.responder.assert_called_once()
    pedido = transporte.responder.call_args.args[0]
    assert dia == original
    assert pedido["metodo"] == "POST"
    assert pedido["caminho"] == "/previsoes.php"
    assert pedido["cabecalhos"] == {
        "Content-Type": "application/json",
        "Accept": "application/json",
        "X-Chave": "EXEMPLO-FICTICIO",
    }
    assert pedido["timeout_segundos"] == 10
    assert pedido["permitir_redirecionamentos"] is False
    assert pedido["corpo"] == esperado
    assert b"alvo_energia_mWh" not in esperado and b"erro_absoluto_mWh" not in esperado

    dados = json.loads(esperado)
    assert dados["exemplo"]["ficticio"] is True
    assert dados["id_emissao"].startswith("EXEMPLO:simulacao_local:")
    assert dados["unidade_energia"] == "Wh"
    assert dados["emissao_utc"].endswith("Z")
    horas = dados["intervalos"]
    assert len(horas) == len({h["inicio_hora_alvo_utc"] for h in horas}) == n
    assert all(h["fim_hora_alvo_utc"].endswith("Z") for h in horas)
    assert horas[0]["energia_prevista"] == 0.018
    assert horas[1]["energia_prevista"] == 0
    if falta:
        assert horas[2]["estado_previsao"] == "indisponivel"
        assert horas[2]["energia_prevista"] is None
        assert horas[2]["motivo_indisponibilidade"] == "Previsão indisponível"
        assert horas[3]["energia_prevista"] == 0.123456789012345 / 1000
    assert resultado == {
        "natureza": "simulacao_local",
        "codigo_http": 200,
        "estado": "guardada",
        "id_emissao": dados["id_emissao"],
    }


def test_repetida_so_confirma_o_identificador(confirmacao):
    # A segunda emissão tem uma hora indisponível, mas o mesmo identificador.
    dia = dia_sintetico()
    responder = Mock(side_effect=[
        (200, json.dumps({**confirmacao, "estado": estado}).encode())
        for estado in ("guardada", "repetida")
    ])
    transporte = envio.TransporteSimulado(responder)
    primeira = envio.simular_envio(dia, transporte=transporte)
    segunda = envio.simular_envio(dia_sintetico(falta=True), transporte=transporte)

    a, b = responder.call_args_list
    assert a.args[0]["corpo"] != b.args[0]["corpo"]
    assert primeira["estado"] == "guardada"
    assert segunda == {**primeira, "estado": "repetida"}


def test_exige_transporte_simulado_explicito():
    dia = dia_sintetico()
    with pytest.raises(TypeError):
        envio.simular_envio(dia)
    cliente = Mock()
    for valor in (None, cliente, envio.TransporteSimulado(None)):
        with pytest.raises(TypeError):
            envio.simular_envio(dia, transporte=valor)
    assert not cliente.mock_calls


@pytest.mark.parametrize("natureza", [
    "reproducao_retrospetiva", "operacional", "desconhecida", None,
])
def test_recusa_outras_naturezas(natureza, transporte):
    dia = dia_sintetico()
    dia["natureza"] = natureza
    with pytest.raises(ValueError):
        envio.simular_envio(dia, transporte=transporte)
    transporte.responder.assert_not_called()


def test_recusa_consumo_agregado_do_no5(transporte):
    # Mesmo com o nó e a divisão coerentes, a corrente agrega dois circuitos.
    dia = dia_sintetico()
    for origem in (dia["contexto"], *dia["previsoes"]):
        origem["no_id"] = "no5"
    with pytest.raises(ValueError):
        envio.simular_envio(dia, transporte=transporte)
    transporte.responder.assert_not_called()


@pytest.mark.parametrize("alterar", [
    lambda d: d.update(unidade="Wh"),
    lambda d: d["previsoes"].pop(),
    lambda d: d["previsoes"][1].update(d["previsoes"][0]),
    lambda d: d.update(emissao_utc="DADO_RESERVADO"),
    lambda d: d.update(ambito_eletrico={"tipo": "total_circuitos"}),
    lambda d: d["previsoes"][0].update(energia_prevista_mWh=-1),
    lambda d: d["previsoes"][0].update(energia_prevista_mWh=float("inf")),
    lambda d: d["previsoes"][0].update(energia_prevista_mWh=True),
    lambda d: d["previsoes"][2].update(motivo=""),
    lambda d: d["cobertura"].update(horas_disponiveis=24),
    lambda d: d.pop("contexto"),
])
def test_recusa_antes_do_transporte(alterar, transporte):
    dia = dia_sintetico(falta=True)
    alterar(dia)
    with pytest.raises(ValueError) as erro:
        envio.simular_envio(dia, transporte=transporte)
    transporte.responder.assert_not_called()
    assert "DADO_RESERVADO" not in "".join(format_exception(erro.value))


@pytest.mark.parametrize("campo,limite", [
    ("no_id", 32), ("divisao", 32), ("motivo", 100),
])
def test_limites_utf8_do_dia(campo, limite, transporte):
    dia = dia_sintetico(falta=True)
    valor = "á" * (limite // 2)
    if campo == "motivo":
        destinos = [dia["previsoes"][2]]
    else:
        destinos = [dia["contexto"], *dia["previsoes"]]
    for destino in destinos:
        destino[campo] = valor
    envio.simular_envio(dia, transporte=transporte)
    for destino in destinos:
        destino[campo] += "a"
    with pytest.raises(ValueError):
        envio.simular_envio(dia, transporte=transporte)
    transporte.responder.assert_called_once()


@pytest.mark.parametrize("campo,limite", [
    ("versao_contrato", 32), ("id_emissao", 190), ("fuso", 40),
])
def test_limites_utf8_dos_metadados(campo, limite, transporte):
    # Isolar os limites do servidor para campos gerados ou validados
    # pelo conversor antes de chegar ao envio.
    dia = dia_sintetico()
    dados = json.loads(converter_previsoes(dia, ficticio=True))
    espaco = limite - len(dados[campo].encode("utf-8"))
    dados[campo] += "á" * (espaco // 2) + "a" * (espaco % 2)
    with patch.object(envio, "converter_previsoes") as converter:
        converter.return_value = json.dumps(dados, ensure_ascii=False)
        envio.simular_envio(dia, transporte=transporte)
        dados[campo] += "a"
        converter.return_value = json.dumps(dados, ensure_ascii=False)
        with pytest.raises(ValueError):
            envio.simular_envio(dia, transporte=transporte)
    transporte.responder.assert_called_once()


def test_limite_do_corpo_em_bytes(transporte):
    dia = dia_sintetico()
    # A versão do modelo aparece uma única vez no JSON e admite acentos.
    texto = converter_previsoes(dia, ficticio=True)
    espaco = 200_000 - len(texto.encode("utf-8"))
    sufixo = "á" * (espaco // 2) + "a" * (espaco % 2)
    for hora in dia["previsoes"]:
        hora["versao_modelo"] += sufixo
    envio.simular_envio(dia, transporte=transporte)
    assert len(transporte.responder.call_args.args[0]["corpo"]) == 200_000
    for hora in dia["previsoes"]:
        hora["versao_modelo"] += "a"
    with pytest.raises(ValueError):
        envio.simular_envio(dia, transporte=transporte)
    transporte.responder.assert_called_once()


@pytest.mark.parametrize("codigo", [201, 302, 307, 403, 422, 500])
def test_recusa_http_sem_repetir(codigo, confirmacao):
    corpo = json.dumps(confirmacao).encode()
    verificar_rejeicao((codigo, corpo), f"HTTP {codigo}")


@pytest.mark.parametrize("resposta", [
    None, (200,), ("200", b"{}"), (200, "{}"), (200, b""), (200, b"\xff"),
    (200, b'{"DADO_RESERVADO":'), (200, b"[]"), (200, b"null"),
    (200, b'{"estado":"guardada"}'), (200, b"[" * 1500 + b"]" * 1500),
])
def test_resposta_malformada(resposta):
    verificar_rejeicao(resposta)


@pytest.mark.parametrize("alteracao", [
    {"estado": "desconhecido"}, {"id_emissao": "DADO_RESERVADO"},
    {"id_emissao": None}, {"erro": "DADO_RESERVADO"},
])
def test_confirmacao_incompativel(alteracao, confirmacao):
    dados = {**confirmacao, **alteracao}
    verificar_rejeicao((200, json.dumps(dados).encode()))


@pytest.mark.parametrize("prefixo", [
    b'"estado":"repetida",', b'"id_emissao":"outro",',
    br'"est\u0061do":"guardada",',
])
def test_duplicados_mesmo_quando_o_ultimo_valor_e_valido(prefixo, confirmacao):
    corpo = json.dumps(confirmacao).encode()
    verificar_rejeicao((200, b"{" + prefixo + corpo[1:]), "ambíguo")


def test_limite_da_confirmacao(confirmacao):
    corpo = json.dumps(confirmacao).encode().ljust(envio.LIMITE_RESPOSTA)
    transporte = envio.TransporteSimulado(Mock(return_value=(200, corpo)))
    envio.simular_envio(dia_sintetico(), transporte=transporte)
    verificar_rejeicao((200, corpo + b" "), "demasiado grande")


@pytest.mark.parametrize("falha,mensagem", [
    (TimeoutError, "Tempo limite"), (OSError, "Falha no transporte"),
    (RuntimeError, "Falha no transporte"),
])
def test_falha_sem_repetir_nem_divulgar_dados(falha, mensagem, transporte):
    def falhar(pedido):
        raise falha("DADO_RESERVADO", pedido)

    transporte.responder.side_effect = falhar
    with pytest.raises(RuntimeError, match=mensagem) as erro:
        envio.simular_envio(dia_sintetico(), transporte=transporte)
    transporte.responder.assert_called_once()
    texto = "".join(format_exception(erro.value))
    for sensivel in ("DADO_RESERVADO", "X-Chave", "EXEMPLO-FICTICIO", "intervalos"):
        assert sensivel not in texto
