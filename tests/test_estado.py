"""Testes da persistência do último diretório usado pela TUI."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from app.estado import (
    NOME_ARQUIVO_ESTADO,
    caminho_estado,
    diretorio_estado,
    ler_ultimo_diretorio_usado,
    registrar_diretorio_usado,
)


def test_diretorio_estado_usa_variavel_de_ambiente(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("ESTADO_DIR", str(tmp_path / "estado"))

    assert diretorio_estado() == tmp_path / "estado"
    assert caminho_estado() == tmp_path / "estado" / NOME_ARQUIVO_ESTADO


def test_diretorio_estado_usa_cache_do_usuario_por_padrao(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("ESTADO_DIR", raising=False)
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path / "cache"))

    assert diretorio_estado() == tmp_path / "cache" / "falatexto"


def test_registrar_e_ler_ultimo_diretorio(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("ESTADO_DIR", str(tmp_path / "estado"))
    entrada = tmp_path / "entrada"
    entrada.mkdir()

    assert ler_ultimo_diretorio_usado() is None

    registrar_diretorio_usado(entrada)

    assert ler_ultimo_diretorio_usado() == entrada.resolve()
    dados = json.loads(caminho_estado().read_text(encoding="utf-8"))
    assert dados["ultimo_diretorio_usado"] == str(entrada.resolve())


@pytest.mark.parametrize(
    "conteudo",
    [
        "não é json",
        "[]",
        '{"ultimo_diretorio_usado": 123}',
        '{"ultimo_diretorio_usado": "   "}',
    ],
)
def test_estado_invalido_ou_corrompido_retorna_none(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    conteudo: str,
) -> None:
    monkeypatch.setenv("ESTADO_DIR", str(tmp_path / "estado"))
    caminho = caminho_estado()
    caminho.parent.mkdir(parents=True)
    caminho.write_text(conteudo, encoding="utf-8")

    assert ler_ultimo_diretorio_usado() is None


def test_registrar_nao_falha_quando_diretorio_de_estado_e_invalido(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    arquivo = tmp_path / "nao-e-diretorio"
    arquivo.write_text("x", encoding="utf-8")
    monkeypatch.setenv("ESTADO_DIR", str(arquivo))

    registrar_diretorio_usado(tmp_path)

    assert ler_ultimo_diretorio_usado() is None
