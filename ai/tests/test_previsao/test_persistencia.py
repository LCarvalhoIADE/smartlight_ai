"""Testes de persistência do Random Forest.

Utilizam dados sintéticos e uma pasta temporária.
Nenhum teste utiliza a pasta real de modelos.
"""

import unittest
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import call, patch

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestRegressor

from ai.src.previsao import persistencia as p
from ai.src.previsao.treinar_modelos import treinar_random_forest
from ai.tests.test_previsao.test_treinar_modelos import criar_linha


CFG = "a" * 64


def selecao_pwm(divisao="corredor", versao="v1", no="no_teste"):
    """Instalação fictícia sem fuso no registo de configuração."""
    registo = {
        "configuracao_id": f"{no}_{divisao}_teste",
        "no_id": no,
        "divisao": divisao,
        "inicio_utc": "2026-11-01T00:00:00+00:00",
        "confirmado_ate_utc": "2027-12-01T00:00:00+00:00",
        "sensor_luz": "digital",
        "unidade_luz_raw": "estado_0_1",
        "sensor_presenca": "PIR",
        "numero_leds": 1,
        "ligacoes": "Circuito fictício",
        "fonte_confirmacao": "Teste",
        "origem_energia": "estimativa_pwm_potencia_assumida",
        "potencia_referencia_mW": 18.5,
    }
    return p.SelecaoRF(no, divisao, versao, registo, "Europe/Zurich")


def treino_pwm(selecao, energia=0.5):
    """Treina só com as 24 horas sintéticas de 03/11 em Zurique."""
    cfg = selecao.registo
    _, _, assinatura, tensao, potencia = p.validar_configuracao(
        cfg, selecao.no, selecao.divisao
    )
    linhas = []
    for hora in range(24):
        linha = criar_linha(hora, energia)
        linha.update(
            no_id=selecao.no,
            divisao=selecao.divisao,
            fuso=selecao.fuso,
            qa_configuracao_id=cfg["configuracao_id"],
            qa_configuracao_sha256=assinatura,
            alvo_configuracao_id=cfg["configuracao_id"],
            alvo_configuracao_sha256=assinatura,
        )
        for prefixo in ("", "alvo_"):
            linha[prefixo + "origem_energia"] = cfg["origem_energia"]
            linha[prefixo + "tensao_assumida_v"] = tensao
            linha[prefixo + "potencia_referencia_mW"] = potencia

        # Em novembro, a meia-noite de Zurique começa às 23h UTC da véspera.
        for campo in (
            "emissao_utc", "corte_sensores_utc", "inicio_hora_alvo_utc",
            "fim_hora_alvo_utc", "alvo_avaliado_em_utc",
        ):
            instante = datetime.fromisoformat(linha[campo])
            linha[campo] = (instante - timedelta(hours=1)).isoformat()
        linhas.append(linha)

    return treinar_random_forest(linhas, "2026-11-04T18:55:00+00:00")


