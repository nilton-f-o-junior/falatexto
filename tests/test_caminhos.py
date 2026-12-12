"""Testes de nomes de saída, listagem e resolução segura de caminhos."""

from __future__ import annotations

from pathlib import Path

import pytest

from app.caminhos import (
    caminho_saida_mp3,
    diretorio_entrada_padrao,
    diretorio_saida_padrao,
    e_arquivo_markdown,
    garantir_diretorio_saida,
    gerar_nome_saida,
    listar_markdown,
    nome_saida_mp3,
    resolver_caminho_entrada,
)
from app.erros import (
    ErroArquivoNaoEncontrado,
    ErroCaminhoInvalido,
    ErroExtensaoInvalida,
    ErroSaida,
)


@pytest.mark.parametrize(
    ("entrada", "esperado"),
    [
        ("texto.md", "texto.mp3"),
        ("a/b/texto.md", "texto.mp3"),
        ("texto.com.pontos.md", "texto.com.pontos.mp3"),
        ("TEXTO.MD", "TEXTO.mp3"),
        ("com espaço e ação.md", "com espaço e ação.mp3"),
    ],
)
def test_nome_saida_mp3(entrada: str, esperado: str) -> None:
    assert nome_saida_mp3(entrada) == esperado


def test_alias_gerar_nome_saida() -> None:
    assert gerar_nome_saida("a.md") == nome_saida_mp3("a.md")


@pytest.mark.parametrize("entrada", ["texto.txt", "texto", ".md", "a/b"])
def test_nome_saida_rejeita_extensao_invalida(entrada: str) -> None:
    with pytest.raises(ErroExtensaoInvalida):
        nome_saida_mp3(entrada)


@pytest.mark.parametrize(
    ("entrada", "esperado"),
    [("a.md", True), ("A.MD", True), ("a.markdown", False), ("a", False)],
)
def test_e_arquivo_markdown(entrada: str, esperado: bool) -> None:
    assert e_arquivo_markdown(entrada) is esperado


def test_caminho_saida_plano(tmp_path: Path) -> None:
    resultado = caminho_saida_mp3("sub/pasta/texto.md", tmp_path)
    assert resultado == tmp_path / "texto.mp3"


