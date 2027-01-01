"""Integração sintética do gerador com o contrato e o transporte em memória."""

import json
import socket
from copy import deepcopy
from datetime import datetime, timedelta
from math import fsum
from traceback import format_exception
from unittest.mock import Mock, patch

import pytest

from ai.src.previsao import enviar_previsoes as envio, persistencia
from ai.src.previsao.converter_previsoes import (
    converter_exemplo_operacional,
    converter_previsoes,
)
from ai.tests.test_previsao.test_enviar_previsoes import confirmar
from ai.tests.test_previsao.test_geracao_operacional import (
    CORTE, EMISSAO, HORA, LISBOA, SEGUNDO, TOLERANCIA, UTC, cenario, executar,
)
from ai.tests.test_previsao.test_gerar_previsoes import bloco


IDENTIFICADOR = "EXEMPLO:operacional:no1:sala:2026-12-30T20:00:00Z"
FIM = EMISSAO - HORA
INICIO = FIM - 168 * HORA
FRACAO = timedelta(microseconds=1)


@pytest.fixture(autouse=True)
def sem_rede_nem_artefactos(monkeypatch):
    def proibido(*args, **kwargs):
        pytest.fail("A integração deve decorrer inteiramente em memória.")

    for nome in ("connect", "connect_ex", "send", "sendall", "sendto"):
        monkeypatch.setattr(socket.socket, nome, proibido)
    for nome in ("getaddrinfo", "gethostbyname", "create_connection"):
        monkeypatch.setattr(socket, nome, proibido)
    monkeypatch.setattr(persistencia, "_caminho", proibido)
    monkeypatch.setattr(persistencia.joblib, "load", proibido)


@pytest.fixture
def dia():
    return executar(cenario())


@pytest.fixture
def transporte():
    return envio.TransporteSimulado(Mock(side_effect=confirmar))


def enviar(dia, transporte, agora=EMISSAO + 43 * SEGUNDO, tolerancia=TOLERANCIA):
    with patch.object(envio, "agora_utc", return_value=agora):
        return envio.simular_envio_operacional(
            dia, tolerancia=tolerancia, transporte=transporte
        )


def recusar(dia, transporte, tolerancia=TOLERANCIA):
    with pytest.raises(ValueError):
        converter_exemplo_operacional(dia, tolerancia=tolerancia)
    with pytest.raises(ValueError):
        enviar(dia, transporte, tolerancia=tolerancia)
    transporte.responder.assert_not_called()


def caso_com_ativacao(desde):
    caso = cenario()
    argumentos, _ = caso
    argumentos["ativa"]["ativa_desde_utc"] = desde.isoformat()
    argumentos["registo"]["confirmado_ate_utc"] = (desde - FRACAO).isoformat()
    return caso


@pytest.fixture
def ativacao_as_19h():
    # 18h00 a 19h00, de 15 em 15 s. Só o apoio das 19h00 já é ativo.
    dia = executar(caso_com_ativacao(FIM))
    auditoria = dia["verificacao_operacional"]
    assert auditoria["ultima_verificacao_utc"] == CORTE.isoformat()
    assert auditoria["emissao_utc"] == EMISSAO.isoformat()
    assert auditoria["pontos_verificados"] == 241
    assert auditoria["pontos_historicos"] == 240
    assert auditoria["pontos_ativos"] == 1
    return dia


def test_apoio_no_fim_e_o_unico_ponto_ativo(ativacao_as_19h, transporte):
    assert enviar(ativacao_as_19h, transporte)["estado"] == "guardada"
    transporte.responder.assert_called_once()


@pytest.mark.parametrize("historicos,ativos", [(239, 2), (0, 241)])
def test_subtotais_impossiveis_com_soma_certa(
    ativacao_as_19h, transporte, historicos, ativos
):
    dia = ativacao_as_19h
    converter_exemplo_operacional(dia, tolerancia=TOLERANCIA)
    # Alterar apenas a repartição dos mesmos 241 pontos.
    dia["verificacao_operacional"].update(
        pontos_historicos=historicos, pontos_ativos=ativos
    )
    recusar(dia, transporte)