class TestPersistencia(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        """Preparar um modelo exclusivamente para os testes."""

        inicio = datetime(
            2026, 11, 3, 1,
            tzinfo=timezone.utc,
        )

        horas = [
            inicio + timedelta(hours=i)
            for i in range(774)
        ]

        cls.X = pd.DataFrame({
            "hora_local": [
                t.hour for t in horas
            ],
            "energia_media_mesma_hora_mWh": (
                np.arange(774) % 7 / 10
            ),
        })

        modelo = RandomForestRegressor(
            **p.PARAMETROS
        ).fit(
            cls.X,
            cls.X["hora_local"] / 10
        )

        cls.treino = {
            **p._perfil(CFG),

            "modelo": modelo,

            "intervalos_treino": tuple(
                (
                    "no1",
                    "sala",
                    t,
                    t + timedelta(hours=1),
                )
                for t in horas
            ),

            # Estes campos nunca devem chegar ao artefacto.
            "historico": "não exportar",
            "alvos_teste": "não exportar",
        }

    def setUp(self):
        """Criar um destino temporário para cada teste."""

        pasta = TemporaryDirectory()

        self.addCleanup(pasta.cleanup)

        raiz = Path(pasta.name).resolve()

        self.caminho = raiz / p.FICHEIRO

        self.caminho.parent.mkdir(
            parents=True
        )

        self.enterContext(
            patch.object(p, "RAIZ", raiz)
        )

        # Simular os resultados das consultas Git.
        self.git = self.enterContext(
            patch.object(
                p,
                "_git",
                side_effect=[1, 0],
            )
        )

    def guardar(self):
        return p.guardar_rf(
            self.treino,
            configuracao_sha256=CFG,
        )

    def carregar(self, digest):
        return p.carregar_rf(
            digest,
            configuracao_sha256=CFG,
        )

    def test_recuperacao_e_equivalencia(self):
        """As previsões devem permanecer exatamente iguais."""

        antes = self.treino["modelo"].predict(self.X)

        caminho, digest = self.guardar()
        dados = self.carregar(digest)

        self.assertEqual(
            caminho,
            self.caminho,
        )

        self.assertEqual(
            digest,
            sha256(caminho.read_bytes()).hexdigest(),
        )

        self.assertEqual(dados["observacoes"], 774)

        self.assertEqual(
            dados["features"],
            tuple(self.X.columns),
        )

        self.assertEqual(
            dados["preparacao"]["janela_dias"],
            7,
        )

        self.assertEqual(
            dados["formato"],
            "smartlight_rf_v1",
        )

        self.assertNotEqual(
            dados["criado_em_utc"],
            dados["corte_treino_utc"],
        )

        for campo in p._perfil(CFG):
            self.assertEqual(
                dados[campo],
                self.treino[campo],
            )

        self.assertNotIn("historico", dados)
        self.assertNotIn("alvos_teste", dados)

        np.testing.assert_array_equal(
            antes,
            dados["modelo"].predict(self.X),
        )

    def test_recusa_sobrescrita(self):
        """Um ficheiro existente deve permanecer intacto."""

        self.caminho.write_bytes(b"original")

        with self.assertRaises(FileExistsError):
            self.guardar()

        self.assertEqual(
            self.caminho.read_bytes(),
            b"original",
        )

    def test_git_sem_protecao(self):
        """Bloquear destinos acompanhados ou não ignorados."""

        for codigos in (
            [0],
            [1, 1],
            [1, 128],
        ):
            with self.subTest(codigos=codigos):
                self.git.side_effect = codigos

                with self.assertRaises(PermissionError):
                    self.guardar()

                self.assertFalse(
                    self.caminho.exists()
                )

    def test_hash_verificado_antes_da_leitura_joblib(self):
        """Um ficheiro alterado deve ser recusado antes da leitura."""

        _, digest = self.guardar()

        self.caminho.write_bytes(b"alterado")

        with patch.object(p.joblib, "load") as ler:
            with self.assertRaises(ValueError):
                self.carregar(digest)

            ler.assert_not_called()

    def test_ficheiro_invalido(self):
        """Um ficheiro vazio não representa um modelo válido."""

        self.caminho.write_bytes(b"")

        with self.assertRaises(ValueError):
            self.carregar(
                sha256(b"").hexdigest()
            )

    def test_recusa_configuracao_diferente(self):
        """Impedir a utilização com outra configuração histórica."""

        _, digest = self.guardar()

        with self.assertRaises(ValueError):
            p.carregar_rf(
                digest,
                configuracao_sha256="b" * 64,
            )

    def test_metadados_incompativeis(self):
        """Verificar incompatibilidades nos campos obrigatórios."""

        _, digest = self.guardar()

        original = self.carregar(digest)

        alteracoes = [
            ("features", p.FEATURES[::-1]),
            ("unidade", "Wh"),
            ("observacoes", 775),
            ("formato", "desconhecido"),
            ("versoes_dependencias", {}),
            ("preparacao", {}),
            ("intervalos_treino", ()),
            ("modelo", None),
            ("parametros", {}),
        ]

        for campo, valor in alteracoes:
            with self.subTest(campo=campo):

                alterado = dict(
                    original,
                    **{campo: valor},
                )

                # Fixar a referência dos bytes sintéticos antes da gravação.
                memoria = BytesIO()
                joblib.dump(alterado, memoria)
                conteudo = memoria.getvalue()
                referencia = sha256(conteudo).hexdigest()
                self.caminho.write_bytes(conteudo)

                with self.assertRaises(ValueError):
                    self.carregar(referencia)

    def test_campo_ausente(self):
        """Recusar a gravação quando falta o contexto."""

        incompleto = self.treino.copy()

        del incompleto["contexto"]

        with self.assertRaises(ValueError):
            p.guardar_rf(
                incompleto,
                configuracao_sha256=CFG,
            )

        self.assertFalse(
            self.caminho.exists()
        )

    def test_recusa_intervalo_da_semana_de_teste(self):
        """Impedir a inclusão de um alvo da semana reservada."""

        a = datetime(
            2026, 12, 7,
            tzinfo=timezone.utc,
        )

        ids = list(
            self.treino["intervalos_treino"]
        )

        ids[-1] = (
            "no1",
            "sala",
            a,
            a + timedelta(hours=1),
        )

        with self.assertRaisesRegex(
            ValueError,
            "Período",
        ):
            p.guardar_rf(
                dict(
                    self.treino,
                    intervalos_treino=ids,
                ),
                configuracao_sha256=CFG,
            )

        self.assertFalse(
            self.caminho.exists()
        )

    def test_destinos_por_divisao_e_revisao(self):
        """Cada gravação verifica o seu destino e preserva as restantes."""
        self.git.side_effect = [1, 0] * 3
        gravados = []
        for divisao, versao, valor in (
            ("corredor", "v1", 0.25),
            ("quarto", "v1", 0.5),
            ("corredor", "v2", 0.75),
        ):
            selecao = selecao_pwm(divisao, versao)
            treino = treino_pwm(selecao, valor)
            caminho, digest = p.guardar_rf(treino, selecao=selecao)
            relativo = f"ai/models/no_teste/{divisao}/{versao}/modelo.joblib"
            self.assertEqual(caminho, p.RAIZ / relativo)
            self.assertEqual(self.git.call_args_list[-2:], [
                call("ls-files", "--error-unmatch", relativo=relativo),
                call("check-ignore", "-q", relativo=relativo),
            ])
            with self.assertRaises(FileExistsError):
                p.guardar_rf(treino, selecao=selecao)
            gravados.append((selecao, digest, valor))

        for selecao, digest, valor in gravados:
            dados = p.carregar_rf(digest, selecao=selecao)
            self.assertEqual(dados["revisao_artefacto"], selecao.versao)
            self.assertEqual(dados["versao_modelo"], "1.0")
            self.assertEqual(dados["formato"], "smartlight_rf_v1")
            self.assertEqual(dados["observacoes"], 24)
            self.assertEqual(dados["dias_alvo_treino"], ("2026-11-03",) * 2)
            self.assertEqual(dados["contexto"]["divisao"], selecao.divisao)
            self.assertEqual(dados["modelo"].predict(self.X.iloc[:1])[0], valor)

        self.assertFalse(self.caminho.exists())
        
    def test_recusa_artefacto_novo_sem_revisao(self):
        """
        Rejeitar um novo artefacto sem identificação da revisão,
        mesmo quando o SHA-256 corresponde ao conteúdo preparado.
        """

        # Criar um artefacto sintético no ambiente temporário
        # já utilizado pelos restantes testes.
        selecao = selecao_pwm()

        caminho, digest = p.guardar_rf(
            treino_pwm(selecao),
            selecao=selecao,
        )

        # Confirmar primeiro que o artefacto original é válido.
        dados = p.carregar_rf(
            digest,
            selecao=selecao,
        )

        # Remover exclusivamente o metadado da revisão.
        self.assertEqual(
            dados.pop("revisao_artefacto"),
            selecao.versao,
        )

        # Preparar os novos bytes e a respetiva referência
        # de integridade antes da escrita.
        memoria = BytesIO()
        joblib.dump(dados, memoria)

        conteudo = memoria.getvalue()
        referencia = sha256(conteudo).hexdigest()

        caminho.write_bytes(conteudo)

        # A rejeição deve ocorrer pela estrutura incompleta,
        # sem decorrer de uma divergência de SHA-256.
        with self.assertRaisesRegex(
            ValueError,
            r"^Estrutura do artefacto inválida\.$",
        ):
            p.carregar_rf(
                referencia,
                selecao=selecao,
            )

    def test_copia_nao_muda_revisao_nem_divisao(self):
        selecao = selecao_pwm()
        original, digest = p.guardar_rf(treino_pwm(selecao), selecao=selecao)
        for outra in (selecao_pwm(versao="v2"), selecao_pwm("quarto")):
            with self.subTest(divisao=outra.divisao, versao=outra.versao):
                relativo, _, _ = p._selecionar(None, outra)
                copia = p.RAIZ / relativo
                copia.parent.mkdir(parents=True)
                copia.write_bytes(original.read_bytes())
                with self.assertRaises(ValueError):
                    p.carregar_rf(digest, selecao=outra)

    def test_rejeita_configuracao_ou_referencia_divergente(self):
        selecao = selecao_pwm()
        _, digest = p.guardar_rf(treino_pwm(selecao), selecao=selecao)
        for alteracao in (
            {"potencia_referencia_mW": 17.9},
            {"sensor_presenca": "outro"},
            {"fuso": "Europe/Lisbon"},
            {"inicio_utc": "2026-11-03T00:00:00+00:00"},
        ):
            with self.subTest(alteracao=alteracao):
                outra = replace(selecao, registo=selecao.registo | alteracao)
                with self.assertRaises(ValueError):
                    p.carregar_rf(digest, selecao=outra)

    def test_novo_destino_sem_protecao_nao_cria_pastas(self):
        selecao = selecao_pwm()
        self.git.side_effect = [1, 1]
        with self.assertRaises(PermissionError):
            p.guardar_rf(treino_pwm(selecao), selecao=selecao)
        self.assertFalse((self.caminho.parent / selecao.no).exists())

    def test_rejeita_componentes_de_caminho_invalidos(self):
        selecao = selecao_pwm()
        for campo, valor in (
            ("no", "../outro"), ("divisao", "aux"), ("divisao", r"a\b"),
            ("versao", "v0"), ("versao", "v1/../v2"), ("versao", "1.0"),
        ):
            with self.subTest(campo=campo, valor=valor):
                outra = replace(selecao, **{campo: valor})
                with self.assertRaisesRegex(ValueError, "Identificador|Revisão"):
                    p.carregar_rf(CFG, selecao=outra)

    def test_recusa_diretorio_redirecionado_antes_de_ler_ou_gravar(self):
        selecao = selecao_pwm()
        pasta = self.caminho.parent / selecao.no / selecao.divisao
        # Simula uma junção sem criar ligações no sistema de ficheiros.
        with patch.object(
            Path, "is_junction", autospec=True, side_effect=lambda d: d == pasta
        ):
            with self.assertRaisesRegex(ValueError, "redirecionado"):
                p.carregar_rf(CFG, selecao=selecao)
            with self.assertRaisesRegex(ValueError, "redirecionado"):
                p.guardar_rf(self.treino, selecao=selecao)
        self.git.assert_not_called()
        self.assertFalse(pasta.exists())

    def test_no5_e_ambitos_agregados_nao_sao_divisoes(self):
        selecao = selecao_pwm()
        agregado = selecao.registo | {"ambito_energia": "total_iluminacao"}
        for invalida in (
            selecao_pwm(no="no5", divisao="sala"),
            selecao_pwm("total_iluminacao"),
            selecao_pwm("total_circuitos"),
            replace(selecao, registo=agregado),
        ):
            with self.subTest(no=invalida.no, divisao=invalida.divisao):
                with self.assertRaisesRegex(ValueError, "agregado"):
                    p.carregar_rf(CFG, selecao=invalida)
