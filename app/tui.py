"""Interface interativa em terminal (TUI) para a conversão.

A TUI usa ``InquirerPy`` para seleção de idioma, voz, velocidade e arquivos, e
reaproveita a mesma execução e o mesmo resumo da CLI. Ao final de cada
conversão, oferece continuar com outros arquivos, alterar configurações ou
sair, reutilizando a fila e o sintetizador durante a sessão. A conversão em si
é feita pela fila, que também trata ``Ctrl+C`` durante o carregamento do
modelo.
"""

from __future__ import annotations

from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from InquirerPy import inquirer
from InquirerPy.utils import get_style
from prompt_toolkit.completion import CompleteEvent, Completer, Completion
from prompt_toolkit.document import Document
from rich.console import Console
from rich.markup import escape
from rich.panel import Panel

from .caminhos import (
    caminho_saida_mp3,
    diretorio_entrada_padrao,
    diretorio_saida_padrao,
    listar_markdown,
)
from .cli import (
    FabricaFila,
    FabricaProgresso,
    SessaoConversao,
    executar_conversao,
    exibir_planejamento,
    listar_arquivos,
    resolver_arquivos,
)
from .configuracao import validar_velocidade
from .erros import ErroAplicacao
from .estado import ler_ultimo_diretorio_usado, registrar_diretorio_usado
from .fila import CODIGO_FALHAS, CODIGO_INTERROMPIDO, CODIGO_SUCESSO
from .idiomas import (
    Idioma,
    idiomas_disponiveis,
    obter_idioma,
    rotulo_voz,
    validar_voz,
)

ACAO_CONVERTER = "converter"
ACAO_CONFIGURAR = "configurar"
ACAO_SAIR = "sair"

PREFLIGHT_INICIAR = "iniciar"
PREFLIGHT_IDIOMA = "idioma"
PREFLIGHT_VOZ = "voz"
PREFLIGHT_VELOCIDADE = "velocidade"
PREFLIGHT_ARQUIVOS = "arquivos"
PREFLIGHT_CANCELAR = "cancelar"

MODO_PENDENTES = "pendentes"
MODO_TODOS = "todos"
MODO_NENHUM = "nenhum"
MODO_FILTRAR = "filtrar"
MODO_LIMPAR_FILTRO = "limpar"
MODO_VOLTAR = "voltar"

PALAVRAS_POR_MINUTO = 150.0

VELOCIDADES_PRESET: tuple[tuple[float, str], ...] = (
    (0.75, "0,75"),
    (1.0, "1,0"),
    (1.25, "1,25"),
    (1.5, "1,5"),
    (2.0, "2,0"),
)
VELOCIDADE_PERSONALIZADA = "personalizado"

ESTILO_COMPLETAR_CAMINHOS = get_style(
    {
        "completion-menu": "bg:#1e293b #f8fafc",
        "completion-menu.completion": "bg:#1e293b #f8fafc",
        "completion-menu.completion.current": "bg:#38bdf8 #0f172a bold",
        "completion-menu.meta.completion": "bg:#334155 #e2e8f0",
        "completion-menu.meta.completion.current": "bg:#0ea5e9 #0f172a bold",
        "scrollbar.background": "bg:#1e293b",
        "scrollbar.button": "bg:#38bdf8",
    },
    style_override=False,
)


@dataclass(frozen=True, slots=True)
class _InfoArquivo:
    """Metadados de um Markdown exibidos na seleção da TUI."""

    relativo: Path
    rotulo: str
    pendente: bool


