"""Testes de persistência do Random Forest.

Utilizam dados sintéticos e uma pasta temporária.
Nenhum teste utiliza a pasta real de modelos.
"""

import unittest
from datetime import datetime, timedelta, timezone
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestRegressor

from ai.src.previsao import persistencia as p


CFG = "a" * 64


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

                # Simular um artefacto incompatível apenas
                # dentro da pasta temporária dos testes.
                joblib.dump(
                    alterado,
                    self.caminho,
                )

                with self.assertRaises(ValueError):
                    self.carregar(
                        sha256(
                            self.caminho.read_bytes()
                        ).hexdigest()
                    )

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