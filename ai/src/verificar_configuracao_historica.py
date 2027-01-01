"""
Verifica uma configuração confirmada antes de exportar entradas ou alvos.

Reutiliza os módulos existentes. Bloqueia períodos desconhecidos ou mudanças
de configuração; não divide automaticamente um lote entre configurações.

Os campos qa_* são metadados de auditoria retrospetiva, não preditores.
"""

import argparse
import hashlib
import json
from pathlib import Path

from ai.src import associar_alvos_energia as alvos
from ai.src import preparar_dataset_entradas as dataset
from ai.src.adquirir_previsao_meteorologica import agora_utc
from ai.src.preparar_alvo_energia import (
    ORIGEM_PWM,
    numero,
    validar_referencia,
)
from ai.src.selecionar_leituras_disponiveis import selecionar
from ai.src.selecionar_previsao_meteorologica import ler_instante


def validar_configuracao(registo, no, divisao):
    """Valida o período declarado; não comprova calibração física."""
    if not isinstance(registo, dict):
        raise ValueError("A configuração deve ser um objeto JSON.")

    texto = (
        "configuracao_id",
        "no_id",
        "divisao",
        "sensor_luz",
        "unidade_luz_raw",
        "sensor_presenca",
        "ligacoes",
        "fonte_confirmacao",
    )

    for campo in texto:
        valor = registo.get(campo)
        if not isinstance(valor, str) or not valor.strip():
            raise ValueError(
                f"Configuração: falta texto válido em {campo}."
            )

    if registo["no_id"] != no or registo["divisao"] != divisao:
        raise ValueError("Configuração de outro nó ou divisão.")

    inicio = ler_instante(registo.get("inicio_utc"))
    fim = ler_instante(registo.get("confirmado_ate_utc"))

    if inicio > fim:
        raise ValueError("Período da configuração invertido.")

    unidades = {
        "digital": "estado_0_1",
        "analogico": "adc",
        "lux": "lx",
    }

    if unidades.get(registo["sensor_luz"]) != registo["unidade_luz_raw"]:
        raise ValueError(
            "Sensor de luminosidade e unidade incompatíveis."
        )

    quantidade = registo.get("numero_leds")

    if type(quantidade) is not int or quantidade < 1:
        raise ValueError("Número de LEDs inválido.")

    resistencia = registo.get("resistencia_ohm")

    if resistencia is not None:
        resistencia = numero(resistencia, "Resistência")
        if resistencia <= 0:
            raise ValueError("Resistência inválida.")

    if "origem_energia" not in registo:
        raise ValueError("Falta a origem energética da configuração.")

    tensao, potencia = validar_referencia(registo)

    # A impressão digital identifica a descrição da configuração.
    # Não comprova a sua veracidade nem a calibração física.
    # A extensão do período confirmado não muda a identidade do hardware.
    identidade = {
        campo: registo[campo]
        for campo in texto
        if campo != "fonte_confirmacao"
    }

    identidade.update({
        "numero_leds": quantidade,
        "resistencia_ohm": resistencia,
        "origem_energia": registo["origem_energia"],
        "tensao_assumida_v": tensao,
        "potencia_referencia_mW": potencia,
    })

    assinatura = hashlib.sha256(
        json.dumps(
            identidade,
            sort_keys=True,
            ensure_ascii=False,
        ).encode("utf-8")
    ).hexdigest()

    return inicio, fim, assinatura, tensao, potencia


def pontos_necessarios(
    historico, no, divisao, inicio, fim, corte, limite
):
    """Devolve os segundos Unix necessários, incluindo apoios nas fronteiras."""
    selecao = selecionar(
        historico,
        no,
        corte,
        margem_minutos=0,
    )

    inicio_ts = inicio.timestamp()
    fim_ts = fim.timestamp()
    necessarios = set()

    for segmento in selecao["segmentos"]:
        if segmento["divisao"] != divisao:
            continue

        linhas = segmento["leituras"]

        # Pontos disponíveis dentro do período analisado.
        necessarios.update(
            linha["ts"]
            for linha in linhas
            if inicio_ts <= linha["ts"] < fim_ts
        )

        # Inclui os pontos de apoio exteriores que podem contribuir
        # para um intervalo integrado dentro do período.
        for anterior, atual in zip(linhas, linhas[1:]):
            a = anterior["ts"]
            b = atual["ts"]

            if b - a <= limite and a < fim_ts and b > inicio_ts:
                necessarios.update((a, b))

    return necessarios