@pytest.mark.parametrize("desde,historicos", [
    (INICIO - 29 * SEGUNDO, 0),
    (INICIO - 29 * SEGUNDO + FRACAO, 1),
    (INICIO, 1),
    (INICIO + SEGUNDO + FRACAO, 2),
    (FIM - SEGUNDO, 2),
    (FIM - SEGUNDO + FRACAO, 3),
    (FIM, 3),
    (FIM + 29 * SEGUNDO, 3),
    (FIM + 29 * SEGUNDO + FRACAO, 4),
])
def test_apoios_exteriores_a_exatos_30_segundos(desde, historicos):
    caso = caso_com_ativacao(desde)
    inicio, fim = int(INICIO.timestamp()), int(FIM.timestamp())
    instantes = [inicio - 29, inicio + 1, fim - 1, fim + 29]
    dados = bloco(instantes[0], instantes[-1], instantes)
    dados["no"] = caso[0]["historicos"]["no"]
    caso[0]["historicos"] = dados
    dia = executar(caso)
    auditoria = dia["verificacao_operacional"]
    assert auditoria["pontos_verificados"] == 4
    assert auditoria["pontos_historicos"] == historicos
    assert auditoria["pontos_ativos"] == 4 - historicos
    converter_exemplo_operacional(dia, tolerancia=TOLERANCIA)


def test_rececao_tardia_separa_o_apoio_do_ultimo_segmento(transporte):
    caso = caso_com_ativacao(FIM)
    # Os vizinhos distam 30 s, mas o ponto excluído impede a integração.
    leituras = caso[0]["historicos"]["leituras"]
    leituras[-2]["recebido_ts"] = int(CORTE.timestamp()) + 1
    dia = executar(caso)
    auditoria = dia["verificacao_operacional"]
    assert auditoria["pontos_historicos"] == 239
    assert auditoria["pontos_ativos"] == 0
    assert dia["cobertura"]["horas_disponiveis"] == 0
    converter_exemplo_operacional(dia, tolerancia=TOLERANCIA)
    with pytest.raises(ValueError, match="disponíveis"):
        enviar(dia, transporte)
    transporte.responder.assert_not_called()


@pytest.mark.parametrize("desde,historicos,ativos", [
    (INICIO - 29 * SEGUNDO, 1, 240),
    (INICIO, 2, 239),
    (INICIO + FRACAO, 2, 239),
    (INICIO + SEGUNDO + FRACAO, 3, 238),
    (FIM - SEGUNDO, 238, 3),
    (FIM - SEGUNDO + FRACAO, 239, 2),
    (FIM + 29 * SEGUNDO + FRACAO, 240, 1),
    (INICIO, 1, 0),  # Um apoio exterior isolado não atravessa a fronteira.
    (FIM, 0, 1),
])
def test_limites_dos_subtotais(desde, historicos, ativos, transporte):
    dia = executar(caso_com_ativacao(desde))
    converter_exemplo_operacional(dia, tolerancia=TOLERANCIA)
    dia["verificacao_operacional"].update(
        pontos_verificados=historicos + ativos,
        pontos_historicos=historicos, pontos_ativos=ativos,
    )
    recusar(dia, transporte)


def test_inicio_e_apoio_anterior_nao_se_acumulam(transporte):
    dia = executar(caso_com_ativacao(INICIO))
    auditoria = dia["verificacao_operacional"]
    # Máximos teóricos, sem materializar uma leitura por segundo.
    auditoria.update(
        pontos_verificados=604_801, pontos_historicos=1, pontos_ativos=604_800
    )
    converter_exemplo_operacional(dia, tolerancia=TOLERANCIA)
    auditoria.update(pontos_verificados=604_802, pontos_ativos=604_801)
    recusar(dia, transporte)


