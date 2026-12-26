"""Interface de linha de comando e ponto de entrada da aplicação.

O modo CLI processa diretamente os arquivos informados em ``--files`` ou todos
os Markdown encontrados no diretório de entrada. A TUI fica em
:mod:`app.tui` e reaproveita a mesma função de conversão e o mesmo resumo.

Todas as mensagens visíveis são em português do Brasil. A fila trata
``KeyboardInterrupt``; esta camada apenas transforma o resultado parcial em
código de saída e exibe o resumo, sem propagar traceback.
"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any

from rich.console import Console
from rich.markup import escape
from rich.prompt import Confirm

from . import __version__
from .caminhos import (
    diretorio_entrada_padrao,
    diretorio_saida_padrao,
    listar_markdown,
    resolver_caminho_entrada,
)
from .configuracao import diretorio_config_padrao, validar_velocidade
from .erros import ErroAplicacao
from .estagios import EstagioConversao
from .fila import (
    CODIGO_FALHAS,
    CODIGO_INTERROMPIDO,
    CODIGO_SUCESSO,
    Fila,
    ResultadoFila,
)
from .idiomas import Idioma, obter_idioma, validar_voz
from .progresso import BarraProgresso

FabricaFila = Callable[..., Any]
FabricaProgresso = Callable[[Console], Any]


class ParserPortugues(argparse.ArgumentParser):
    """Parser com os textos padrão de ajuda e erro em português."""

    def format_usage(self) -> str:
        return super().format_usage().replace("usage: ", "uso: ", 1)

    def format_help(self) -> str:
        return super().format_help().replace("usage: ", "uso: ", 1)

    def error(self, message: str) -> None:
        traducoes = {
            "the following arguments are required:": (
                "os seguintes argumentos são obrigatórios:"
            ),
            "unrecognized arguments:": "argumentos não reconhecidos:",
            "expected one argument": "esperado um argumento",
            "expected at least one argument": (
                "esperado pelo menos um argumento"
            ),
            "invalid choice:": "escolha inválida:",
        }
        for original, traduzido in traducoes.items():
            message = message.replace(original, traduzido)
        self.print_usage(sys.stderr)
        self.exit(2, f"Erro: {message}\n")


def criar_parser() -> argparse.ArgumentParser:
    """Cria o parser da CLI com textos em português do Brasil."""

    parser = ParserPortugues(
        prog="python -m app",
        add_help=False,
        description=(
            "Converte arquivos Markdown em MP3 com Kokoro TTS. "
            "Sem argumentos, abre a TUI quando houver terminal interativo."
        ),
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
        "--files",
        dest="arquivos",
        nargs="+",
        action="append",
        metavar="ARQUIVO",
        help=(
            "Arquivo .md relativo ao diretório de entrada "
            "(padrão: /app/input). Pode ser repetido."
        ),
    )
    parser.add_argument(
        "--yes",
        "-y",
        dest="sim",
        action="store_true",
        help="Não pedir confirmação antes de iniciar a conversão.",
    )
    parser.add_argument(
        "--idioma",
        "--language",
        dest="idioma",
        metavar="IDIOMA",
        default=None,
        help="Idioma da fala: pt-br, en ou es. Padrão: pt-br.",
    )
    parser.add_argument(
        "--voz",
        "--voice",
        dest="voz",
        metavar="VOZ",
        default=None,
        help="Voz do Kokoro. Se omitida, usa a voz padrão do idioma.",
    )
    parser.add_argument(
        "--velocidade",
        "--speed",
        dest="velocidade",
        metavar="VALOR",
        default=None,
        help="Velocidade da fala entre 0,5 e 2,0. Padrão: 1,0.",
    )
    modo = parser.add_mutually_exclusive_group()
    modo.add_argument(
        "--cli",
        action="store_true",
        help="Executar no modo texto, sem abrir a TUI.",
    )
    modo.add_argument(
        "--tui",
        action="store_true",
        help="Abrir a interface interativa no terminal.",
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"%(prog)s {__version__}",
        help="Mostra a versão e sai.",
    )
    return parser


def _tem_terminal_interativo() -> bool:
    try:
        return bool(sys.stdin.isatty() and sys.stdout.isatty())
    except (AttributeError, OSError, ValueError):
        return False


def _achatar_arquivos(valores: Sequence[Sequence[str]] | None) -> list[str]:
    if not valores:
        return []
    return [valor for grupo in valores for valor in grupo]


def resolver_arquivos(
    valores: Sequence[str],
    diretorio_entrada: str | Path | None = None,
) -> list[Path]:
    """Resolve caminhos de ``--files`` contra a raiz de entrada.

    A raiz padrão é ``/app/input`` no Docker (ou ``INPUT_DIR``). Caminhos
    absolutos, com ``..`` ou que escapem da raiz são rejeitados pela camada de
    caminhos já existente.
    """

    base = (
        Path(diretorio_entrada).expanduser()
        if diretorio_entrada is not None
        else diretorio_entrada_padrao()
    )
    return [resolver_caminho_entrada(valor, base) for valor in valores]


def listar_arquivos(
    diretorio_entrada: str | Path | None = None,
) -> list[Path]:
    """Lista e valida todos os Markdown da árvore de entrada."""

    base = (
        Path(diretorio_entrada).expanduser()
        if diretorio_entrada is not None
        else diretorio_entrada_padrao()
    )
    return [
        resolver_caminho_entrada(relativo, base)
        for relativo in listar_markdown(base)
    ]


def resolver_configuracao(
    idioma: str | Idioma | None,
    voz: str | None,
    velocidade: str | float | int | None,
) -> tuple[Idioma, str, float]:
    idioma_obj = obter_idioma(idioma if idioma is not None else "pt-br")
    voz_obj = validar_voz(idioma_obj, voz)
    velocidade_obj = validar_velocidade(
        1.0 if velocidade is None else velocidade
    )
    return idioma_obj, voz_obj, velocidade_obj


def exibir_planejamento(
    console: Console,
    arquivos: Sequence[Path],
    *,
    idioma: Idioma,
    voz: str,
    velocidade: float,
    diretorio_saida: Path,
) -> None:
    """Mostra o pré-voo com os dados que serão usados na conversão."""

    console.print("[bold]Conversão de Markdown para MP3[/bold]")
    console.print(f"Idioma: {idioma.rotulo} ({idioma.chave})")
    console.print(f"Voz: {voz}")
    console.print(f"Velocidade: {velocidade:g}")
    console.print(f"Saída: {escape(str(diretorio_saida))}", soft_wrap=True)
    console.print(f"Arquivos: {len(arquivos)}")
    for arquivo in arquivos:
        console.print(
            f"  - {escape(str(arquivo))}",
            soft_wrap=True,
        )


def _confirmar_preflight(
    console: Console,
    arquivos: Sequence[Path],
    *,
    idioma: Idioma,
    voz: str,
    velocidade: float,
    diretorio_saida: Path,
    sim: bool,
) -> bool:
    if sim or not _tem_terminal_interativo():
        return True

    exibir_planejamento(
        console,
        arquivos,
        idioma=idioma,
        voz=voz,
        velocidade=velocidade,
        diretorio_saida=diretorio_saida,
    )
    console.print()
    try:
        return bool(
            Confirm.ask(
                "Iniciar a conversão?",
                default=True,
                console=console,
            )
        )
    except EOFError:
        console.print("[yellow]Entrada encerrada; conversão cancelada.[/yellow]")
        return False


def _criar_progresso(
    console: Console,
    fabrica: FabricaProgresso | None,
) -> Any:
    if fabrica is None:
        return BarraProgresso(console)
    return fabrica(console)


class _EncaminhadorProgresso:
    """Callbacks estáveis que apontam para a barra da execução atual."""

    def __init__(self) -> None:
        self._barra: Any | None = None

    def usar(self, barra: Any) -> None:
        self._barra = barra

    def ao_resultado(self, resultado: ResultadoArquivo) -> None:
        barra = self._barra
        if barra is not None:
            barra.ao_resultado(resultado)

    def ao_inicio_arquivo(
        self,
        entrada: Path,
        indice: int,
        total_arquivos: int,
        total_trechos: int,
    ) -> None:
        barra = self._barra
        if barra is not None:
            barra.ao_inicio_arquivo(
                entrada,
                indice,
                total_arquivos,
                total_trechos,
            )

    def ao_progresso_trecho(
        self,
        entrada: Path,
        trechos_concluidos: int,
        total_trechos: int,
    ) -> None:
        barra = self._barra
        if barra is not None:
            barra.ao_progresso_trecho(
                entrada,
                trechos_concluidos,
                total_trechos,
            )

    def ao_estagio(self, estagio: EstagioConversao) -> None:
        barra = self._barra
        if barra is not None:
            barra.ao_estagio(estagio)


class SessaoConversao:
    """Reutiliza filas e sintetizadores entre conversões da mesma sessão.

    A chave inclui idioma, voz, velocidade e diretórios para que uma mudança
    de configuração não reaproveite um sintetizador com voz ou velocidade
    antigas. Para a mesma configuração, a mesma :class:`Fila` (e seus caches
    internos por idioma) é usada nas conversões seguintes.
    """

    def __init__(self, fabrica_fila: FabricaFila | None = None) -> None:
        self._fabrica_fila = fabrica_fila
        self._entradas: dict[
            tuple[object, ...],
            tuple[Any, _EncaminhadorProgresso],
        ] = {}

    @staticmethod
    def _chave(
        *,
        idioma: Idioma,
        voz: str,
        velocidade: float,
        diretorio_saida: str | Path | None,
        diretorio_config: str | Path | None,
    ) -> tuple[object, ...]:
        return (
            idioma.chave,
            voz,
            float(velocidade),
            None if diretorio_saida is None else str(diretorio_saida),
            None if diretorio_config is None else str(diretorio_config),
        )

    def obter_fila(
        self,
        *,
        idioma: Idioma,
        voz: str,
        velocidade: float,
        diretorio_saida: str | Path | None,
        diretorio_config: str | Path | None,
        barra: Any,
        fabrica_fila: FabricaFila | None = None,
    ) -> Any:
        chave = self._chave(
            idioma=idioma,
            voz=voz,
            velocidade=velocidade,
            diretorio_saida=diretorio_saida,
            diretorio_config=diretorio_config,
        )
        entrada = self._entradas.get(chave)
        if entrada is None:
            fabrica = fabrica_fila or self._fabrica_fila or Fila
            encaminhador = _EncaminhadorProgresso()
            fila = fabrica(
                idioma=idioma,
                voz=voz,
                velocidade=velocidade,
                diretorio_saida=diretorio_saida,
                diretorio_config=diretorio_config,
                ao_progresso=encaminhador.ao_resultado,
                ao_inicio_arquivo=encaminhador.ao_inicio_arquivo,
                ao_progresso_trecho=encaminhador.ao_progresso_trecho,
                ao_estagio=encaminhador.ao_estagio,
            )
            entrada = (fila, encaminhador)
            self._entradas[chave] = entrada

        fila, encaminhador = entrada
        encaminhador.usar(barra)
        return fila


def _exibir_pendencias(
    console: Console,
    resultado: ResultadoFila,
) -> None:
    if not resultado.pendentes:
        return

    total = len(resultado.pendentes)
    console.print(
        f"Pendentes: {total} (não processados por interrupção)"
    )
    for item in resultado.pendentes:
        console.print(
            f"  - {escape(str(item.entrada))}",
            soft_wrap=True,
        )


def exibir_resumo(console: Console, resultado: ResultadoFila) -> None:
    """Exibe o resumo final em grupos, incluindo origens de duplicados."""

    console.print()
    console.print("[bold]Resumo da conversão[/bold]")
    console.print(f"Concluídos: {len(resultado.concluidos)}")
    for item in resultado.concluidos:
        destino = item.saida if item.saida is not None else "?"
        console.print(
            f"  [green]✓[/green] {escape(str(item.entrada))} -> "
            f"{escape(str(destino))}",
            soft_wrap=True,
        )

    console.print(f"Pulados: {len(resultado.pulados)}")
    for item in resultado.pulados:
        console.print(
            f"  [yellow]•[/yellow] {escape(str(item.entrada))}: "
            f"{escape(item.mensagem or 'pulado')}",
            soft_wrap=True,
        )
        if item.conflito is not None:
            console.print(
                "    Origem anterior: "
                f"{escape(str(item.conflito.origem_anterior))}",
                soft_wrap=True,
            )
            console.print(
                "    Origem duplicada: "
                f"{escape(str(item.conflito.origem_duplicada))}",
                soft_wrap=True,
            )

    console.print(f"Falhas: {len(resultado.falhas)}")
    for item in resultado.falhas:
        console.print(
            f"  [red]✗[/red] {escape(str(item.entrada))}: "
            f"{escape(item.mensagem or 'falha')}",
            soft_wrap=True,
        )

    _exibir_pendencias(console, resultado)

    if resultado.relatorio_falhas is not None:
        console.print(
            "Relatório de falhas: "
            f"{escape(str(resultado.relatorio_falhas))}",
            soft_wrap=True,
        )

    if resultado.interrompido:
        console.print(
            "[yellow]Conversão interrompida pelo usuário; "
            "o resultado acima é parcial.[/yellow]"
        )


def executar_conversao(
    arquivos: Sequence[Path],
    *,
    idioma: Idioma,
    voz: str,
    velocidade: float,
    console: Console,
    diretorio_saida: str | Path | None = None,
    diretorio_config: str | Path | None = None,
    fabrica_fila: FabricaFila | None = None,
    fabrica_progresso: FabricaProgresso | None = None,
    sessao: SessaoConversao | None = None,
) -> int:
    """Executa a fila com as duas barras e devolve o código de saída."""

    arquivos = list(arquivos)
    if not arquivos:
        console.print("Nenhum arquivo Markdown para converter.")
        return CODIGO_SUCESSO

    barra = _criar_progresso(console, fabrica_progresso)
    barra.iniciar(len(arquivos))
    resultado: ResultadoFila | None = None

    try:
        if sessao is not None:
            fila = sessao.obter_fila(
                idioma=idioma,
                voz=voz,
                velocidade=velocidade,
                diretorio_saida=diretorio_saida,
                diretorio_config=diretorio_config,
                barra=barra,
                fabrica_fila=fabrica_fila,
            )
        else:
            fila = (fabrica_fila or Fila)(
                idioma=idioma,
                voz=voz,
                velocidade=velocidade,
                diretorio_saida=diretorio_saida,
                diretorio_config=diretorio_config,
                ao_progresso=barra.ao_resultado,
                ao_inicio_arquivo=barra.ao_inicio_arquivo,
                ao_progresso_trecho=barra.ao_progresso_trecho,
                ao_estagio=barra.ao_estagio,
            )
        resultado = fila.processar(arquivos)
    except KeyboardInterrupt:
        console.print()
        console.print(
            "[yellow]Conversão interrompida pelo usuário.[/yellow]"
        )
        console.print(
            f"Resumo parcial: 0 concluídos, 0 pulados, 0 falhas, "
            f"{len(arquivos)} pendente(s)."
        )
        return CODIGO_INTERROMPIDO
    except ErroAplicacao as exc:
        console.print(f"[red]Erro:[/red] {escape(str(exc))}")
        return CODIGO_FALHAS
    except Exception as exc:  # pragma: no cover - proteção de última instância
        console.print(
            f"[red]Erro inesperado:[/red] {escape(str(exc))}"
        )
        return CODIGO_FALHAS
    finally:
        barra.parar()

    assert resultado is not None
    exibir_resumo(console, resultado)
    return resultado.codigo_saida


def executar_cli(
    args: argparse.Namespace,
    *,
    console: Console | None = None,
    fabrica_fila: FabricaFila | None = None,
    fabrica_progresso: FabricaProgresso | None = None,
) -> int:
    """Executa o modo CLI a partir dos argumentos já analisados."""

    console = console or Console()

    try:
        diretorio_entrada = diretorio_entrada_padrao()
        valores = _achatar_arquivos(args.arquivos)
        arquivos = (
            resolver_arquivos(valores, diretorio_entrada)
            if valores
            else listar_arquivos(diretorio_entrada)
        )

        if not arquivos:
            console.print(
                "Nenhum arquivo Markdown encontrado em "
                f"{escape(str(diretorio_entrada))}."
            )
            return CODIGO_SUCESSO

        idioma, voz, velocidade = resolver_configuracao(
            args.idioma,
            args.voz,
            args.velocidade,
        )
        diretorio_saida = diretorio_saida_padrao()
        diretorio_config = diretorio_config_padrao()

        if not _confirmar_preflight(
            console,
            arquivos,
            idioma=idioma,
            voz=voz,
            velocidade=velocidade,
            diretorio_saida=diretorio_saida,
            sim=bool(args.sim),
        ):
            return CODIGO_SUCESSO

        return executar_conversao(
            arquivos,
            idioma=idioma,
            voz=voz,
            velocidade=velocidade,
            console=console,
            diretorio_saida=diretorio_saida,
            diretorio_config=diretorio_config,
            fabrica_fila=fabrica_fila,
            fabrica_progresso=fabrica_progresso,
        )
    except ErroAplicacao as exc:
        console.print(f"[red]Erro:[/red] {escape(str(exc))}")
        return CODIGO_FALHAS


def main(
    argv: Sequence[str] | None = None,
    *,
    console: Console | None = None,
    fabrica_fila: FabricaFila | None = None,
    fabrica_progresso: FabricaProgresso | None = None,
) -> int:
    """Ponto de entrada: escolhe CLI ou TUI e devolve o código de saída."""

    parser = criar_parser()
    args = parser.parse_args(argv)
    console = console or Console()

    try:
        usar_tui = bool(
            args.tui
            or (
                not args.cli
                and not args.arquivos
                and _tem_terminal_interativo()
            )
        )

        if usar_tui and not _tem_terminal_interativo():
            console.print(
                "[red]Erro:[/red] a TUI exige um terminal interativo. "
                "Use --cli para o modo texto."
            )
            return CODIGO_FALHAS

        if usar_tui:
            from .tui import executar_tui

            return executar_tui(
                console=console,
                idioma=args.idioma,
                voz=args.voz,
                velocidade=args.velocidade,
                arquivos=_achatar_arquivos(args.arquivos) or None,
                sim=bool(args.sim),
                fabrica_fila=fabrica_fila,
                fabrica_progresso=fabrica_progresso,
            )

        return executar_cli(
            args,
            console=console,
            fabrica_fila=fabrica_fila,
            fabrica_progresso=fabrica_progresso,
        )
    except KeyboardInterrupt:
        console.print()
        console.print("[yellow]Operação interrompida pelo usuário.[/yellow]")
        return CODIGO_INTERROMPIDO
    except ErroAplicacao as exc:
        console.print(f"[red]Erro:[/red] {escape(str(exc))}")
        return CODIGO_FALHAS
