"""Utilitário manual de síntese real, mantido para diagnóstico.

O fluxo normal do projeto é a CLI/TUI (``python -m app``), que inclui fila,
progresso, tratamento de duplicados, relatório de falhas e resumo. Este script
mantém um caminho direto para validar um único Markdown com Kokoro e ffmpeg
reais, sem passar pela interface principal.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from app.audio import TAXA_AMOSTRAGEM, salvar_mp3
from app.cli import ParserPortugues
from app.caminhos import (
    caminho_saida_mp3,
    garantir_diretorio_saida,
    resolver_caminho_entrada,
)
from app.chunking import dividir_em_trechos
from app.cleaner import limpar_markdown, limpar_simbolos
from app.configuracao import carregar_configuracao
from app.erros import ErroAplicacao, ErroLeitura, ErroTextoVazio
from app.normalizer import normalizar
from app.tts import Sintetizador


def _resolver_saida(valor: str | None, entrada: Path) -> Path:
    if valor is None:
        return caminho_saida_mp3(entrada, "/app/output")

    saida = Path(valor).expanduser()
    if not saida.is_absolute():
        saida = Path("/app/output") / saida
    return saida


def _ler_markdown(entrada: Path) -> str:
    try:
        return entrada.read_text(encoding="utf-8-sig")
    except UnicodeDecodeError as exc:
        raise ErroLeitura(
            f"O arquivo não está codificado em UTF-8: {entrada}."
        ) from exc
    except OSError as exc:
        raise ErroLeitura(
            f"Não foi possível ler o arquivo de entrada: {entrada} ({exc})."
        ) from exc


def executar(args: argparse.Namespace) -> int:
    entrada = resolver_caminho_entrada(args.entrada)
    configuracao = carregar_configuracao(args.idioma)

    texto = limpar_markdown(_ler_markdown(entrada))
    texto = normalizar(texto, configuracao)
    texto = limpar_simbolos(texto, configuracao.simbolos)

    if not texto:
        raise ErroTextoVazio(
            "O arquivo não tem texto falado depois da limpeza e normalização."
        )

    trechos = dividir_em_trechos(texto, configuracao.pausas)
    sintetizador = Sintetizador(
        configuracao,
        voz=args.voz,
        velocidade=args.velocidade,
    )

    print(f"Entrada: {entrada}")
    print(f"Idioma: {configuracao.idioma.rotulo}")
    print(f"Voz: {sintetizador.voz}")
    print(f"Trechos: {len(trechos)}")
    print(
        "Sintetizando com Kokoro... "
        "(a primeira execução baixa o modelo e precisa de internet)"
    )

    audio = sintetizador.sintetizar_trechos(trechos)
    saida = _resolver_saida(args.saida, entrada)
    garantir_diretorio_saida(saida.parent)
    salvar_mp3(audio, saida)

    duracao = len(audio) / TAXA_AMOSTRAGEM
    print(f"MP3 gerado: {saida}")
    print(f"Duração: {duracao:.1f} s")
    return 0


def criar_parser() -> argparse.ArgumentParser:
    parser = ParserPortugues(
        description="Executa uma síntese real de teste com Kokoro e ffmpeg.",
        add_help=False,
    )
    parser._positionals.title = "argumentos"
    parser._optionals.title = "opções"
    parser.add_argument(
        "-h",
        "--help",
        action="help",
        help="Mostra esta ajuda e sai.",
    )
    parser.add_argument(
        "entrada",
        help="Nome do arquivo .md relativo ao diretório de entrada (/app/input).",
    )
    parser.add_argument(
        "--idioma",
        default="pt-br",
        help="Idioma: pt-br, en ou es. Padrão: pt-br.",
    )
    parser.add_argument(
        "--voz",
        default=None,
        help="Voz do Kokoro. Sem valor, usa a voz padrão do idioma.",
    )
    parser.add_argument(
        "--velocidade",
        default="1.0",
        help="Velocidade de 0,5 a 2,0. Padrão: 1,0.",
    )
    parser.add_argument(
        "--saida",
        default=None,
        help=(
            "Nome do MP3 em /app/output. Sem valor, usa o nome do Markdown "
            "com extensão .mp3."
        ),
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = criar_parser().parse_args(argv)

    try:
        return executar(args)
    except ErroAplicacao as exc:
        print(f"Erro: {exc}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("Interrompido pelo usuário.", file=sys.stderr)
        return 130


if __name__ == "__main__":
    raise SystemExit(main())