class _CompleterCaminhos(Completer):
    """Autocompleta caminhos relativos dos Markdown com Tab."""

    def __init__(self, caminhos: Sequence[Path]) -> None:
        candidatos: set[str] = set()
        for caminho in caminhos:
            posix = caminho.as_posix()
            partes = posix.split("/")
            for indice in range(1, len(partes)):
                candidatos.add("/".join(partes[:indice]) + "/")
            candidatos.add(posix)
        self._candidatos = tuple(
            sorted(
                candidatos,
                key=lambda item: (item.count("/"), item.casefold(), item),
            )
        )

    def get_completions(
        self,
        document: Document,
        complete_event: CompleteEvent,
    ) -> Iterator[Completion]:
        texto = document.text_before_cursor
        termo = texto.casefold()
        for candidato in self._candidatos:
            if candidato == texto:
                continue
            if not candidato.casefold().startswith(termo):
                continue
            yield Completion(candidato, start_position=-len(texto))


def _valor(item: object) -> object:
    """Extrai o valor de uma escolha do InquirerPy, quando necessário."""

    return getattr(item, "value", item)


def _exibir_cabecalho(
    console: Console,
    *,
    diretorio_entrada: Path,
    diretorio_saida: Path,
    total_markdown: int,
    ultimo_diretorio: Path | None,
) -> None:
    ultimo = (
        str(ultimo_diretorio) if ultimo_diretorio is not None else "nenhum"
    )
    linhas = [
        f"Entrada: {escape(str(diretorio_entrada))}",
        f"Saída: {escape(str(diretorio_saida))}",
        f"Markdown encontrados: {total_markdown}",
        f"Último diretório usado: {escape(ultimo)}",
    ]
    console.print(
        Panel(
            "\n".join(linhas),
            title="Conversor de Markdown para MP3",
            border_style="blue",
        )
    )


def _selecionar_preflight() -> str:
    escolhas = [
        {"name": "Iniciar a conversão", "value": PREFLIGHT_INICIAR},
        {"name": "Editar idioma", "value": PREFLIGHT_IDIOMA},
        {"name": "Editar voz", "value": PREFLIGHT_VOZ},
        {"name": "Editar velocidade", "value": PREFLIGHT_VELOCIDADE},
        {"name": "Editar arquivos", "value": PREFLIGHT_ARQUIVOS},
        {"name": "Cancelar", "value": PREFLIGHT_CANCELAR},
    ]
    resposta = inquirer.select(
        message="Revise as opções antes de converter:",
        choices=escolhas,
        default=PREFLIGHT_INICIAR,
        pointer=">",
    ).execute()
    return str(_valor(resposta))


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
            "name": rotulo_voz(
                voz,
                padrao=voz == idioma.voz_padrao,
            ),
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
    escolhas = [
        {
            "name": rotulo,
            "value": rotulo.replace(",", "."),
        }
        for valor, rotulo in VELOCIDADES_PRESET
    ]
    escolhas.append(
        {
            "name": "Personalizado",
            "value": VELOCIDADE_PERSONALIZADA,
        }
    )
    padrao = next(
        (
            rotulo.replace(",", ".")
            for valor, rotulo in VELOCIDADES_PRESET
            if abs(velocidade_atual - valor) < 1e-9
        ),
        VELOCIDADE_PERSONALIZADA,
    )
    resposta = inquirer.select(
        message="Escolha a velocidade da fala:",
        choices=escolhas,
        default=padrao,
        pointer=">",
    ).execute()
    selecionada = str(_valor(resposta))
    if selecionada != VELOCIDADE_PERSONALIZADA:
        return validar_velocidade(selecionada)

    resposta_texto = inquirer.text(
        message="Velocidade personalizada (0,5 a 2,0):",
        default=f"{velocidade_atual:g}".replace(".", ","),
        validate=_validar_velocidade_texto,
    ).execute()
    return validar_velocidade(str(_valor(resposta_texto)))


def _formatar_tamanho(tamanho: int) -> str:
    if tamanho < 1024:
        return f"{tamanho} B"
    if tamanho < 1024 * 1024:
        return f"{tamanho / 1024:.1f} KB".replace(".", ",")
    return f"{tamanho / (1024 * 1024):.1f} MB".replace(".", ",")