def test_semana_completa_e_correspondencia_das_24_horas(transporte):
    caso = cenario(horas=168, corrente=1.0)
    dia = executar(caso)
    auditoria = dia["verificacao_operacional"]
    assert auditoria["pontos_verificados"] == 40_321
    assert auditoria["pontos_historicos"] == 18_480
    assert auditoria["pontos_ativos"] == 21_841
    assert dia["cobertura"]["horas_disponiveis"] == 24

    original = deepcopy(dia)
    texto = converter_exemplo_operacional(dia, tolerancia=TOLERANCIA)
    with patch.object(
        envio, "converter_exemplo_operacional", wraps=converter_exemplo_operacional
    ) as converter:
        resultado = enviar(dia, transporte)
    converter.assert_called_once_with(dia, tolerancia=TOLERANCIA)
    transporte.responder.assert_called_once()
    assert dia == original
    assert dia["natureza"] == "operacional"
    assert dia["publicacao_autorizada"] is False
    assert auditoria["autoriza_publicacao"] is False
    assert resultado == {
        "natureza": "simulacao_operacional",
        "publicacao_autorizada": False,
        "estado": "guardada",
        "codigo_http": 200,
        "id_emissao": IDENTIFICADOR,
    }

    pedido = transporte.responder.call_args.args[0]
    assert pedido == {
        "metodo": "POST",
        "caminho": "/previsoes.php",
        "cabecalhos": {
            "Content-Type": "application/json",
            "Accept": "application/json",
            "X-Chave": "EXEMPLO-FICTICIO",
        },
        "corpo": texto.encode("utf-8"),
        "timeout_segundos": 10,
        "permitir_redirecionamentos": False,
    }
    dados = json.loads(pedido["corpo"])
    assert dados["id_emissao"] == IDENTIFICADOR
    assert dados["emissao_utc"] == "2026-12-30T20:00:00Z"
    assert dados["data_alvo_local"] == "2026-12-31"
    assert dados["exemplo"]["ficticio"] is True
    assert dados["exemplo"]["dia_completo"] is True
    assert dados["exemplo"]["valores_de_modelo_executado"] is False
    assert dados["unidade_energia"] == "Wh"
    assert dados["modelo"] == {
        "id": "random_forest_regressor",
        "metodo": "random_forest_regressor",
        "versao": "1.0",
        "origem_alvo_energia": "corrente_medida_tensao_assumida",
        "referencia_energia": {"tensao_assumida_v": 3.3},
    }

    horas = dados["intervalos"]
    assert len(horas) == 24
    for i, (origem, hora) in enumerate(zip(dia["previsoes"], horas, strict=True)):
        energia = origem["energia_prevista_mWh"]
        assert energia == pytest.approx(3.3)
        assert hora["energia_prevista"] == energia / 1000
        assert hora["energia_prevista"] == pytest.approx(0.0033)
        assert hora["estado_previsao"] == "disponivel"
        assert hora["inicio_hora_alvo_utc"] == f"2026-12-31T{i:02d}:00:00Z"
        assert hora["fim_hora_alvo_utc"] == origem["fim_hora_alvo_utc"].replace(
            "+00:00", "Z"
        )
    assert dia["total_diario_mWh"] == pytest.approx(79.2)
    assert fsum(h["energia_prevista"] for h in horas) == pytest.approx(0.0792)
    assert "total_diario" not in dados


@pytest.mark.parametrize("nominal,alvo,n", [
    ("2026-12-31T20:00:00Z", "2027-01-01", 24),
    ("2027-03-27T20:00:00Z", "2027-03-28", 23),
    ("2027-07-14T19:00:00Z", "2027-07-15", 24),
    ("2027-10-30T19:00:00Z", "2027-10-31", 25),
])
def test_calendario_local_e_emissao_nominal(nominal, alvo, n, transporte):
    emissao = datetime.fromisoformat(nominal)
    dia = executar(cenario(emissao, horas=24), emissao, emissao + SEGUNDO)
    resposta = enviar(dia, transporte, (emissao + TOLERANCIA).astimezone(LISBOA))
    dados = json.loads(transporte.responder.call_args.args[0]["corpo"])
    assert resposta["id_emissao"] == f"EXEMPLO:operacional:no1:sala:{nominal}"
    assert dados["data_alvo_local"] == alvo
    assert dados["emissao_utc"] == nominal
    assert dados["fuso"] == "Europe/Lisbon"
    horas = dados["intervalos"]
    assert len(horas) == n
    meia_noite = datetime.fromisoformat(alvo).replace(tzinfo=LISBOA)
    for i, hora in enumerate(horas):
        inicio = meia_noite.astimezone(UTC) + i * HORA
        assert hora["inicio_hora_alvo_utc"] == inicio.strftime("%Y-%m-%dT%H:%M:%SZ")
        assert hora["fim_hora_alvo_utc"] == (inicio + HORA).strftime(
            "%Y-%m-%dT%H:%M:%SZ"
        )
    repetidas = [h for h in dia["previsoes"] if h["hora_local"] == 1]
    assert len({h["inicio_hora_alvo_local"] for h in repetidas}) == n - 23


