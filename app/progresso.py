"""Barras de progresso geral e por arquivo usadas pela CLI/TUI.

O núcleo da fila não depende de ``rich``. Ele apenas emite callbacks de início
de arquivo, de trecho sintetizado e de resultado final. Esta camada traduz
esses callbacks para duas barras: uma geral, com o total de Markdown, e outra
do arquivo atual, com o total de trechos de fala.
"""

from __future__ import annotations

from pathlib import Path

from rich.console import Console
from rich.progress import (
    BarColumn,
    Progress,
    SpinnerColumn,
    TaskID,
    TextColumn,
    TimeElapsedColumn,
)

from .estagios import EstagioConversao
from .fila import ResultadoArquivo

DESCRICOES_ESTAGIO = {
    EstagioConversao.CARREGANDO_MODELO: "Carregando modelo Kokoro…",
    EstagioConversao.LENDO: "Lendo Markdown…",
    EstagioConversao.SINTETIZANDO: "Sintetizando…",
    EstagioConversao.GRAVANDO: "Gravando MP3…",
}


class BarraProgresso:
    """Atualiza a barra geral e a barra do arquivo atual.

    A instância pode receber um ``Progress`` já configurado, o que facilita os
    testes sem terminal interativo. Os métodos públicos têm a mesma assinatura
    dos callbacks aceitos por :class:`app.fila.Fila`.
    """

    def __init__(
        self,
        console: Console | None = None,
        progresso: Progress | None = None,
    ) -> None:
        self.console = console or Console()
        self.progresso = progresso or Progress(
            SpinnerColumn(),
            TextColumn("[bold blue]{task.description}", justify="left"),
            BarColumn(bar_width=None),
            TextColumn("{task.completed}/{task.total}"),
            TimeElapsedColumn(),
            console=self.console,
            transient=False,
        )
        self._tarefa_geral: TaskID | None = None
        self._tarefa_arquivo: TaskID | None = None
        self._nome_arquivo: str | None = None
        self._iniciada = False

    @property
    def iniciada(self) -> bool:
        return self._iniciada

    def iniciar(self, total_arquivos: int) -> None:
        """Inicia as duas barras com o total de arquivos da execução."""

        if self._iniciada:
            return

        self.progresso.start()
        self._iniciada = True
        self._tarefa_geral = self.progresso.add_task(
            "Geral",
            total=max(total_arquivos, 0),
        )
        self._tarefa_arquivo = self.progresso.add_task(
            "Arquivo atual",
            total=1,
            completed=0,
            visible=False,
        )

    def ao_inicio_arquivo(
        self,
        entrada: Path,
        indice: int,
        total_arquivos: int,
        total_trechos: int,
    ) -> None:
        """Prepara a barra do arquivo que começa a ser sintetizado."""

        if not self._iniciada or self._tarefa_arquivo is None:
            return

        total = max(total_trechos, 1)
        self._nome_arquivo = entrada.name
        self.progresso.update(
            self._tarefa_geral,
            description=f"Geral ({indice}/{total_arquivos})",
            refresh=True,
        )
        self.progresso.update(
            self._tarefa_arquivo,
            description=(
                f"Arquivo {indice}/{total_arquivos}: {entrada.name}"
            ),
            total=total,
            completed=0,
            visible=True,
            refresh=True,
        )

    def ao_estagio(self, estagio: EstagioConversao | str) -> None:
        """Exibe o estágio atual do arquivo na barra em andamento."""

        if not self._iniciada or self._tarefa_arquivo is None:
            return

        chave = (
            estagio
            if isinstance(estagio, EstagioConversao)
            else EstagioConversao(estagio)
        )
        descricao = DESCRICOES_ESTAGIO[chave]
        if chave is EstagioConversao.SINTETIZANDO and self._nome_arquivo:
            descricao = f"Sintetizando: {self._nome_arquivo}"
        elif chave is EstagioConversao.GRAVANDO and self._nome_arquivo:
            descricao = f"Gravando MP3: {self._nome_arquivo}"

        atualizacao: dict[str, object] = {
            "description": descricao,
            "visible": True,
        }
        if chave is EstagioConversao.LENDO:
            atualizacao.update(total=1, completed=0)

        self.progresso.update(
            self._tarefa_arquivo,
            refresh=True,
            **atualizacao,
        )

    def ao_progresso_trecho(
        self,
        entrada: Path,
        trechos_concluidos: int,
        total_trechos: int,
    ) -> None:
        """Avança a barra do arquivo atual após cada trecho."""

        if not self._iniciada or self._tarefa_arquivo is None:
            return

        total = max(total_trechos, 1)
        self.progresso.update(
            self._tarefa_arquivo,
            description=f"Arquivo: {entrada.name}",
            completed=min(trechos_concluidos, total),
            total=total,
            refresh=True,
        )

    def ao_resultado(self, resultado: ResultadoArquivo) -> None:
        """Marca um arquivo como processado e avança a barra geral."""

        if not self._iniciada:
            return

        self.progresso.update(self._tarefa_geral, advance=1, refresh=True)
        self.progresso.update(
            self._tarefa_arquivo,
            visible=False,
            refresh=True,
        )

    def parar(self) -> None:
        """Encerra a exibição das barras; pode ser chamado mais de uma vez."""

        if not self._iniciada:
            return

        if self._tarefa_arquivo is not None:
            self.progresso.update(self._tarefa_arquivo, visible=False)
        self.progresso.stop()
        self._iniciada = False