def _estimar_fala_segundos(texto: str, velocidade: float) -> int:
    palavras = len(texto.split())
    if palavras == 0:
        return 0
    return max(
        1,
        round(palavras * 60 / (PALAVRAS_POR_MINUTO * velocidade)),
    )


def _formatar_estimativa(segundos: int) -> str:
    if segundos <= 0:
        return "~0 s"
    if segundos < 60:
        return f"~{segundos} s"
    minutos, resto = divmod(segundos, 60)
    if resto == 0:
        return f"~{minutos} min"
    return f"~{minutos} min {resto} s"


def _montar_info_arquivos(
    relativos: Sequence[Path],
    diretorio_entrada: str | Path,
    diretorio_saida: str | Path,
    velocidade: float,
) -> list[_InfoArquivo]:
    infos: list[_InfoArquivo] = []
    for relativo in relativos:
        caminho = Path(diretorio_entrada) / relativo
        try:
            tamanho = caminho.stat().st_size
        except OSError:
            tamanho = 0
        try:
            texto = caminho.read_text(encoding="utf-8-sig")
        except (OSError, UnicodeDecodeError):
            texto = None

        convertido = caminho_saida_mp3(
            relativo, diretorio_saida
        ).is_file()
        partes = [
            relativo.as_posix(),
            _formatar_tamanho(tamanho),
        ]
        if texto is not None:
            partes.append(
                _formatar_estimativa(
                    _estimar_fala_segundos(texto, velocidade)
                )
            )

        infos.append(
            _InfoArquivo(
                relativo=relativo,
                rotulo=" · ".join(partes),
                pendente=not convertido,
            )
        )
    return infos


def _selecionar_modo_arquivos(
    visiveis: Sequence[_InfoArquivo],
    filtro: str,
) -> str:
    pendentes = sum(1 for info in visiveis if info.pendente)
    mensagem = "Modo de seleção dos arquivos:"
    if filtro:
        mensagem = (
            "Modo de seleção dos arquivos "
            f'(filtro: "{filtro}"):'
        )

    escolhas = [
        {
            "name": f"Pendentes ({pendentes}) — ainda sem MP3",
            "value": MODO_PENDENTES,
        },
        {"name": f"Todos ({len(visiveis)})", "value": MODO_TODOS},
        {"name": "Nenhum", "value": MODO_NENHUM},
        {"name": "Filtrar por caminho", "value": MODO_FILTRAR},
    ]
    if filtro:
        escolhas.append(
            {"name": "Limpar filtro", "value": MODO_LIMPAR_FILTRO}
        )
    escolhas.append({"name": "← Voltar", "value": MODO_VOLTAR})

    resposta = inquirer.select(
        message=mensagem,
        choices=escolhas,
        default=MODO_PENDENTES,
        pointer=">",
    ).execute()
    return str(_valor(resposta))