def test_parcial_preserva_zero_motivos_e_privacidade(transporte):
    dia = executar(cenario(corrente=0.0))
    dia["previsoes"][0]["motivo"] = "Medição indisponível"
    dia["previsoes"][1].update(alvo_energia_mWh=55, erro_absoluto_mWh=37)
    dia["verificacao_operacional"]["responsavel_confirmacao"] = "DADO_RESERVADO"
    dia["historicos"] = [{"leituras": ["DADO_RESERVADO"]}]
    original = deepcopy(dia)
    enviar(dia, transporte, EMISSAO + 42 * SEGUNDO)
    assert dia == original
    texto = transporte.responder.call_args.args[0]["corpo"].decode("utf-8")
    dados = json.loads(texto)
    assert set(dados) == {
        "versao_contrato", "id_emissao", "no_id", "fuso", "emissao_utc",
        "data_alvo_local", "unidade_energia", "ambito_eletrico", "modelo",
        "intervalos", "exemplo",
    }
    for campo in (
        "sha256", "qa_", "alvo_energia_mWh", "erro_", "DADO_RESERVADO",
        "treino", "processamento", "gerado_em", "responsavel", "X-Chave",
    ):
        assert campo not in texto
    horas = dados["intervalos"]
    assert len(horas) == 24
    assert horas[18]["estado_previsao"] == "disponivel"
    assert horas[18]["energia_prevista"] == 0
    assert "motivo_indisponibilidade" not in horas[18]
    assert horas[0]["motivo_indisponibilidade"] == "Medição indisponível"
    assert sum(h["energia_prevista"] is None for h in horas) == 23


def test_sem_previsoes_permite_apenas_inspecao(transporte):
    caso = cenario()
    del caso[0]["historicos"]["leituras"][1]["recebido_ts"]
    dia = executar(caso)
    exemplo = json.loads(converter_exemplo_operacional(dia, tolerancia=TOLERANCIA))
    assert len(exemplo["intervalos"]) == 24
    for hora in exemplo["intervalos"]:
        assert hora["energia_prevista"] is None
        assert hora["motivo_indisponibilidade"] == "feature_ausente"
    with pytest.raises(ValueError, match="disponíveis"):
        enviar(dia, transporte)
    transporte.responder.assert_not_called()


@pytest.mark.parametrize("campo", ["publicacao_autorizada", "autoriza_publicacao"])
@pytest.mark.parametrize("valor", [True, 0, None, "False", "ausente"])
def test_exige_ambas_as_proibicoes_explicitas(dia, transporte, campo, valor):
    origem = dia if campo in dia else dia["verificacao_operacional"]
    if valor == "ausente":
        del origem[campo]
    else:
        origem[campo] = valor
    recusar(dia, transporte)