def verificar_apoios(
    historico, no, divisao, inicio, fim, corte, limite, registo
):
    """Verifica pontos disponíveis e apoios que atravessam as fronteiras."""
    valido_de, valido_ate, _, _, _ = validar_configuracao(
        registo, no, divisao
    )
    necessarios = pontos_necessarios(
        historico, no, divisao, inicio, fim, corte, limite
    )

    fora = sum(
        not valido_de.timestamp() <= ts <= valido_ate.timestamp()
        for ts in necessarios
    )

    if fora:
        raise ValueError(
            f"{fora} pontos necessários fora da configuração confirmada. "
            "Operação bloqueada; não foram unidas configurações."
        )

    return len(necessarios)


def preparar_entradas(
    historico,
    documentos,
    no,
    divisao,
    data_emissao,
    registo,
    **opcoes,
):
    """Produz entradas novas, identificadas após verificar o hardware."""
    inicio_cfg, fim_cfg, assinatura, tensao, potencia = validar_configuracao(
        registo, no, divisao
    )

    resultado = dataset.preparar(
        historico,
        documentos,
        no,
        divisao,
        data_emissao,
        metodo=(
            "pwm"
            if registo["origem_energia"] == ORIGEM_PWM
            else "corrente"
        ),
        tensao_v=tensao,
        potencia_referencia_mw=potencia,
        **opcoes,
    )

    primeira = resultado["linhas"][0]
    emissao = ler_instante(primeira["emissao_utc"])

    if not inicio_cfg <= emissao <= fim_cfg:
        raise ValueError(
            "Configuração desconhecida no instante da emissão."
        )

    quantidade = verificar_apoios(
        historico,
        no,
        divisao,
        ler_instante(primeira["inicio_janela_utc"]),
        ler_instante(primeira["fim_janela_exclusivo_utc"]),
        ler_instante(primeira["corte_sensores_utc"]),
        primeira["limite_intervalo_segundos"],
        registo,
    )

    for linha in resultado["linhas"]:
        linha.update({
            "qa_configuracao_id": registo["configuracao_id"],
            "qa_configuracao_sha256": assinatura,
            "qa_tipo_verificacao": "confirmacao_retrospetiva",
        })

    resultado["pontos_verificados"] = quantidade

    return resultado


def associar_alvos(
    entradas,
    historico,
    no,
    divisao,
    avaliacao,
    registo,
    **opcoes,
):
    """Exige configuração compatível entre entradas e alvos observados."""
    inicio_cfg, fim_cfg, assinatura, tensao, potencia = validar_configuracao(
        registo, no, divisao
    )

    lote, referencia, _ = alvos.validar_entradas(
        entradas, no, divisao
    )

    if referencia[:3] != (
        registo["origem_energia"],
        tensao,
        potencia,
    ):
        raise ValueError(
            "Referência energética diferente da configuração."
        )

    for linha in entradas:
        if (
            linha.get("qa_configuracao_id") != registo["configuracao_id"]
            or linha.get("qa_configuracao_sha256") != assinatura
            or linha.get("qa_tipo_verificacao")
            != "confirmacao_retrospetiva"
        ):
            raise ValueError(
                "Entradas sem configuração verificada compatível."
            )

    if not inicio_cfg <= lote[0] <= lote[2] < lote[3] <= fim_cfg:
        raise ValueError(
            "O período alvo não está integralmente confirmado."
        )

    resultado = alvos.associar(
        entradas,
        historico,
        no,
        divisao,
        avaliacao,
        **opcoes,
    )

    quantidade = verificar_apoios(
        historico,
        no,
        divisao,
        lote[2],
        lote[3],
        ler_instante(
            resultado["alvos"][0]["alvo_avaliado_em_utc"]
        ),
        referencia[3],
        registo,
    )

    metadados = {
        "alvo_configuracao_id": registo["configuracao_id"],
        "alvo_configuracao_sha256": assinatura,
        "alvo_tipo_verificacao": "confirmacao_retrospetiva",
    }

    for chave in ("alvos", "associadas"):
        for linha in resultado[chave]:
            linha.update(metadados)

    resultado["pontos_verificados"] = quantidade

    return resultado


