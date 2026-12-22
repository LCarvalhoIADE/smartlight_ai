"""Testes locais do gerador com dados e modelo sintéticos."""

import json
import unittest

from copy import deepcopy
from datetime import datetime, timedelta, timezone
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from zoneinfo import ZoneInfo

import pandas as pd

from sklearn.ensemble import RandomForestRegressor

from ai.src.previsao import gerar_previsoes as g
from ai.src.previsao import persistencia as p
from ai.tests.test_previsao.test_persistencia import selecao_pwm, treino_pwm


# ============================================================
# 1. Configuração dos testes
# ============================================================

UTC = timezone.utc
LISBOA = ZoneInfo("Europe/Lisbon")
HORA = timedelta(hours=1)

CFG = "a" * 64
MEDIA = "energia_media_mesma_hora_mWh"


# ============================================================
# 2. Modelo sintético
# ============================================================

def treino_sintetico():
    """
    Cria um estimador exclusivamente para testes.

    A previsão conhecida de 0,25 mWh permite verificar
    os totais diários sem utilizar dados reais.
    """

    perfil = p._perfil(CFG)

    inicio = datetime(
        2026, 11, 3, 1, tzinfo=UTC
    )

    horas = [
        inicio + i * HORA
        for i in range(774)
    ]

    X = pd.DataFrame({
        "hora_local": [t.hour for t in horas],
        MEDIA: [t.hour / 10 for t in horas],
    })

    modelo = RandomForestRegressor(
        **perfil["parametros"]
    )

    modelo.fit(X, [0.25] * len(horas))

    return {
        **perfil,
        "modelo": modelo,
        "intervalos_treino": tuple(
            ("no1", "sala", t, t + HORA)
            for t in horas
        ),
    }


# ============================================================
# 3. Construção de entradas sintéticas
# ============================================================

def calendario(
    rf,
    dia="2026-12-07",
    quantidade=24,
):
    """
    Cria entradas sintéticas para um dia civil local.

    Não utiliza alvos observados nem meteorologia.
    """

    meia_noite = datetime.fromisoformat(dia).replace(
        tzinfo=LISBOA
    )

    inicio = meia_noite.astimezone(UTC)

    emissao = inicio - 4 * HORA

    corte = emissao - timedelta(minutes=5)

    fim = corte.replace(minute=0)

    linhas = []

    for i in range(quantidade):

        instante = inicio + i * HORA

        linhas.append({
            **rf["contexto"],
            "versao_dataset": "entradas_v1",
            "qa_tipo_verificacao": (
                "confirmacao_retrospetiva"
            ),
            "emissao_utc": emissao.isoformat(),
            "data_alvo_local": dia,
            "corte_sensores_utc": corte.isoformat(),
            "margem_sensores_minutos": 5.0,
            "janela_dias": 7,
            "inicio_janela_utc": (
                fim - timedelta(days=7)
            ).isoformat(),
            "fim_janela_exclusivo_utc": fim.isoformat(),
            "inicio_hora_alvo_utc": instante.isoformat(),
            "fim_hora_alvo_utc": (
                instante + HORA
            ).isoformat(),
            "hora_local": instante.astimezone(LISBOA).hour,
            MEDIA: 0.5,
        })

    return emissao, linhas


def bloco(de, ate, instantes):
    """Cria um pequeno histórico artificial."""

    return {
        "no": {
            "no_id": "no1",
            "fuso": "Europe/Lisbon",
        },
        "de": de,
        "ate": ate,
        "mais": False,
        "leituras": [
            {
                "divisao": "sala",
                "ts": t,
                "recebido_ts": t,
                "luz_raw": 10,
                "luz_pct": 10,
                "presenca": 0,
                "led_pct": 0,
                "corrente_ma": 0.0,
                "modo": "auto",
            }
            for t in instantes
        ],
    }