def _selecionar_arquivos(
    diretorio_entrada: str | Path,
    diretorio_saida: str | Path | None = None,
    velocidade: float = 1.0,
    console: Console | None = None,
) -> list[Path] | None:
    relativos = listar_markdown(diretorio_entrada)
    if not relativos:
        return []

    saida = (
        Path(diretorio_saida).expanduser()
        if diretorio_saida is not None
        else diretorio_saida_padrao()
    )
    infos = _montar_info_arquivos(
        relativos,
        Path(diretorio_entrada).expanduser(),
        saida,
        velocidade,
    )

    filtro = ""
    while True:
        termo = filtro.casefold()
        visiveis = [
            info
            for info in infos
            if not termo
            or termo in info.relativo.as_posix().casefold()
        ]
        modo = _selecionar_modo_arquivos(visiveis, filtro)

        if modo == MODO_VOLTAR:
            return None

        if modo == MODO_FILTRAR:
            resposta = inquirer.text(
                message="Filtrar por caminho (vazio volta, Tab completa):",
                default=filtro,
                completer=_CompleterCaminhos(relativos),
                multicolumn_complete=True,
                style=ESTILO_COMPLETAR_CAMINHOS,
            ).execute()
            filtro_informado = str(_valor(resposta)).strip()
            if not filtro_informado:
                continue
            filtro = filtro_informado
            termo = filtro.casefold()
            if not any(
                termo in info.relativo.as_posix().casefold()
                for info in infos
            ):
                if console is not None:
                    console.print(
                        "[yellow]Nenhum arquivo corresponde ao filtro "
                        f"'{escape(filtro)}'.[/yellow]"
                    )
                filtro = ""
            continue

        if modo == MODO_LIMPAR_FILTRO:
            filtro = ""
            continue

        if not visiveis:
            if console is not None:
                console.print(
                    "[yellow]Nenhum arquivo disponível com o filtro "
                    "atual.[/yellow]"
                )
            filtro = ""
            continue

        if modo == MODO_PENDENTES:
            marcados = {
                info.relativo.as_posix()
                for info in visiveis
                if info.pendente
            }
        elif modo == MODO_TODOS:
            marcados = {
                info.relativo.as_posix() for info in visiveis
            }
        else:
            marcados = set()

        escolhas = [
            {
                "name": info.rotulo,
                "value": info.relativo.as_posix(),
                "enabled": info.relativo.as_posix() in marcados,
            }
            for info in visiveis
        ]
        escolhas.append(
            {"name": "← Voltar", "value": MODO_VOLTAR, "enabled": False}
        )
        primeiro_marcado = next(
            (
                info.relativo.as_posix()
                for info in visiveis
                if info.relativo.as_posix() in marcados
            ),
            None,
        )
        resposta = inquirer.checkbox(
            message="Selecione os arquivos Markdown:",
            choices=escolhas,
            default=primeiro_marcado,
            pointer=">",
        ).execute()

        selecionados: list[str] = []
        for item in resposta:
            valor = _valor(item)
            if isinstance(valor, str) and valor:
                selecionados.append(valor)

        if MODO_VOLTAR in selecionados:
            continue
        if not selecionados:
            return []
        return resolver_arquivos(selecionados, diretorio_entrada)


