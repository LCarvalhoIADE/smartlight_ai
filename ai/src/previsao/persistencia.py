"""Persistência local do Random Forest por nó, divisão e revisão."""

import re
import subprocess
import warnings
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from platform import python_version
from zoneinfo import ZoneInfo

import joblib
import numpy as np
import pandas as pd
import scipy
import sklearn
from sklearn.ensemble import RandomForestRegressor
from sklearn.exceptions import InconsistentVersionWarning

from ai.src.verificar_configuracao_historica import validar_configuracao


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
# 3. Seleção explícita do modelo
# ============================================================

@dataclass(frozen=True)
class SelecaoRF:
    """
    Identifica uma instalação e a revisão do seu modelo.

    O registo é validado através da configuração histórica.
    A revisão identifica uma gravação do modelo.
    """

    no: str
    divisao: str
    versao: str
    registo: dict
    fuso: str


def _validar_ambito(dados, no, divisao):
    """Impede atribuir a uma divisão o consumo de vários circuitos."""
    if not isinstance(dados, dict):
        raise ValueError("Metadados da instalação inválidos.")

    if dados.get("no_id", no) != no or dados.get("divisao", divisao) != divisao:
        raise ValueError("Nó ou divisão incompatível com a seleção.")

    # No no5 a corrente dos dois LEDs é transportada na divisão sala.
    ambito = dados.get("ambito_eletrico", {})
    if (
        no == "no5"
        or divisao in ("total_iluminacao", "total_circuitos")
        or not isinstance(ambito, dict)
        or ambito.get("tipo", "divisao") != "divisao"
        or ambito.get("divisao", divisao) != divisao
        or any(
            fonte.get("ambito_energia", "divisao") != "divisao"
            or "divisoes_abrangidas" in fonte
            or "divisao_origem_corrente" in fonte
            or "circuitos_ids" in fonte
            for fonte in (dados, ambito)
        )
    ):
        raise ValueError("O consumo agregado exige um tratamento próprio.")


def _selecionar(assinatura, selecao):
    """
    Determina o caminho, o perfil esperado e os limites
    temporais da configuração.

    Preserva a utilização original do no1/sala.
    """

    if selecao is None:
        return FICHEIRO, _perfil(assinatura), None

    if not isinstance(selecao, SelecaoRF):
        raise ValueError("Seleção RF inválida.")

    no = selecao.no
    divisao = selecao.divisao
    versao = selecao.versao

    # Impedir caminhos relativos, separadores e nomes
    # reservados pelo Windows.

    for parte in (no, divisao):

        if (
            not isinstance(parte, str)
            or not re.fullmatch(
                r"[a-z0-9][a-z0-9_-]*",
                parte,
            )
            or re.fullmatch(
                r"con|prn|aux|nul|com[0-9]|lpt[0-9]",
                parte,
            )
        ):
            raise ValueError(
                "Identificador de nó ou divisão inválido."
            )

    if (
        not isinstance(versao, str)
        or not re.fullmatch(
            r"v[1-9][0-9]*",
            versao,
        )
    ):
        raise ValueError(
            "Revisão inválida. Usa v1, v2, etc."
        )

    registo = selecao.registo
    _validar_ambito(registo, no, divisao)

    inicio, fim, chave, tensao, potencia = (
        validar_configuracao(
            registo,
            no,
            divisao,
        )
    )

    if assinatura is not None and chave != assinatura:
        raise ValueError(
            "Assinatura diferente da configuração selecionada."
        )

    fuso = selecao.fuso

    if (
        not isinstance(fuso, str)
        or registo.get("fuso", fuso) != fuso
    ):
        raise ValueError(
            "Fuso incompatível com a instalação."
        )

    try:
        ZoneInfo(fuso)
    except (ValueError, KeyError) as erro:
        raise ValueError(
            "Fuso inválido."
        ) from erro

    # Reutilizar o perfil experimental aprovado.
    # Manter algoritmo, unidade, features e hiperparâmetros.

    perfil = _perfil(chave)

    contexto = {
        **perfil["contexto"],
        "no_id": no,
        "divisao": divisao,
        "fuso": fuso,
        "origem_energia": registo["origem_energia"],
        "tensao_assumida_v": tensao,
        "potencia_referencia_mW": potencia,
        "qa_configuracao_id": registo["configuracao_id"],
    }

    # Esta combinação identifica sempre o artefacto original.
    # O ficheiro existente permanece na localização atual.

    if (no, divisao, versao) == (
        "no1",
        "sala",
        "v1",
    ):

        if contexto != perfil["contexto"]:
            raise ValueError(
                "Configuração incompatível com o no1 original."
            )

        return FICHEIRO, perfil, (inicio, fim)

    # O corte fixo pertence exclusivamente ao primeiro ajuste.
    # Os novos artefactos conservam o respetivo corte de treino.

    del perfil["corte_treino_utc"]

    perfil["contexto"] = contexto
    # Uma cópia noutra pasta não passa a ser uma nova revisão.
    # O artefacto original acima conserva a estrutura anterior.
    perfil["revisao_artefacto"] = versao

    relativo = (
        f"ai/models/{no}/{divisao}/"
        f"{versao}/modelo.joblib"
    )

    return relativo, perfil, (inicio, fim)