def ler_json(caminho):
    return json.loads(
        Path(caminho).read_text(encoding="utf-8-sig")
    )


def main():
    parser = argparse.ArgumentParser(
        description=(
            "Verifica configuração histórica "
            "e reutiliza o pipeline local."
        )
    )

    comandos = parser.add_subparsers(
        dest="operacao",
        required=True,
    )

    entrada = comandos.add_parser("entradas")
    alvo = comandos.add_parser("alvos")

    for comando in (entrada, alvo):
        comando.add_argument(
            "--configuracao", type=Path, required=True
        )
        comando.add_argument("--no", required=True)
        comando.add_argument("--divisao", required=True)

    entrada.add_argument("--historico", type=Path, required=True)
    entrada.add_argument("--data-emissao", required=True)
    entrada.add_argument(
        "--previsoes", type=Path, nargs="*", default=[]
    )
    entrada.add_argument("--janela-dias", type=int, default=7)
    entrada.add_argument(
        "--margem-sensores-minutos", type=float, default=5
    )
    entrada.add_argument(
        "--margem-meteo-minutos", type=float, default=5
    )
    entrada.add_argument(
        "--idade-maxima-horas", type=float, default=12
    )
    entrada.add_argument(
        "--limite-intervalo", type=float, default=30
    )
    entrada.add_argument("--destino", type=Path)

    alvo.add_argument("--entradas", type=Path, required=True)
    alvo.add_argument("--historico-alvo", type=Path, required=True)
    alvo.add_argument("--avaliacao")
    alvo.add_argument("--destino-alvos", type=Path)
    alvo.add_argument("--destino-associado", type=Path)

    args = parser.parse_args()

    try:
        registo = ler_json(args.configuracao)

        if args.operacao == "entradas":
            resultado = preparar_entradas(
                ler_json(args.historico),
                [ler_json(p) for p in args.previsoes],
                args.no,
                args.divisao,
                args.data_emissao,
                registo,
                janela_dias=args.janela_dias,
                margem_sensores_minutos=args.margem_sensores_minutos,
                margem_meteo_minutos=args.margem_meteo_minutos,
                idade_maxima_horas=args.idade_maxima_horas,
                limite_intervalo=args.limite_intervalo,
            )

            caminhos = (
                [dataset.guardar(resultado["linhas"], args.destino)]
                if args.destino else []
            )

            print(
                f"Entradas horárias: {len(resultado['linhas'])}"
            )
        else:
            resultado = associar_alvos(
                alvos.ler_csv(args.entradas),
                ler_json(args.historico_alvo),
                args.no,
                args.divisao,
                (
                    ler_instante(args.avaliacao)
                    if args.avaliacao else agora_utc()
                ),
                registo,
            )

            caminhos = alvos.guardar_resultado(
                resultado,
                args.destino_alvos,
                args.destino_associado,
            )

            print(f"Estados dos alvos: {resultado['estados']}")

    except (ValueError, OSError) as erro:
        parser.exit(1, f"Erro: {erro}\n")

    print(f"Configuração: {registo['configuracao_id']}")
    print(
        f"Pontos de apoio verificados: "
        f"{resultado['pontos_verificados']}"
    )

    for caminho in caminhos:
        print(f"CSV guardado em: {caminho}")

    if not caminhos:
        print("Nenhum ficheiro criado.")

    print(
        "Confirmação retrospetiva; "
        "campos qa_* e alvo_* não são preditores."
    )
    print(
        "Sem comprovação de calibração, "
        "sem treino e sem alteração das fontes."
    )


if __name__ == "__main__":
    main()