def _selecionar_proxima_acao() -> str:
    escolhas = [
        {"name": "Converter outros arquivos", "value": ACAO_CONVERTER},
        {"name": "Alterar configurações", "value": ACAO_CONFIGURAR},
        {"name": "Sair", "value": ACAO_SAIR},
    ]
    resposta = inquirer.select(
        message="O que deseja fazer agora?",
        choices=escolhas,
        default=ACAO_SAIR,
        pointer=">",
    ).execute()
    return str(_valor(resposta))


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
    diretorio_entrada = diretorio_entrada_padrao()
    diretorio_saida = diretorio_saida_padrao()
    sessao = SessaoConversao(fabrica_fila=fabrica_fila)

    disponiveis = listar_arquivos(diretorio_entrada)
    _exibir_cabecalho(
        console,
        diretorio_entrada=diretorio_entrada,
        diretorio_saida=diretorio_saida,
        total_markdown=len(disponiveis),
        ultimo_diretorio=ler_ultimo_diretorio_usado(),
    )
    console.print(
        "Use as setas e Enter para navegar. Pressione Ctrl+C para cancelar."
    )
    console.print()

    if arquivos:
        arquivos_dos_argumentos: list[Path] | None = resolver_arquivos(
            arquivos, diretorio_entrada
        )
    else:
        arquivos_dos_argumentos = None
        if not disponiveis:
            console.print(
                "Nenhum arquivo Markdown encontrado em "
                f"{escape(str(diretorio_entrada))}."
            )
            return CODIGO_SUCESSO

    idioma_obj: Idioma | None = None
    voz_obj: str | None = None
    velocidade_obj: float | None = None
    arquivos_resolvidos: list[Path] = []
    ultimo_codigo = CODIGO_SUCESSO
    primeira_rodada = True
    pedir_configuracao = True
    pedir_arquivos = True

    while True:
        usar_argumentos = primeira_rodada
        primeira_rodada = False

        # Na primeira rodada, os argumentos substituem os prompts; nas
        # seguintes, os valores atuais viram padrão das perguntas.
        if pedir_configuracao:
            if usar_argumentos and idioma is not None:
                idioma_obj = obter_idioma(idioma)
            else:
                idioma_obj = _selecionar_idioma(
                    idioma_obj or obter_idioma("pt-br")
                )

            if usar_argumentos and voz is not None:
                voz_obj = validar_voz(idioma_obj, voz)
            else:
                voz_atual = (
                    voz_obj
                    if voz_obj in idioma_obj.vozes
                    else idioma_obj.voz_padrao
                )
                voz_obj = _selecionar_voz(idioma_obj, voz_atual)

            if usar_argumentos and velocidade is not None:
                velocidade_obj = validar_velocidade(velocidade)
            else:
                velocidade_obj = validar_velocidade(
                    velocidade_obj if velocidade_obj is not None else 1.0
                )
                velocidade_obj = _selecionar_velocidade(velocidade_obj)
            pedir_configuracao = False

        assert idioma_obj is not None
        assert voz_obj is not None
        assert velocidade_obj is not None

        if pedir_arquivos:
            if usar_argumentos and arquivos_dos_argumentos is not None:
                arquivos_resolvidos = arquivos_dos_argumentos
            else:
                selecao = _selecionar_arquivos(
                    diretorio_entrada,
                    diretorio_saida,
                    velocidade_obj,
                    console,
                )
                if selecao is None:
                    pedir_configuracao = True
                    pedir_arquivos = True
                    continue
                arquivos_resolvidos = selecao
            if not arquivos_resolvidos:
                console.print("Nenhum arquivo selecionado.")
                return CODIGO_SUCESSO
            pedir_arquivos = False

        exibir_planejamento(
            console,
            arquivos_resolvidos,
            idioma=idioma_obj,
            voz=voz_obj,
            velocidade=velocidade_obj,
            diretorio_saida=diretorio_saida,
        )

        if not sim:
            acao_preflight = _selecionar_preflight()
            if acao_preflight == PREFLIGHT_CANCELAR:
                console.print("Conversão cancelada.")
                return CODIGO_SUCESSO
            if acao_preflight == PREFLIGHT_IDIOMA:
                idioma_obj = _selecionar_idioma(idioma_obj)
                if voz_obj not in idioma_obj.vozes:
                    voz_obj = idioma_obj.voz_padrao
                continue
            if acao_preflight == PREFLIGHT_VOZ:
                voz_obj = _selecionar_voz(idioma_obj, voz_obj)
                continue
            if acao_preflight == PREFLIGHT_VELOCIDADE:
                velocidade_obj = _selecionar_velocidade(velocidade_obj)
                continue
            if acao_preflight == PREFLIGHT_ARQUIVOS:
                pedir_arquivos = True
                continue
            if acao_preflight != PREFLIGHT_INICIAR:
                console.print("Conversão cancelada.")
                return CODIGO_SUCESSO

        registrar_diretorio_usado(diretorio_entrada)
        ultimo_codigo = executar_conversao(
            arquivos_resolvidos,
            idioma=idioma_obj,
            voz=voz_obj,
            velocidade=velocidade_obj,
            console=console,
            diretorio_saida=diretorio_saida,
            fabrica_fila=fabrica_fila,
            fabrica_progresso=fabrica_progresso,
            sessao=sessao,
        )

        if ultimo_codigo == CODIGO_INTERROMPIDO:
            return ultimo_codigo

        acao = _selecionar_proxima_acao()
        if acao == ACAO_SAIR:
            return ultimo_codigo
        if acao == ACAO_CONFIGURAR:
            pedir_configuracao = True
            pedir_arquivos = True
        elif acao == ACAO_CONVERTER:
            pedir_configuracao = False
            pedir_arquivos = True
        else:
            return ultimo_codigo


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