@pytest.mark.parametrize("campo,valor", [
    ("natureza", "reproducao_retrospetiva"),
    ("natureza", "simulacao_local"),
    ("publicado_em_utc", EMISSAO.isoformat()),
    ("tipo_verificacao_treino", "configuracao_operacional"),
    ("formato_modelo", "smartlight_rf_v2"),
    ("unidade", "Wh"),
    ("data_alvo_local", "2027-01-01"),
    ("emissao_utc", (EMISSAO + SEGUNDO).isoformat()),
    ("inicio_processamento_utc", (EMISSAO - SEGUNDO).isoformat()),
    ("gerado_em_utc", EMISSAO.isoformat()),
    ("gerado_em_utc", (EMISSAO + TOLERANCIA + SEGUNDO).isoformat()),
    ("gerado_em_utc", "2026-12-30T20:01:00"),
    ("corte_sensores_utc", EMISSAO.isoformat()),
    ("corte_treino_utc", (EMISSAO - SEGUNDO).isoformat()),
    ("modelo_criado_em_utc", (EMISSAO + SEGUNDO).isoformat()),
    ("modelo_criado_em_utc", "2026-11-30T00:00:00Z"),
    ("verificacao_operacional", None),
])
def test_metadados_incompativeis(dia, transporte, campo, valor):
    dia[campo] = valor
    recusar(dia, transporte)


@pytest.mark.parametrize("alteracoes", [
    {"tipo_verificacao": "confirmacao_retrospetiva"},
    {"revisao_operacional": True},
    {"revisao_operacional": 0},
    {"pontos_verificados": 241.0},
    {"pontos_historicos": False},
    {"pontos_historicos": -1, "pontos_ativos": 242},
    {"pontos_verificados": 0, "pontos_ativos": 0},
    {"pontos_verificados": 604_803, "pontos_ativos": 604_803},
    {"pontos_ativos": 240},
    {"configuracao_id": "outra"},
    {"no_id": "no2"},
    {"divisao": "quarto"},
    {"fuso": "UTC"},
    {"ativa_desde_utc": EMISSAO.isoformat()},
    {"ultima_verificacao_utc": (EMISSAO + SEGUNDO).isoformat()},
    {"emissao_utc": (EMISSAO + SEGUNDO).isoformat()},
    {"corte_sensores_utc": EMISSAO.isoformat()},
    {"inicio_janela_utc": (EMISSAO - 168 * HORA).isoformat()},
    {"fim_janela_exclusivo_utc": EMISSAO.isoformat()},
])
def test_auditoria_adulterada(dia, transporte, alteracoes):
    dia["verificacao_operacional"].update(alteracoes)
    recusar(dia, transporte)


@pytest.mark.parametrize("campo,valor", [
    ("no_id", "no5"), ("divisao", "quarto"), ("fuso", "UTC"),
    ("origem_energia", "estimativa_pwm_potencia_assumida"),
    ("tensao_assumida_v", 5.0), ("limite_intervalo_segundos", 60),
    ("qa_configuracao_sha256", "invalida"),
])
def test_perfil_fisico_incompativel(dia, transporte, campo, valor):
    dia["contexto"][campo] = valor
    recusar(dia, transporte)


@pytest.mark.parametrize("campo,valor", [
    ("nome_modelo", "regressao_linear"), ("versao_modelo", "2.0"),
])
def test_modelo_trocado_em_todas_as_horas(dia, transporte, campo, valor):
    for hora in dia["previsoes"]:
        hora[campo] = valor
    recusar(dia, transporte)


def test_hora_local_repetida_com_deslocamento_errado(transporte):
    emissao = datetime.fromisoformat("2027-10-30T19:00:00Z")
    dia = executar(cenario(emissao), emissao, emissao)
    a, b = [h for h in dia["previsoes"] if h["hora_local"] == 1]
    b["inicio_hora_alvo_local"] = a["inicio_hora_alvo_local"]
    recusar(dia, transporte)


@pytest.mark.parametrize("tolerancia", [
    None, 300, timedelta(0), 41 * SEGUNDO, 4 * HORA,
])
def test_tolerancia_invalida_ou_insuficiente(dia, transporte, tolerancia):
    recusar(dia, transporte, tolerancia)


@pytest.mark.parametrize("agora", [
    EMISSAO + 41 * SEGUNDO,
    EMISSAO + TOLERANCIA + timedelta(microseconds=1),
    EMISSAO.replace(tzinfo=None),
])
def test_relogio_na_entrega(dia, transporte, agora):
    with pytest.raises(ValueError):
        enviar(dia, transporte, agora)
    transporte.responder.assert_not_called()


