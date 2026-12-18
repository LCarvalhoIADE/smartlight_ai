"""Persistência local do Random Forest do no1/sala, ensaio ampliado."""

import re
import subprocess
import warnings
from datetime import datetime, timedelta, timezone
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from platform import python_version

import joblib
import numpy as np
import pandas as pd
import scipy
import sklearn
from sklearn.ensemble import RandomForestRegressor
from sklearn.exceptions import InconsistentVersionWarning


# ============================================================
# 1. Identificação do artefacto e protocolo experimental
# ============================================================

RAIZ = Path(__file__).resolve().parents[3]

FICHEIRO = (
    "ai/models/"
    "no1_sala_rf_corte_20261206T195500Z_v1.joblib"
)

FEATURES = (
    "hora_local",
    "energia_media_mesma_hora_mWh",
)

PARAMETROS = dict(
    n_estimators=100,
    max_depth=3,
    min_samples_leaf=2,
    random_state=42,
    n_jobs=1,
)


# ============================================================
# 2. Metadados esperados
# ============================================================

def _perfil(assinatura):
    """Define o contrato do ajuste experimental aprovado.

    A assinatura é obtida através da configuração histórica
    previamente validada pelos módulos da Fase 1.
    """

    if (
        not isinstance(assinatura, str)
        or not re.fullmatch("[0-9a-f]{64}", assinatura)
    ):
        raise ValueError("Assinatura da configuração inválida.")

    return {
        "nome_modelo": "random_forest_regressor",
        "versao_modelo": "1.0",
        "target": "alvo_energia_mWh",
        "unidade": "mWh",
        "features": FEATURES,
        "corte_treino_utc": "2026-12-06T19:55:00+00:00",

        # Obter também os parâmetros predefinidos do estimador.
        # Esta operação não executa qualquer treino.
        "parametros": RandomForestRegressor(
            **PARAMETROS
        ).get_params(),

        "versoes_dependencias": {
            "python": python_version(),
            "numpy": np.__version__,
            "pandas": pd.__version__,
            "scikit_learn": sklearn.__version__,
        },

        "contexto": {
            "no_id": "no1",
            "divisao": "sala",
            "fuso": "Europe/Lisbon",
            "origem_energia": "corrente_medida_tensao_assumida",
            "tensao_assumida_v": 3.3,
            "potencia_referencia_mW": None,
            "limite_intervalo_segundos": 30,
            "qa_configuracao_id": (
                "no1_sala_bh1750_ld2410c_ina219_v1"
            ),
            "qa_configuracao_sha256": assinatura,
        },
    }


def _formato():
    """Identifica a versão do artefacto e as regras de preparação."""

    return {
        "formato": "smartlight_rf_v1",

        "dias_alvo_treino": (
            "2026-11-03",
            "2026-12-05",
        ),

        "observacoes": 774,

        "joblib": joblib.__version__,
        "scipy": scipy.__version__,

        "preparacao": {
            "versao_dataset": "entradas_v1",
            "hora_emissao_local": 20,
            "janela_dias": 7,
            "margem_sensores_minutos": 5.0,
            "qa_tipo_verificacao": "confirmacao_retrospetiva",
            "apenas_horas_completas": True,
            "imputacao": False,
            "meteorologia": False,
        },
    }


# ============================================================
# 3. Validação do artefacto
# ============================================================

def _validar(dados, perfil):
    """Verifica os metadados, o estimador e os intervalos de treino."""

    esperado = perfil | _formato()

    campos = set(esperado) | {
        "modelo",
        "intervalos_treino",
        "criado_em_utc",
    }

    if not isinstance(dados, dict) or set(dados) != campos:
        raise ValueError("Estrutura do artefacto inválida.")

    # Impedir alterações silenciosas das features, unidades,
    # configuração, versões ou parâmetros experimentais.
    for chave, valor in esperado.items():
        if dados[chave] != valor:
            raise ValueError(
                f"Metadado incompatível: {chave}"
            )

    criado = dados["criado_em_utc"]

    if (
        not isinstance(criado, str)
        or datetime.fromisoformat(criado).utcoffset()
        != timedelta(0)
    ):
        raise ValueError("Data de gravação sem UTC.")

    rf = dados["modelo"]

    if (
        type(rf) is not RandomForestRegressor
        or rf.get_params() != dados["parametros"]
        or tuple(
            getattr(rf, "feature_names_in_", ())
        ) != FEATURES
        or len(
            getattr(rf, "estimators_", ())
        ) != PARAMETROS["n_estimators"]
    ):
        raise ValueError(
            "Estimador incompatível ou sem ajuste."
        )

    # Preservar apenas os identificadores dos intervalos.
    # Os valores das medições e dos alvos ficam excluídos.
    ids = dados["intervalos_treino"]

    if (
        not isinstance(ids, (tuple, list))
        or len(ids) != dados["observacoes"]
    ):
        raise ValueError(
            "Quantidade de observações incompatível."
        )

    inicios = set()

    for item in ids:
        if not isinstance(item, tuple) or len(item) != 4:
            raise ValueError("Chave horária inválida.")

        no, divisao, a, b = item

        if (
            (no, divisao) != ("no1", "sala")
            or not all(
                isinstance(t, datetime)
                and t.utcoffset() == timedelta(0)
                for t in (a, b)
            )
            or a.minute
            or a.second
            or a.microsecond
            or b - a != timedelta(hours=1)
            or a in inicios
        ):
            raise ValueError(
                "Intervalo inválido ou duplicado."
            )

        inicios.add(a)

    # Confirmar os 33 dias do treino aprovado.
    # Nenhum intervalo da semana de teste pode ser incluído.
    dias = {a.date() for a in inicios}

    limites = (
        min(dias).isoformat(),
        max(dias).isoformat(),
    )

    if (
        limites != dados["dias_alvo_treino"]
        or len(dias) != 33
    ):
        raise ValueError(
            "Período de treino incompatível."
        )


