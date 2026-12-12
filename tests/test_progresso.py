"""Testes das duas barras de progresso da interface."""

from __future__ import annotations

from io import StringIO
from pathlib import Path

from rich.console import Console

from app.fila import ResultadoArquivo, StatusArquivo
from app.progresso import BarraProgresso


class ProgressoFalso:
    def __init__(self) -> None:
        self.tarefas: dict[int, dict[str, object]] = {}
        self.atualizacoes: list[tuple[int, dict[str, object]]] = []
        self.proximo = 1
        self.iniciado = False
        self.parado = False

    def start(self) -> None:
        self.iniciado = True

    def stop(self) -> None:
        self.parado = True

    def add_task(self, description: str, **kwargs: object) -> int:
        tarefa = self.proximo
        self.proximo += 1
        self.tarefas[tarefa] = {
            "description": description,
            "total": kwargs.get("total"),
            "completed": kwargs.get("completed", 0),
            "visible": kwargs.get("visible", True),
        }
        return tarefa

    def update(self, tarefa: int, **kwargs: object) -> None:
        self.atualizacoes.append((tarefa, kwargs))
        self.tarefas[tarefa].update(kwargs)


def _console() -> Console:
    return Console(file=StringIO(), force_terminal=False, no_color=True)


def test_iniciar_cria_barra_geral_e_barra_do_arquivo() -> None:
    progresso = ProgressoFalso()
    barra = BarraProgresso(_console(), progresso=progresso)  # type: ignore[arg-type]

    barra.iniciar(3)

    assert progresso.iniciado is True
    assert progresso.tarefas[1]["description"] == "Geral"
    assert progresso.tarefas[1]["total"] == 3
    assert progresso.tarefas[2]["description"] == "Arquivo atual"
    assert progresso.tarefas[2]["visible"] is False
    assert barra.iniciada is True


def test_progresso_do_arquivo_atualiza_as_duas_barras() -> None:
    progresso = ProgressoFalso()
    barra = BarraProgresso(_console(), progresso=progresso)  # type: ignore[arg-type]
    barra.iniciar(2)

    barra.ao_inicio_arquivo(Path("texto.md"), 1, 2, 4)
    barra.ao_progresso_trecho(Path("texto.md"), 2, 4)

    assert progresso.tarefas[1]["description"] == "Geral (1/2)"
    assert progresso.tarefas[2]["description"] == "Arquivo: texto.md"
    assert progresso.tarefas[2]["total"] == 4
    assert progresso.tarefas[2]["completed"] == 2
    assert progresso.tarefas[2]["visible"] is True


def test_resultado_avanca_geral_e_esconde_barra_do_arquivo() -> None:
    progresso = ProgressoFalso()
    barra = BarraProgresso(_console(), progresso=progresso)  # type: ignore[arg-type]
    barra.iniciar(1)
    barra.ao_inicio_arquivo(Path("texto.md"), 1, 1, 1)

    barra.ao_resultado(
        ResultadoArquivo(
            Path("texto.md"),
            Path("texto.mp3"),
            StatusArquivo.CONVERTIDO,
        )
    )

    assert any(
        kwargs.get("visible") is False
        for tarefa, kwargs in progresso.atualizacoes
        if tarefa == 2
    )
    assert any(
        kwargs.get("advance") == 1
        for tarefa, kwargs in progresso.atualizacoes
        if tarefa == 1
    )


def test_parar_e_idempotente() -> None:
    progresso = ProgressoFalso()
    barra = BarraProgresso(_console(), progresso=progresso)  # type: ignore[arg-type]
    barra.iniciar(1)

    barra.parar()
    barra.parar()

    assert progresso.parado is True
    assert barra.iniciada is False


def test_barra_funciona_com_progress_real_sem_terminal() -> None:
    barra = BarraProgresso(_console())
    barra.iniciar(1)
    barra.ao_inicio_arquivo(Path("texto.md"), 1, 1, 2)
    barra.ao_progresso_trecho(Path("texto.md"), 1, 2)
    barra.ao_resultado(
        ResultadoArquivo(
            Path("texto.md"),
            Path("texto.mp3"),
            StatusArquivo.CONVERTIDO,
        )
    )
    barra.parar()

    assert barra.iniciada is False
