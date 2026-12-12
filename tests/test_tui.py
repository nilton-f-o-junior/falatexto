"""Testes da TUI com prompts e conversão simulados."""

from __future__ import annotations

from io import StringIO
from pathlib import Path
from typing import Any

import pytest
from rich.console import Console

import app.tui as modulo_tui
from app.fila import CODIGO_INTERROMPIDO, CODIGO_SUCESSO


class Resposta:
    def __init__(self, valor: object) -> None:
        self.valor = valor

    def execute(self) -> object:
        return self.valor


class InquirerFalso:
    def __init__(
        self,
        *,
        idiomas: list[str] | None = None,
        vozes: list[str] | None = None,
        texto: str = "1.0",
        arquivos: list[str] | None = None,
        confirmar: bool = True,
        interromper_select: bool = False,
    ) -> None:
        self.idiomas = idiomas or ["pt-br"]
        self.vozes = vozes or ["pf_dora"]
        self.texto = texto
        self.arquivos = arquivos or []
        self.confirmar = confirmar
        self.interromper_select = interromper_select
        self.chamadas: list[tuple[str, dict[str, Any]]] = []

    def select(self, **kwargs: Any) -> Resposta:
        self.chamadas.append(("select", kwargs))
        if self.interromper_select:
            raise KeyboardInterrupt
        mensagem = str(kwargs.get("message", "")).lower()
        if "idioma" in mensagem:
            return Resposta(self.idiomas.pop(0))
        return Resposta(self.vozes.pop(0))

    def text(self, **kwargs: Any) -> Resposta:
        self.chamadas.append(("text", kwargs))
        return Resposta(self.texto)

    def checkbox(self, **kwargs: Any) -> Resposta:
        self.chamadas.append(("checkbox", kwargs))
        return Resposta(self.arquivos)

    def confirm(self, **kwargs: Any) -> Resposta:
        self.chamadas.append(("confirm", kwargs))
        return Resposta(self.confirmar)


def _console() -> tuple[Console, StringIO]:
    arquivo = StringIO()
    return (
        Console(file=arquivo, force_terminal=False, no_color=True),
        arquivo,
    )


def _preparar_entrada(tmp_path: Path) -> Path:
    entrada = tmp_path / "input"
    (entrada / "sub").mkdir(parents=True)
    (entrada / "a.md").write_text("A", encoding="utf-8")
    (entrada / "sub" / "b.md").write_text("B", encoding="utf-8")
    return entrada