def ficheiro_json(pasta, nome, dados):
    """Prepara um ficheiro temporário para a CLI."""
    caminho = pasta / nome
    caminho.write_text(json.dumps(dados), encoding="utf-8")
    return str(caminho)


# ============================================================
# 4. Testes do gerador
# ============================================================

class TestGerarPrevisoes(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        """
        Guarda e recupera um modelo artificial.

        Utiliza uma pasta temporária e simula as consultas
        de proteção do Git exclusivamente durante o teste.
        """

        cls.pasta = Path(
            cls.enterClassContext(TemporaryDirectory())
        )

        caminho = cls.pasta / "sintetico.joblib"

        cls.enterClassContext(
            patch.object(
                p,
                "_caminho",
                return_value=caminho,
            )
        )

        with patch.object(
            p,
            "_git",
            side_effect=[1, 0],
        ):
            _, cls.sha = p.guardar_rf(
                treino_sintetico(),
                configuracao_sha256=CFG,
            )

        cls.rf = p.carregar_rf(
            cls.sha,
            configuracao_sha256=CFG,
        )

    def setUp(self):

        self.emissao, self.linhas = calendario(
            self.rf
        )

    def prever(self):

        return g._prever_dia(
            self.linhas,
            self.rf,
            self.emissao,
        )

    # --------------------------------------------------------
    # Recuperação e interface de linha de comandos
    # --------------------------------------------------------

    def test_cli_recupera_modelo_e_respeita_corte(self):

        corte = int(
            (
                self.emissao - timedelta(minutes=5)
            ).timestamp()
        )

        a = bloco(
            corte - 30,
            corte - 1,
            [corte - 30, corte - 15],
        )

        b = bloco(
            corte,
            corte + 15,
            [corte, corte + 15],
        )

        argv = [
            "gerar_previsoes",
            "--historico",
            ficheiro_json(self.pasta, "b.json", b),
            ficheiro_json(self.pasta, "a.json", a),
            "--configuracao",
            ficheiro_json(self.pasta, "cfg.json", {}),
            "--data-emissao",
            "2026-12-06",
            "--sha256",
            self.sha,
        ]

        # A configuração e a preparação da Fase 1 são
        # simuladas para isolar o comportamento do gerador.

        with (
            patch("sys.argv", argv),
            patch(
                "sys.stdout",
                new_callable=StringIO,
            ) as saida,
            patch.object(
                g,
                "validar_configuracao",
                return_value=(
                    None, None, CFG, 3.3, None,
                ),
            ),
            patch.object(
                g,
                "preparar_entradas",
                return_value={
                    "linhas": self.linhas,
                },
            ) as preparar,
            patch.object(
                p,
                "carregar_rf",
                wraps=p.carregar_rf,
            ) as carregar,
        ):
            g.main()

        r = json.loads(saida.getvalue())

        carregar.assert_called_once_with(
            self.sha,
            configuracao_sha256=CFG,
        )

        hist, meteo, no, divisao, data, _ = (
            preparar.call_args.args
        )

        self.assertEqual(
            (meteo, no, divisao, data),
            ([], "no1", "sala", "2026-12-06"),
        )

        self.assertEqual(
            preparar.call_args.kwargs["janela_dias"],
            7,
        )

        # A leitura posterior ao corte deve ficar excluída.
        self.assertEqual(
            [x["ts"] for x in hist["leituras"]],
            [corte - 30, corte - 15, corte],
        )

        self.assertEqual(r["unidade"], "mWh")

        self.assertEqual(
            r["total_diario_mWh"],
            6.0,
        )

        self.assertEqual(
            r["cobertura"]["horas_disponiveis"],
            24,
        )

        self.assertEqual(
            r["previsoes"][0]["nome_modelo"],
            "random_forest_regressor",
        )

    # --------------------------------------------------------
    # Rastreabilidade temporal
    # --------------------------------------------------------

    def test_reproducao_distingue_as_datas(self):

        rf = {
            **self.rf,
            "criado_em_utc": (
                "2026-12-17T21:04:11+00:00"
            ),
        }

        r = g._prever_dia(
            self.linhas,
            rf,
            self.emissao,
        )

        self.assertEqual(
            r["natureza"],
            "reproducao_retrospetiva",
        )

        self.assertEqual(
            r["emissao_utc"],
            self.emissao.isoformat(),
        )

        self.assertEqual(
            r["modelo_criado_em_utc"],
            rf["criado_em_utc"],
        )

        self.assertEqual(
            r["corte_treino_utc"],
            rf["corte_treino_utc"],
        )

        self.assertEqual(
            r["corte_sensores_utc"],
            rf["corte_treino_utc"],
        )

        gerado = datetime.fromisoformat(
            r["gerado_em_utc"]
        )

        self.assertEqual(
            gerado.utcoffset(),
            timedelta(0),
        )

    # --------------------------------------------------------
    # Dias com mudança de hora
    # --------------------------------------------------------

    def test_dias_civis_e_hora_repetida(self):

        for dia, n, ocorrencias in (
            ("2027-03-28", 23, 0),
            ("2026-12-07", 24, 1),
            ("2027-10-31", 25, 2),
        ):

            with self.subTest(dia=dia):

                emissao, linhas = calendario(
                    self.rf,
                    dia,
                    n,
                )

                r = g._prever_dia(
                    linhas,
                    self.rf,
                    emissao,
                )

                ps = r["previsoes"]

                self.assertEqual(len(ps), n)

                self.assertEqual(
                    len({
                        x["inicio_hora_alvo_utc"]
                        for x in ps
                    }),
                    n,
                )

                self.assertEqual(
                    len({
                        x["inicio_hora_alvo_local"]
                        for x in ps
                    }),
                    n,
                )

                self.assertEqual(
                    sum(
                        x["hora_local"] == 1
                        for x in ps
                    ),
                    ocorrencias,
                )

                self.assertEqual(
                    r["total_diario_mWh"],
                    n * 0.25,
                )

    # --------------------------------------------------------
    # Features, ausências e energia zero
    # --------------------------------------------------------

    def test_ordem_ausencias_e_zero(self):

        self.linhas[0][MEDIA] = 0.0
        self.linhas[1][MEDIA] = None
        self.linhas[2][MEDIA] = -1.0

        antes = deepcopy(self.linhas)

        with patch.object(
            self.rf["modelo"],
            "predict",
            return_value=[0.0] * 22,
        ) as pred:
            r = self.prever()

        X = pred.call_args.args[0]

        self.assertEqual(
            tuple(X.columns),
            ("hora_local", MEDIA),
        )

        self.assertEqual(
            X.iloc[0][MEDIA],
            0.0,
        )

        ps = r["previsoes"]

        self.assertEqual(
            ps[0]["estado"],
            "disponivel",
        )

        self.assertEqual(
            ps[0]["energia_prevista_mWh"],
            0.0,
        )

        self.assertEqual(
            ps[1]["motivo"],
            "feature_ausente",
        )

        self.assertEqual(
            ps[2]["motivo"],
            "feature_invalida",
        )

        self.assertIsNone(
            ps[1]["energia_prevista_mWh"]
        )

        self.assertEqual(
            r["cobertura"]["horas_disponiveis"],
            22,
        )

        self.assertIsNone(r["total_diario_mWh"])

        self.assertEqual(self.linhas, antes)

    def test_sem_features_nao_usa_baseline(self):

        for linha in self.linhas:
            linha[MEDIA] = None

        with (
            patch.object(
                self.rf["modelo"],
                "predict",
            ) as pred,
            patch.object(
                g.baseline,
                "prever_baseline",
            ) as ref,
        ):
            r = self.prever()

        pred.assert_not_called()
        ref.assert_not_called()

        self.assertEqual(
            r["cobertura"]["horas_indisponiveis"],
            24,
        )

        self.assertTrue(
            all(
                x["motivo"] == "feature_ausente"
                for x in r["previsoes"]
            )
        )

        self.assertIsNone(r["total_diario_mWh"])

    def test_total_zero_valido(self):

        with patch.object(
            self.rf["modelo"],
            "predict",
            return_value=[0.0] * 24,
        ):
            r = self.prever()

        self.assertEqual(
            r["total_diario_mWh"],
            0.0,
        )

        self.assertEqual(
            r["cobertura"]["proporcao"],
            1.0,
        )

    # --------------------------------------------------------
    # Resultados negativos e não finitos
    # --------------------------------------------------------

    def test_resultados_invalidos_e_avaliacao_bruta(self):

        valores = [
            -0.5,
            float("nan"),
            float("inf"),
            -float("inf"),
        ] + [0.25] * 20

        with patch.object(
            self.rf["modelo"],
            "predict",
            return_value=valores,
        ):

            r = self.prever()

            brutas = g.avaliar_modelos._prever_modelo(
                self.rf,
                "random_forest_regressor",
                self.linhas,
            )

        # A avaliação experimental preserva o negativo.
        self.assertEqual(
            brutas[0]["energia_prevista_mWh"],
            -0.5,
        )

        for i, item in enumerate(r["previsoes"][:4]):

            motivo = (
                "previsao_negativa"
                if i == 0
                else "previsao_nao_finita"
            )

            self.assertEqual(item["motivo"], motivo)

            self.assertEqual(
                item["estado"],
                "indisponivel",
            )

            self.assertIsNone(
                item["energia_prevista_mWh"]
            )

        self.assertEqual(
            r["cobertura"]["horas_indisponiveis"],
            4,
        )

        self.assertIsNone(r["total_diario_mWh"])

    # --------------------------------------------------------
    # Rejeição de incompatibilidades
    # --------------------------------------------------------

    def test_rejeita_contexto_regras_e_alvos(self):

        alteracoes = {
            "no_id": "no5",
            "divisao": "quarto",
            "tensao_assumida_v": 5.0,
            "origem_energia": (
                "estimativa_pwm_potencia_assumida"
            ),
            "qa_configuracao_sha256": "b" * 64,
            "janela_dias": 8,
            "margem_sensores_minutos": 10,
            "versao_dataset": "outra",
            "corte_sensores_utc": (
                self.emissao.isoformat()
            ),
            "alvo_energia_mWh": 0.0,
        }

        for campo, valor in alteracoes.items():

            with self.subTest(campo=campo):

                linhas = deepcopy(self.linhas)

                linhas[3][campo] = valor

                with self.assertRaises(ValueError):

                    g._prever_dia(
                        linhas,
                        self.rf,
                        self.emissao,
                    )

    def test_rejeita_ordem_e_unidade_incompativeis(self):

        for campo, valor in (
            ("features", (MEDIA, "hora_local")),
            ("unidade", "Wh"),
        ):

            with self.subTest(campo=campo):

                rf = {
                    **self.rf,
                    campo: valor,
                }

                with self.assertRaises(ValueError):

                    g._prever_dia(
                        self.linhas,
                        rf,
                        self.emissao,
                    )

    def test_rejeita_treino_posterior_ao_corte(self):

        emissao, linhas = calendario(
            self.rf,
            "2026-12-06",
        )

        with self.assertRaises(ValueError):

            g._prever_dia(
                linhas,
                self.rf,
                emissao,
            )

    def test_rejeita_intervalo_duplicado(self):

        self.linhas[1] = self.linhas[0].copy()

        with self.assertRaises(ValueError):
            self.prever()

    def test_rejeita_coluna_obrigatoria_em_falta(self):

        del self.linhas[0][MEDIA]

        with self.assertRaises(ValueError):
            self.prever()

    def test_rejeita_historicos_sobrepostos(self):

        t = int(self.emissao.timestamp()) - 600

        a = bloco(
            t,
            t + 15,
            [t, t + 15],
        )

        with self.assertRaises(ValueError):

            g._historico(
                [a, a],
                self.emissao,
            )


class TestSelecaoPorInstalacao(unittest.TestCase):
    """Exercita a preparação real com artefactos e leituras fictícios."""

    def setUp(self):
        self.raiz = Path(self.enterContext(TemporaryDirectory())).resolve()
        self.enterContext(patch.object(p, "RAIZ", self.raiz))
        self.enterContext(patch.object(p, "_git", side_effect=[1, 0]))

    def historico(self, selecao, dia="2026-12-05"):
        inicio = datetime.fromisoformat(dia).replace(tzinfo=ZoneInfo(selecao.fuso))
        de = int(inicio.timestamp())
        ate = de + 86400
        dados = bloco(de, ate, range(de, ate + 1, 30))
        dados["no"].update(
            no_id=selecao.no, fuso=selecao.fuso, sensor_luz="digital",
            latitude=45.0, longitude=5.0,
        )
        for leitura in dados["leituras"]:
            leitura["divisao"] = selecao.divisao
        return dados

    def test_equivalencia_original_e_explicita_sem_recurso_a_outra_revisao(self):
        # A configuração é fictícia, mas respeita o perfil fixo do no1.
        treino = treino_sintetico()
        contexto = treino["contexto"]
        cfg = selecao_pwm(no="no1", divisao="sala").registo
        cfg.update(
            configuracao_id=contexto["qa_configuracao_id"],
            origem_energia=contexto["origem_energia"],
            tensao_assumida_v=3.3,
            potencia_referencia_mW=None,
        )
        selecao = p.SelecaoRF("no1", "sala", "v1", cfg, "Europe/Lisbon")
        assinatura = g.validar_configuracao(cfg, "no1", "sala")[2]
        contexto["qa_configuracao_sha256"] = assinatura
        caminho, digest = p.guardar_rf(treino, configuracao_sha256=assinatura)
        self.assertEqual(caminho, self.raiz / p.FICHEIRO)

        args = (self.historico(selecao), cfg, "2026-12-06")
        anterior = g.gerar_previsoes(*args, sha256_esperado=digest)
        explicita = g.gerar_previsoes(
            *args, sha256_esperado=digest, no="no1", divisao="sala", versao="v1"
        )
        anterior.pop("gerado_em_utc")
        explicita.pop("gerado_em_utc")
        self.assertEqual(explicita, anterior)
        self.assertEqual(explicita["total_diario_mWh"], 6.0)

        # Nem uma revisão em falta nem outro nó podem recorrer ao original.
        outra = selecao_pwm()
        with patch.object(p.joblib, "load") as ler:
            with self.assertRaises(FileNotFoundError):
                g.gerar_previsoes(
                    *args, sha256_esperado=digest,
                    no="no1", divisao="sala", versao="v2",
                )
            with self.assertRaises(FileNotFoundError):
                g.gerar_previsoes(
                    self.historico(outra), outra.registo, "2026-12-06",
                    sha256_esperado=digest, no=outra.no,
                    divisao=outra.divisao, versao=outra.versao,
                )
            ler.assert_not_called()
        self.assertFalse((caminho.parent / "no1").exists())
        self.assertFalse((caminho.parent / outra.no).exists())

    def test_cli_seleciona_revisao_pwm_no_fuso_do_historico(self):
        selecao = selecao_pwm("quarto", "v2")
        _, digest = p.guardar_rf(treino_pwm(selecao), selecao=selecao)
        historico = self.historico(selecao, "2027-10-29")

        argv = [
            "gerar_previsoes",
            "--historico", ficheiro_json(self.raiz, "dia.json", historico),
            "--configuracao", ficheiro_json(self.raiz, "cfg.json", selecao.registo),
            "--data-emissao", "2027-10-30",
            "--sha256", digest,
            "--no", selecao.no,
            "--divisao", selecao.divisao,
            "--versao", selecao.versao,
        ]
        with patch("sys.argv", argv), patch("sys.stdout", new_callable=StringIO) as saida:
            g.main()

        resultado = json.loads(saida.getvalue())
        contexto = resultado["contexto"]
        self.assertEqual(contexto["fuso"], "Europe/Zurich")
        self.assertEqual(contexto["potencia_referencia_mW"], 18.5)
        self.assertIsNone(contexto["tensao_assumida_v"])
        self.assertEqual(resultado["emissao_utc"], "2027-10-30T18:00:00+00:00")
        self.assertEqual(resultado["corte_sensores_utc"], "2027-10-30T17:55:00+00:00")
        previsoes = resultado["previsoes"]
        self.assertEqual(len(previsoes), 25)
        self.assertEqual(len({x["inicio_hora_alvo_utc"] for x in previsoes}), 25)
        self.assertEqual(sum(x["hora_local"] == 2 for x in previsoes), 2)
        self.assertEqual(
            {(x["no_id"], x["divisao"]) for x in previsoes},
            {("no_teste", "quarto")},
        )
        self.assertEqual(resultado["total_diario_mWh"], 12.5)

    def test_outra_divisao_nao_completa_hora_com_leitura_tardia(self):
        selecao = selecao_pwm()
        _, digest = p.guardar_rf(treino_pwm(selecao), selecao=selecao)
        historico = self.historico(selecao)
        leituras = historico["leituras"]
        leituras.extend([
            dict(leitura, divisao="quarto", led_pct=100)
            for leitura in leituras
        ])
        corte = datetime(2026, 12, 6, 18, 55, tzinfo=UTC)
        leituras[1]["recebido_ts"] = int(corte.timestamp()) + 1

        resultado = g.gerar_previsoes(
            historico, selecao.registo, "2026-12-06", sha256_esperado=digest,
            no=selecao.no, divisao=selecao.divisao, versao=selecao.versao,
        )
        self.assertEqual(resultado["cobertura"]["horas_disponiveis"], 23)
        self.assertEqual(resultado["previsoes"][0]["motivo"], "feature_ausente")
        self.assertIsNone(resultado["total_diario_mWh"])

    def test_selecao_incompleta_falha_antes_da_recuperacao(self):
        with patch.object(p, "carregar_rf") as carregar:
            for campo in ("no", "divisao", "versao"):
                with self.subTest(ausente=campo):
                    opcoes = dict(no="no1", divisao="sala", versao="v1")
                    del opcoes[campo]
                    with self.assertRaisesRegex(ValueError, "em conjunto"):
                        g.gerar_previsoes(
                            [], {}, "2026-12-06", sha256_esperado=CFG, **opcoes
                        )
            carregar.assert_not_called()

    def test_rejeita_historicos_incompativeis_com_a_instalacao(self):
        selecao = selecao_pwm()
        _, digest = p.guardar_rf(treino_pwm(selecao), selecao=selecao)
        base = self.historico(selecao)
        base["leituras"] = base["leituras"][:2]
        for campo, valor in (
            ("no_id", "outro"),
            ("fuso", "Europe/Lisbon"),
            ("fuso", None),
            ("sensor_luz", "lux"),
            ("divisao", "quarto"),
            ("ambito_eletrico", {"tipo": "total_circuitos"}),
        ):
            with self.subTest(campo=campo, valor=valor):
                historico = deepcopy(base)
                if campo in ("divisao", "ambito_eletrico"):
                    for leitura in historico["leituras"]:
                        leitura[campo] = valor
                else:
                    historico["no"][campo] = valor
                with self.assertRaises(ValueError):
                    g.gerar_previsoes(
                        historico, selecao.registo, "2026-12-06",
                        sha256_esperado=digest, no=selecao.no,
                        divisao=selecao.divisao, versao=selecao.versao,
                    )