# ============================================================
# 4. Proteção do destino
# ============================================================

def _caminho():
    """Restringe as operações ao ficheiro local autorizado."""

    caminho = RAIZ / FICHEIRO

    if caminho.is_symlink() or caminho.resolve() != caminho:
        raise ValueError("Caminho redirecionado.")

    return caminho


def _git(*args):
    """Executa exclusivamente as consultas Git de proteção."""

    return subprocess.run(
        ["git", *args, "--", FICHEIRO],
        cwd=RAIZ,
        capture_output=True,
    ).returncode


# ============================================================
# 5. Gravação do Random Forest
# ============================================================

def guardar_rf(treino, *, configuracao_sha256):
    """Guarda exclusivamente o Random Forest aprovado.

    Devolve o caminho e o SHA-256 que deve ser conservado
    separadamente para verificar a integridade futura.
    """

    caminho = _caminho()

    if caminho.exists():
        raise FileExistsError(caminho)

    # Confirmar que o destino está ignorado e fora do índice Git.
    if (
        _git("ls-files", "--error-unmatch") != 1
        or _git("check-ignore", "-q") != 0
    ):
        raise PermissionError(
            "O Git não confirmou a proteção do destino."
        )

    perfil = _perfil(configuracao_sha256)

    # Utilizar uma lista explícita de campos autorizados.
    # Isto impede a inclusão acidental de históricos ou alvos.
    chaves = set(perfil) | {
        "modelo",
        "intervalos_treino",
    }

    dados = {
        k: treino[k]
        for k in chaves
        if k in treino
    }

    dados.update(_formato())

    # A data real de criação é independente do corte simulado.
    dados["criado_em_utc"] = datetime.now(
        timezone.utc
    ).isoformat()

    _validar(dados, perfil)

    # Preparar o conteúdo em memória antes de criar o ficheiro.
    memoria = BytesIO()

    joblib.dump(
        dados,
        memoria,
        compress=3,
    )

    conteudo = memoria.getvalue()

    # O modo xb impede a substituição de ficheiros existentes,
    # incluindo uma criação concorrente.
    novo = caminho.open("xb")

    try:
        with novo:
            novo.write(conteudo)

    except BaseException:
        caminho.unlink(missing_ok=True)
        raise

    return caminho, sha256(conteudo).hexdigest()


# ============================================================
# 6. Recuperação do Random Forest
# ============================================================

def carregar_rf(sha256_esperado, *, configuracao_sha256):
    """Recupera um artefacto local de origem confiável.

    O SHA-256 esperado deve provir do registo de gravação.
    O ambiente deve manter as versões utilizadas no treino.

    Nunca carregar ficheiros joblib de origem desconhecida.
    """

    perfil = _perfil(configuracao_sha256)

    conteudo = _caminho().read_bytes()

    # Verificar a integridade antes da desserialização.
    if sha256(conteudo).hexdigest() != sha256_esperado:
        raise ValueError(
            "SHA-256 diferente do registado na gravação."
        )

    # O joblib pode executar código durante o carregamento.
    # Utilizar exatamente os bytes previamente verificados.
    try:
        with warnings.catch_warnings():
            warnings.simplefilter(
                "error",
                InconsistentVersionWarning,
            )

            dados = joblib.load(
                BytesIO(conteudo)
            )

    except Exception as erro:
        raise ValueError(
            "Ficheiro inválido ou incompatível."
        ) from erro

    _validar(dados, perfil)

    return dados