def test_tui_pergunta_configuracao_e_arquivos(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    entrada = _preparar_entrada(tmp_path)
    monkeypatch.setenv("INPUT_DIR", str(entrada))
    monkeypatch.setenv("OUTPUT_DIR", str(tmp_path / "output"))
    prompt = InquirerFalso(
        idiomas=["pt-br"],
        vozes=["pf_dora"],
        texto="1,25",
        arquivos=["a.md", "sub/b.md"],
        confirmar=True,
    )
    monkeypatch.setattr(modulo_tui, "inquirer", prompt)
    chamadas: list[dict[str, Any]] = []

    def conversao_falsa(arquivos: object, **kwargs: Any) -> int:
        chamadas.append({"arquivos": arquivos, **kwargs})
        return CODIGO_SUCESSO

    monkeypatch.setattr(modulo_tui, "executar_conversao", conversao_falsa)
    console, saida = _console()

    codigo = modulo_tui.executar_tui(console=console)

    assert codigo == CODIGO_SUCESSO
    assert [nome for nome, _ in prompt.chamadas] == [
        "select",
        "select",
        "text",
        "checkbox",
        "confirm",
    ]
    assert chamadas[0]["idioma"].chave == "pt-br"
    assert chamadas[0]["voz"] == "pf_dora"
    assert chamadas[0]["velocidade"] == 1.25
    assert chamadas[0]["arquivos"] == [
        (entrada / "a.md").resolve(),
        (entrada / "sub" / "b.md").resolve(),
    ]
    assert "Conversão de Markdown para MP3" in saida.getvalue()


def test_tui_usa_argumentos_sem_perguntar(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    entrada = _preparar_entrada(tmp_path)
    monkeypatch.setenv("INPUT_DIR", str(entrada))
    monkeypatch.setenv("OUTPUT_DIR", str(tmp_path / "output"))
    prompt = InquirerFalso()
    monkeypatch.setattr(modulo_tui, "inquirer", prompt)
    chamadas: list[dict[str, Any]] = []

    def conversao_falsa(arquivos: object, **kwargs: Any) -> int:
        chamadas.append({"arquivos": arquivos, **kwargs})
        return CODIGO_SUCESSO

    monkeypatch.setattr(modulo_tui, "executar_conversao", conversao_falsa)
    console, _ = _console()

    codigo = modulo_tui.executar_tui(
        console=console,
        idioma="en",
        voz="af_heart",
        velocidade="1.0",
        arquivos=["a.md"],
        sim=True,
    )

    assert codigo == CODIGO_SUCESSO
    assert prompt.chamadas == []
    assert chamadas[0]["idioma"].chave == "en"
    assert chamadas[0]["voz"] == "af_heart"
    assert chamadas[0]["arquivos"] == [(entrada / "a.md").resolve()]


def test_tui_preserva_voz_fornecida_ao_escolher_idioma(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    entrada = _preparar_entrada(tmp_path)
    monkeypatch.setenv("INPUT_DIR", str(entrada))
    monkeypatch.setenv("OUTPUT_DIR", str(tmp_path / "output"))
    prompt = InquirerFalso(idiomas=["en"], vozes=[])
    monkeypatch.setattr(modulo_tui, "inquirer", prompt)
    chamadas: list[dict[str, Any]] = []

    def conversao_falsa(arquivos: object, **kwargs: Any) -> int:
        chamadas.append({"arquivos": arquivos, **kwargs})
        return CODIGO_SUCESSO

    monkeypatch.setattr(modulo_tui, "executar_conversao", conversao_falsa)
    console, _ = _console()

    codigo = modulo_tui.executar_tui(
        console=console,
        voz="af_heart",
        velocidade="1.0",
        arquivos=["a.md"],
        sim=True,
    )

    assert codigo == CODIGO_SUCESSO
    assert [nome for nome, _ in prompt.chamadas] == ["select"]
    assert chamadas[0]["voz"] == "af_heart"


def test_tui_cancelamento_na_confirmacao_nao_converte(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    entrada = _preparar_entrada(tmp_path)
    monkeypatch.setenv("INPUT_DIR", str(entrada))
    prompt = InquirerFalso(
        idiomas=["pt-br"],
        vozes=["pf_dora"],
        arquivos=["a.md"],
        confirmar=False,
    )
    monkeypatch.setattr(modulo_tui, "inquirer", prompt)
    chamadas: list[dict[str, Any]] = []

    def conversao_falsa(arquivos: object, **kwargs: Any) -> int:
        chamadas.append({"arquivos": arquivos, **kwargs})
        return CODIGO_SUCESSO

    monkeypatch.setattr(modulo_tui, "executar_conversao", conversao_falsa)
    console, saida = _console()

    codigo = modulo_tui.executar_tui(console=console)

    assert codigo == CODIGO_SUCESSO
    assert chamadas == []
    assert "Conversão cancelada." in saida.getvalue()


def test_tui_ctrl_c_no_prompt_retorna_130_sem_traceback(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    entrada = _preparar_entrada(tmp_path)
    monkeypatch.setenv("INPUT_DIR", str(entrada))
    prompt = InquirerFalso(
        idiomas=["pt-br"],
        vozes=["pf_dora"],
        arquivos=["a.md"],
        interromper_select=True,
    )
    monkeypatch.setattr(modulo_tui, "inquirer", prompt)
    console, saida = _console()

    codigo = modulo_tui.executar_tui(console=console)

    assert codigo == CODIGO_INTERROMPIDO
    texto = saida.getvalue()
    assert "cancelada" in texto
    assert "Traceback" not in texto


def test_tui_sem_arquivos_retorna_sucesso(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    entrada = tmp_path / "input"
    entrada.mkdir()
    monkeypatch.setenv("INPUT_DIR", str(entrada))
    console, saida = _console()

    codigo = modulo_tui.executar_tui(
        console=console,
        idioma="pt-br",
        voz="pf_dora",
        velocidade="1.0",
        sim=True,
    )

    assert codigo == CODIGO_SUCESSO
    assert "Nenhum arquivo Markdown" in saida.getvalue()


def test_tui_sem_selecao_retorna_sucesso(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    entrada = _preparar_entrada(tmp_path)
    monkeypatch.setenv("INPUT_DIR", str(entrada))
    prompt = InquirerFalso(
        idiomas=["pt-br"],
        vozes=["pf_dora"],
        arquivos=[],
        confirmar=True,
    )
    monkeypatch.setattr(modulo_tui, "inquirer", prompt)
    console, saida = _console()

    codigo = modulo_tui.executar_tui(console=console)

    assert codigo == CODIGO_SUCESSO
    assert "Nenhum arquivo selecionado." in saida.getvalue()


def test_tui_repassa_interrupcao_da_conversao(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    entrada = _preparar_entrada(tmp_path)
    monkeypatch.setenv("INPUT_DIR", str(entrada))
    monkeypatch.setenv("OUTPUT_DIR", str(tmp_path / "output"))

    def conversao_falsa(arquivos: object, **kwargs: Any) -> int:
        return CODIGO_INTERROMPIDO

    monkeypatch.setattr(modulo_tui, "executar_conversao", conversao_falsa)
    console, saida = _console()

    codigo = modulo_tui.executar_tui(
        console=console,
        idioma="pt-br",
        voz="pf_dora",
        velocidade="1.0",
        arquivos=["a.md"],
        sim=True,
    )

    assert codigo == CODIGO_INTERROMPIDO
    assert "Traceback" not in saida.getvalue()
