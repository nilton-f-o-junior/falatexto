"""Testes da hierarquia de exceções próprias."""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

from app import erros


CLASSES_DE_ERRO = (
    erros.ErroConfiguracao,
    erros.ErroIdioma,
    erros.ErroVoz,
    erros.ErroVelocidade,
    erros.ErroCaminho,
    erros.ErroCaminhoInvalido,
    erros.ErroArquivoNaoEncontrado,
    erros.ErroExtensaoInvalida,
    erros.ErroSaida,
    erros.ErroEntrada,
    erros.ErroLeitura,
    erros.ErroEncoding,
    erros.ErroTextoVazio,
    erros.ErroSintese,
    erros.ErroAudio,
    erros.ErroNenhumAudio,
    erros.ErroConversao,
    erros.ErroGravacao,
)


@pytest.mark.parametrize("classe", CLASSES_DE_ERRO)
def test_todas_as_excecoes_derivam_da_base(classe: type[Exception]) -> None:
    assert issubclass(classe, erros.ErroAplicacao)


def test_alias_erro_app_aponta_para_a_base() -> None:
    assert erros.ErroApp is erros.ErroAplicacao


def test_excecao_preserva_mensagem() -> None:
    with pytest.raises(erros.ErroAplicacao, match="falha controlada"):
        raise erros.ErroConfiguracao("falha controlada")


def test_nucleo_nao_chama_sys_exit() -> None:
    raiz_app = Path(__file__).resolve().parents[1] / "app"
    for arquivo in raiz_app.glob("*.py"):
        arvore = ast.parse(arquivo.read_text(encoding="utf-8"), filename=str(arquivo))
        for no in ast.walk(arvore):
            if not isinstance(no, ast.Call):
                continue
            funcao = no.func
            if (
                isinstance(funcao, ast.Attribute)
                and funcao.attr == "exit"
                and isinstance(funcao.value, ast.Name)
                and funcao.value.id == "sys"
            ):
                pytest.fail(f"sys.exit encontrado em {arquivo}")