@pytest.mark.parametrize("alterar", [
    lambda d: d.pop("exemplo"),
    lambda d: d.pop("id_emissao"),
    lambda d: d["exemplo"].update(ficticio=1),
    lambda d: d["exemplo"].update(valores_de_modelo_executado=True),
    lambda d: d.update(id_emissao=IDENTIFICADOR.removeprefix("EXEMPLO:")),
    lambda d: d.update(id_emissao=IDENTIFICADOR.replace("00Z", "42Z")),
    lambda d: d.update(emissao_utc="2026-12-30T20:00:42Z"),
    lambda d: d.update(data_alvo_local="2027-01-01"),
    lambda d: d["intervalos"][0].update(motivo_indisponibilidade="á" * 51),
])
def test_confere_o_corpo_antes_do_transporte(dia, transporte, alterar):
    dados = json.loads(converter_exemplo_operacional(dia, tolerancia=TOLERANCIA))
    alterar(dados)
    with (
        patch.object(
            envio, "converter_exemplo_operacional",
            return_value=json.dumps(dados, ensure_ascii=False),
        ),
        pytest.raises(ValueError),
    ):
        enviar(dia, transporte)
    transporte.responder.assert_not_called()


def test_preserva_as_interfaces_locais(dia, transporte):
    for ficticio in (True, False):
        with pytest.raises(ValueError, match="geração local"):
            converter_previsoes(dia, ficticio=ficticio)
    with pytest.raises(ValueError, match="simulação local"):
        envio.simular_envio(dia, transporte=transporte)
    with pytest.raises(TypeError):
        converter_exemplo_operacional(dia, tolerancia=TOLERANCIA, ficticio=False)
    transporte.responder.assert_not_called()


def test_exige_transporte_simulado(dia):
    outro = Mock()
    for valor in (None, outro, envio.TransporteSimulado(None)):
        with pytest.raises(TypeError):
            enviar(dia, valor)
    assert not outro.mock_calls


def test_repetida_com_outros_valores_confirma_so_o_identificador(dia, transporte):
    segundo = executar(cenario(corrente=2.0), EMISSAO, EMISSAO + SEGUNDO)
    transporte.responder.side_effect = [
        (200, json.dumps({"estado": e, "id_emissao": IDENTIFICADOR}).encode())
        for e in ("guardada", "repetida")
    ]
    primeira = enviar(dia, transporte)
    repeticao = enviar(segundo, transporte)
    a, b = transporte.responder.call_args_list
    assert a.args[0]["corpo"] != b.args[0]["corpo"]
    assert primeira["estado"] == "guardada"
    assert repeticao == {**primeira, "estado": "repetida"}


@pytest.mark.parametrize("falha", [
    TimeoutError("DADO_RESERVADO"), OSError("DADO_RESERVADO"),
    (302, b""), (403, b"DADO_RESERVADO"), (500, b""),
    (200, b'{"DADO_RESERVADO":'),
    (200, b'{"estado":"guardada","id_emissao":"DADO_RESERVADO"}'),
    (200, b" " * (envio.LIMITE_RESPOSTA + 1)),
])
def test_falha_sem_repetir_nem_expor_dados(dia, transporte, falha):
    transporte.responder.side_effect = [falha]
    with pytest.raises(RuntimeError) as erro:
        enviar(dia, transporte)
    transporte.responder.assert_called_once()
    texto = "".join(format_exception(erro.value))
    assert "DADO_RESERVADO" not in texto
    assert "X-Chave" not in texto
    assert dia["publicacao_autorizada"] is False


def test_resposta_ambigua_mesmo_com_ultimo_estado_valido(dia, transporte):
    def duplicar(pedido):
        codigo, corpo = confirmar(pedido)
        return codigo, b'{"estado":"repetida",' + corpo[1:]

    transporte.responder.side_effect = duplicar
    with pytest.raises(RuntimeError, match="ambíguo"):
        enviar(dia, transporte)
    transporte.responder.assert_called_once()
