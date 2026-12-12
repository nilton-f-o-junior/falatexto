"""Interface interativa em terminal (TUI) para a conversão.

A TUI usa ``InquirerPy`` para seleção de idioma, voz, velocidade e arquivos, e
reaproveita a mesma execução e o mesmo resumo da CLI. A conversão em si é feita
pela fila, que também trata ``Ctrl+C`` durante o carregamento do modelo.
"""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path
from typing import Any

from InquirerPy import inquirer
from rich.console import Console
from rich.markup import escape

from .caminhos import (
    diretorio_entrada_padrao,
    diretorio_saida_padrao,
    listar_markdown,
)
from .cli import (
    FabricaFila,
    FabricaProgresso,
    executar_conversao,
    exibir_planejamento,
    listar_arquivos,
    resolver_arquivos,
)
from .configuracao import validar_velocidade
from .erros import ErroAplicacao
from .fila import CODIGO_FALHAS, CODIGO_INTERROMPIDO, CODIGO_SUCESSO
from .idiomas import Idioma, idiomas_disponiveis, obter_idioma, validar_voz


def _valor(item: object) -> object:
    """Extrai o valor de uma escolha do InquirerPy, quando necessário."""

    return getattr(item, "value", item)


def _selecionar_idioma(idioma_atual: Idioma) -> Idioma:
    escolhas = [
        {
            "name": f"{idioma.rotulo} ({idioma.chave})",
            "value": idioma.chave,
        }
        for idioma in idiomas_disponiveis()
    ]
    resposta = inquirer.select(
        message="Escolha o idioma da fala:",
        choices=escolhas,
        default=idioma_atual.chave,
        pointer=">",
    ).execute()
    return obter_idioma(str(_valor(resposta)))


def _selecionar_voz(idioma: Idioma, voz_atual: str) -> str:
    escolhas = [
        {
            "name": f"{voz} (padrão)" if voz == idioma.voz_padrao else voz,
            "value": voz,
        }
        for voz in idioma.vozes
    ]
    resposta = inquirer.select(
        message=f"Escolha a voz para {idioma.rotulo}:",
        choices=escolhas,
        default=voz_atual,
        pointer=">",
    ).execute()
    return validar_voz(idioma, str(_valor(resposta)))


def _validar_velocidade_texto(texto: str) -> bool | str:
    try:
        validar_velocidade(texto)
    except ErroAplicacao as exc:
        return str(exc)
    return True


def _selecionar_velocidade(velocidade_atual: float) -> float:
    resposta = inquirer.text(
        message="Velocidade da fala (0,5 a 2,0):",
        default=f"{velocidade_atual:g}",
        validate=_validar_velocidade_texto,
    ).execute()
    return validar_velocidade(str(_valor(resposta)))


def _selecionar_arquivos(
    diretorio_entrada: str | Path,
) -> list[Path]:
    relativos = listar_markdown(diretorio_entrada)
    if not relativos:
        return []

    escolhas = [relativo.as_posix() for relativo in relativos]
    resposta = inquirer.checkbox(
        message="Selecione os arquivos Markdown (todos começam marcados):",
        choices=escolhas,
        default=escolhas,
        pointer=">",
    ).execute()

    selecionados: list[str] = []
    for item in resposta:
        valor = _valor(item)
        if isinstance(valor, str) and valor:
            selecionados.append(valor)

    if not selecionados:
        return []
    return resolver_arquivos(selecionados, diretorio_entrada)


def _executar_tui(
    *,
    console: Console,
    idioma: str | None,
    voz: str | None,
    velocidade: str | float | int | None,
    arquivos: Sequence[str] | None,
    sim: bool,
    fabrica_fila: FabricaFila | None,
    fabrica_progresso: FabricaProgresso | None,
) -> int:
    console.print("[bold]Conversor de Markdown para MP3[/bold]")
    console.print(
        "Use as setas e Enter para navegar. Pressione Ctrl+C para cancelar."
    )
    console.print()

    diretorio_entrada = diretorio_entrada_padrao()

    if arquivos:
        arquivos_resolvidos = resolver_arquivos(arquivos, diretorio_entrada)
    else:
        disponiveis = listar_arquivos(diretorio_entrada)
        if not disponiveis:
            console.print(
                "Nenhum arquivo Markdown encontrado em "
                f"{escape(str(diretorio_entrada))}."
            )
            return CODIGO_SUCESSO
        arquivos_resolvidos = []

    # Resolve primeiro os valores padrão; assim a TUI só pergunta o que não
    # veio por argumento. A voz fornecida só é validada depois de o idioma
    # estar definido (inclusive quando o idioma é escolhido no prompt).
    if idioma is not None:
        idioma_obj = obter_idioma(idioma)
        voz_obj = validar_voz(idioma_obj, voz)
    else:
        idioma_obj = _selecionar_idioma(obter_idioma("pt-br"))
        voz_obj = validar_voz(idioma_obj, voz)

    if voz is None:
        voz_obj = _selecionar_voz(idioma_obj, voz_obj)

    velocidade_obj = validar_velocidade(
        1.0 if velocidade is None else velocidade
    )
    if velocidade is None:
        velocidade_obj = _selecionar_velocidade(velocidade_obj)

    if not arquivos:
        arquivos_resolvidos = _selecionar_arquivos(diretorio_entrada)
        if not arquivos_resolvidos:
            console.print("Nenhum arquivo selecionado.")
            return CODIGO_SUCESSO

    diretorio_saida = diretorio_saida_padrao()
    exibir_planejamento(
        console,
        arquivos_resolvidos,
        idioma=idioma_obj,
        voz=voz_obj,
        velocidade=velocidade_obj,
        diretorio_saida=diretorio_saida,
    )

    if not sim:
        confirmado = inquirer.confirm(
            message="Iniciar a conversão?",
            default=True,
        ).execute()
        if not confirmado:
            console.print("Conversão cancelada.")
            return CODIGO_SUCESSO

    return executar_conversao(
        arquivos_resolvidos,
        idioma=idioma_obj,
        voz=voz_obj,
        velocidade=velocidade_obj,
        console=console,
        diretorio_saida=diretorio_saida,
        fabrica_fila=fabrica_fila,
        fabrica_progresso=fabrica_progresso,
    )


def executar_tui(
    *,
    console: Console | None = None,
    idioma: str | None = None,
    voz: str | None = None,
    velocidade: str | float | int | None = None,
    arquivos: Sequence[str] | None = None,
    sim: bool = False,
    fabrica_fila: FabricaFila | None = None,
    fabrica_progresso: FabricaProgresso | None = None,
) -> int:
    """Executa a TUI e devolve o código de saída da conversão."""

    console = console or Console()

    try:
        return _executar_tui(
            console=console,
            idioma=idioma,
            voz=voz,
            velocidade=velocidade,
            arquivos=arquivos,
            sim=sim,
            fabrica_fila=fabrica_fila,
            fabrica_progresso=fabrica_progresso,
        )
    except KeyboardInterrupt:
        console.print()
        console.print("[yellow]Operação cancelada pelo usuário.[/yellow]")
        return CODIGO_INTERROMPIDO
    except EOFError:
        console.print()
        console.print("[yellow]Entrada encerrada; operação cancelada.[/yellow]")
        return CODIGO_SUCESSO
    except ErroAplicacao as exc:
        console.print(f"[red]Erro:[/red] {escape(str(exc))}")
        return CODIGO_FALHAS