def test_caminho_saida_padrao_respeita_ambiente(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("OUTPUT_DIR", str(tmp_path))
    assert caminho_saida_mp3("a.md") == tmp_path / "a.mp3"


def test_diretorios_padrao_respeitam_ambiente(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    entrada = tmp_path / "entrada"
    saida = tmp_path / "saida"
    monkeypatch.setenv("INPUT_DIR", str(entrada))
    monkeypatch.setenv("OUTPUT_DIR", str(saida))

    assert diretorio_entrada_padrao() == entrada
    assert diretorio_saida_padrao() == saida


def test_diretorio_saida_e_criado(tmp_path: Path) -> None:
    destino = tmp_path / "a" / "b"
    resultado = garantir_diretorio_saida(destino)

    assert destino.is_dir()
    assert resultado == destino.resolve()


def test_diretorio_saida_rejeita_arquivo(tmp_path: Path) -> None:
    arquivo = tmp_path / "arquivo"
    arquivo.write_text("x", encoding="utf-8")

    with pytest.raises(ErroSaida):
        garantir_diretorio_saida(arquivo)


def test_resolver_caminho_entrada_simples(tmp_path: Path) -> None:
    arquivo = tmp_path / "texto.md"
    arquivo.write_text("# oi", encoding="utf-8")

    resultado = resolver_caminho_entrada("texto.md", tmp_path)
    assert resultado == arquivo.resolve()


def test_resolver_caminho_entrada_aninhado(tmp_path: Path) -> None:
    sub = tmp_path / "a" / "b"
    sub.mkdir(parents=True)
    arquivo = sub / "texto.md"
    arquivo.write_text("# oi", encoding="utf-8")

    resultado = resolver_caminho_entrada(Path("a/b/texto.md"), tmp_path)
    assert resultado == arquivo.resolve()


def test_resolver_caminho_entrada_extensao_maiuscula(tmp_path: Path) -> None:
    arquivo = tmp_path / "texto.MD"
    arquivo.write_text("# oi", encoding="utf-8")

    assert resolver_caminho_entrada("texto.MD", tmp_path) == arquivo.resolve()


def test_resolver_caminho_entrada_inexistente(tmp_path: Path) -> None:
    with pytest.raises(ErroArquivoNaoEncontrado, match="não encontrado"):
        resolver_caminho_entrada("nao-existe.md", tmp_path)


def test_resolver_caminho_entrada_absoluto(tmp_path: Path) -> None:
    arquivo = tmp_path / "texto.md"
    arquivo.write_text("# oi", encoding="utf-8")

    with pytest.raises(ErroCaminhoInvalido, match="relativo"):
        resolver_caminho_entrada(arquivo, tmp_path)


def test_resolver_caminho_entrada_com_ponto_ponto(tmp_path: Path) -> None:
    with pytest.raises(ErroCaminhoInvalido, match="\\.\\."):
        resolver_caminho_entrada("../fora.md", tmp_path)


def test_resolver_caminho_entrada_extensao_invalida(tmp_path: Path) -> None:
    arquivo = tmp_path / "texto.txt"
    arquivo.write_text("x", encoding="utf-8")

    with pytest.raises(ErroExtensaoInvalida):
        resolver_caminho_entrada("texto.txt", tmp_path)


def test_resolver_caminho_entrada_diretorio(tmp_path: Path) -> None:
    pasta = tmp_path / "pasta.md"
    pasta.mkdir()

    with pytest.raises(ErroCaminhoInvalido, match="arquivo"):
        resolver_caminho_entrada("pasta.md", tmp_path)


def test_resolver_caminho_entrada_raiz_inexistente(tmp_path: Path) -> None:
    with pytest.raises(ErroCaminhoInvalido, match="diretório de entrada"):
        resolver_caminho_entrada("texto.md", tmp_path / "nao-existe")


def test_resolver_caminho_entrada_link_para_fora(tmp_path: Path) -> None:
    fora = tmp_path / "fora"
    dentro = tmp_path / "dentro"
    fora.mkdir()
    dentro.mkdir()
    arquivo_fora = fora / "segredo.md"
    arquivo_fora.write_text("# segredo", encoding="utf-8")
    (dentro / "link.md").symlink_to(arquivo_fora)

    with pytest.raises(ErroCaminhoInvalido, match="escapa"):
        resolver_caminho_entrada("link.md", dentro)


def test_resolver_caminho_entrada_padrao(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("INPUT_DIR", str(tmp_path))
    arquivo = tmp_path / "texto.md"
    arquivo.write_text("# oi", encoding="utf-8")

    assert resolver_caminho_entrada("texto.md") == arquivo.resolve()


def test_listar_markdown_recursivo_e_ignorado(tmp_path: Path) -> None:
    (tmp_path / "a.md").write_text("a", encoding="utf-8")
    (tmp_path / "F.MD").write_text("f", encoding="utf-8")
    (tmp_path / "ignorado.txt").write_text("x", encoding="utf-8")
    (tmp_path / ".oculto.md").write_text("x", encoding="utf-8")

    sub = tmp_path / "sub"
    sub.mkdir()
    (sub / "b.md").write_text("b", encoding="utf-8")
    (sub / "c.txt").write_text("c", encoding="utf-8")

    oculto = tmp_path / ".git"
    oculto.mkdir()
    (oculto / "d.md").write_text("d", encoding="utf-8")

    audios = tmp_path / "audios_gerados"
    audios.mkdir()
    (audios / "e.md").write_text("e", encoding="utf-8")

    assert listar_markdown(tmp_path) == [
        Path("a.md"),
        Path("F.MD"),
        Path("sub/b.md"),
    ]


def test_listar_markdown_permite_ignorar_extras(tmp_path: Path) -> None:
    (tmp_path / "a.md").write_text("a", encoding="utf-8")
    temp = tmp_path / "temp"
    temp.mkdir()
    (temp / "b.md").write_text("b", encoding="utf-8")

    assert listar_markdown(tmp_path, ignorar_diretorios=("temp",)) == [
        Path("a.md")
    ]


def test_listar_markdown_raiz_invalida(tmp_path: Path) -> None:
    with pytest.raises(ErroCaminhoInvalido):
        listar_markdown(tmp_path / "nao-existe")