# ============================================================
# 4. Validação dos intervalos de treino
# ============================================================

def _ajuste(dados, perfil, limites):
    """
    Confere os intervalos UTC e calcula os dias civis
    correspondentes ao fuso da instalação.
    """

    ids = dados.get("intervalos_treino")

    if (
        not isinstance(ids, (tuple, list))
        or not ids
    ):
        raise ValueError(
            "Intervalos de treino ausentes."
        )

    texto = dados.get("corte_treino_utc")

    if not isinstance(texto, str):
        raise ValueError(
            "Corte de treino ausente."
        )

    corte = datetime.fromisoformat(texto)

    if corte.utcoffset() != timedelta(0):
        raise ValueError(
            "O corte do treino deve estar em UTC."
        )

    ctx = perfil["contexto"]

    zona = ZoneInfo(ctx["fuso"])

    inicios = set()

    for item in ids:

        if not isinstance(item, tuple) or len(item) != 4:
            raise ValueError(
                "Chave horária inválida."
            )

        no, divisao, a, b = item

        if (
            (no, divisao) != (
                ctx["no_id"],
                ctx["divisao"],
            )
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

        # Impedir a utilização de alvos posteriores
        # ao corte de disponibilidade do treino.
        if b > corte:
            raise ValueError(
                "Período de treino incompatível. "
                "O intervalo termina depois do corte."
            )

        if (
            limites is not None
            and not limites[0] <= a < b <= limites[1]
        ):
            raise ValueError(
                "Treino fora da configuração confirmada."
            )

        inicios.add(a)

    # Determinar as datas civis segundo o fuso do nó.

    dias = {
        a.astimezone(zona).date()
        for a in inicios
    }

    periodo = (
        min(dias).isoformat(),
        max(dias).isoformat(),
    )

    formato = _formato()

    # Preservar integralmente o protocolo congelado
    # do primeiro modelo aprovado.

    if "corte_treino_utc" in perfil:

        if (
            len(dias) != 33
            or periodo != formato["dias_alvo_treino"]
            or len(ids) != formato["observacoes"]
            or texto != perfil["corte_treino_utc"]
        ):
            raise ValueError(
                "Ajuste incompatível com o no1 original."
            )

    else:

        # Para futuros modelos, determinar os metadados
        # através dos intervalos efetivamente utilizados.

        formato["dias_alvo_treino"] = periodo
        formato["observacoes"] = len(ids)

    return formato


# ============================================================
# 5. Validação do artefacto
# ============================================================

def _validar(
    dados,
    perfil,
    limites=None,
    *,
    novo=False,
):
    """
    Valida os metadados, estimador e regras de preparação.

    Durante a gravação, conserva exclusivamente
    os campos autorizados.
    """

    if not isinstance(dados, dict):
        raise ValueError(
            "Estrutura do artefacto inválida."
        )

    formato = _ajuste(
        dados,
        perfil,
        limites,
    )

    obrigatorios = {
        "modelo",
        "intervalos_treino",
        "corte_treino_utc",
    }

    if novo:

        contexto = perfil["contexto"]
        _validar_ambito(dados, contexto["no_id"], contexto["divisao"])

        # Rejeitar metadados de preparação incompatíveis
        # caso já tenham sido fornecidos.

        if any(
            chave in dados and dados[chave] != valor
            for chave, valor in formato.items()
        ):
            raise ValueError(
                "Metadados de preparação incompatíveis."
            )

        # Evitar a inclusão de históricos brutos,
        # valores dos alvos ou diagnósticos adicionais.

        chaves = set(perfil) | obrigatorios

        dados = {
            chave: dados[chave]
            for chave in chaves
            if chave in dados
        }

        dados.update(formato)

        if "revisao_artefacto" in perfil:
            dados.setdefault("revisao_artefacto", perfil["revisao_artefacto"])

        dados["criado_em_utc"] = datetime.now(
            timezone.utc
        ).isoformat()

    esperado = perfil | formato

    campos = (
        set(esperado)
        | obrigatorios
        | {"criado_em_utc"}
    )

    if set(dados) != campos:
        raise ValueError(
            "Estrutura do artefacto inválida."
        )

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
        raise ValueError(
            "Data de gravação sem UTC."
        )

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

    return dados


# ============================================================
# 6. Proteção dos destinos
# ============================================================

def _caminho(relativo=FICHEIRO):
    """
    Restringe os artefactos à pasta de modelos.

    Rejeita caminhos exteriores, ligações simbólicas
    e redirecionamentos de diretórios.
    """

    partes = Path(relativo).parts

    if (
        partes[:2] != ("ai", "models")
        or ".." in partes
    ):
        raise ValueError(
            "Destino fora da pasta de modelos."
        )

    caminho = RAIZ

    for parte in partes:

        caminho = caminho / parte

        if (
            caminho.is_symlink()
            or caminho.is_junction()
            or caminho.resolve() != caminho
        ):
            raise ValueError(
                "Caminho redirecionado."
            )

    return caminho


def _git(*args, relativo=FICHEIRO):
    """Executa as consultas de proteção do destino."""

    return subprocess.run(
        ["git", *args, "--", relativo],
        cwd=RAIZ,
        capture_output=True,
    ).returncode


# ============================================================
# 7. Gravação do Random Forest
# ============================================================

def guardar_rf(
    treino,
    *,
    configuracao_sha256=None,
    selecao=None,
):
    """
    Guarda uma nova revisão do Random Forest.

    Mantém a compatibilidade com a utilização anterior
    e recusa a substituição de ficheiros existentes.
    """

    relativo, perfil, limites = _selecionar(
        configuracao_sha256,
        selecao,
    )

    caminho = _caminho(relativo)

    if caminho.exists():
        raise FileExistsError(caminho)

    # Validar o destino efetivamente selecionado.

    if (
        _git(
            "ls-files",
            "--error-unmatch",
            relativo=relativo,
        ) != 1
        or _git(
            "check-ignore",
            "-q",
            relativo=relativo,
        ) != 0
    ):
        raise PermissionError(
            "O Git não confirmou a proteção do destino."
        )

    dados = _validar(
        treino,
        perfil,
        limites,
        novo=True,
    )

    # Preparar o artefacto em memória.

    memoria = BytesIO()

    joblib.dump(
        dados,
        memoria,
        compress=3,
    )

    conteudo = memoria.getvalue()

    # Criar diretórios apenas depois das validações.

    caminho.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    caminho = _caminho(relativo)

    novo = caminho.open("xb")

    try:
        with novo:
            novo.write(conteudo)

    except BaseException:
        caminho.unlink(missing_ok=True)
        raise

    return caminho, sha256(conteudo).hexdigest()


# ============================================================
# 8. Recuperação do Random Forest
# ============================================================

def carregar_rf(
    sha256_esperado,
    *,
    configuracao_sha256=None,
    selecao=None,
):
    """
    Recupera um artefacto local de origem confiável.

    Verifica a integridade antes da desserialização
    e valida a correspondência com a instalação.
    """

    relativo, perfil, limites = _selecionar(
        configuracao_sha256,
        selecao,
    )

    conteudo = _caminho(relativo).read_bytes()

    # Verificar exatamente os bytes que serão
    # posteriormente entregues ao joblib.

    if sha256(conteudo).hexdigest() != sha256_esperado:
        raise ValueError(
            "SHA-256 diferente do registado na gravação."
        )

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

    return _validar(
        dados,
        perfil,
        limites,
    )
