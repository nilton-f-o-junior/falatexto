"""Testes do mapeamento de idiomas e vozes."""

from __future__ import annotations

import pytest

from app.erros import ErroIdioma, ErroVoz
from app.idiomas import (
    IDIOMAS,
    Idioma,
    genero_voz,
    idiomas_disponiveis,
    obter_idioma,
    rotulo_voz,
    validar_voz,
    vozes_do_idioma,
)


def test_idiomas_disponiveis_na_ordem_esperada() -> None:
    assert [idioma.chave for idioma in idiomas_disponiveis()] == [
        "pt-br",
        "en",
        "es",
    ]


@pytest.mark.parametrize(
    ("chave", "lang_code", "num2words", "voz_padrao"),
    [
        ("pt-br", "p", "pt_BR", "pf_dora"),
        ("en", "a", "en", "af_heart"),
        ("es", "e", "es", "ef_dora"),
    ],
)
def test_mapeamento_principal(
    chave: str, lang_code: str, num2words: str, voz_padrao: str
) -> None:
    idioma = IDIOMAS[chave]
    assert idioma.lang_code == lang_code
    assert idioma.num2words == num2words
    assert idioma.voz_padrao == voz_padrao
    assert voz_padrao in idioma.vozes


@pytest.mark.parametrize(
    ("entrada", "esperado"),
    [
        ("pt-br", "pt-br"),
        ("PT-BR", "pt-br"),
        ("pt_br", "pt-br"),
        ("pt", "pt-br"),
        ("Português", "pt-br"),
        ("en", "en"),
        ("en-US", "en"),
        ("en_us", "en"),
        ("Inglês", "en"),
        ("es", "es"),
        ("es-ES", "es"),
        ("Espanhol", "es"),
    ],
)
def test_aliases_de_idioma(entrada: str, esperado: str) -> None:
    assert obter_idioma(entrada).chave == esperado


def test_obter_idioma_aceita_instancia() -> None:
    idioma = IDIOMAS["pt-br"]
    assert obter_idioma(idioma) is idioma


@pytest.mark.parametrize("entrada", ["", "fr", "it", "portugues europeu", None, 1])
def test_idioma_invalido(entrada: object) -> None:
    with pytest.raises(ErroIdioma):
        obter_idioma(entrada)  # type: ignore[arg-type]


@pytest.mark.parametrize(
    ("idioma", "voz"),
    [
        ("pt-br", "pf_dora"),
        ("pt-br", "pm_alex"),
        ("en", "af_heart"),
        ("en", "af_bella"),
        ("en", "am_onyx"),
        ("es", "ef_dora"),
        ("es", "em_alex"),
    ],
)
def test_validar_voz_aceita_voz_do_idioma(idioma: str, voz: str) -> None:
    assert validar_voz(idioma, voz) == voz


def test_validar_voz_usa_padrao_quando_omitida() -> None:
    assert validar_voz("pt-br") == "pf_dora"
    assert validar_voz("en", None) == "af_heart"
    assert validar_voz("es") == "ef_dora"


def test_validar_voz_rejeita_vazio_quando_informado() -> None:
    with pytest.raises(ErroVoz):
        validar_voz("en", "  ")


def test_validar_voz_rejeita_voz_de_outro_idioma() -> None:
    with pytest.raises(ErroVoz, match="af_heart"):
        validar_voz("pt-br", "af_heart")


def test_validar_voz_rejeita_nome_desconhecido() -> None:
    with pytest.raises(ErroVoz):
        validar_voz("es", "pf_dora")


def test_validar_voz_rejeita_voz_inglesa_removida() -> None:
    with pytest.raises(ErroVoz, match="am_santa"):
        validar_voz("en", "am_santa")


def test_vozes_do_idioma() -> None:
    assert vozes_do_idioma("pt-br") == ("pf_dora", "pm_alex", "pm_santa")
    assert vozes_do_idioma("en") == ("af_heart", "af_bella", "am_onyx")
    assert len(vozes_do_idioma("en")) == 3
    assert vozes_do_idioma("es") == ("ef_dora", "em_alex", "em_santa")


@pytest.mark.parametrize(
    ("voz", "esperado"),
    [
        ("pf_dora", "Feminina"),
        ("pm_alex", "Masculina"),
        ("af_heart", "Feminina"),
        ("am_onyx", "Masculina"),
        ("ef_dora", "Feminina"),
        ("voz", "Voz"),
    ],
)
def test_genero_voz(voz: str, esperado: str) -> None:
    assert genero_voz(voz) == esperado


def test_rotulo_voz_inclui_genero_e_codigo() -> None:
    assert rotulo_voz("af_heart") == "Feminina — af_heart"
    assert rotulo_voz("af_heart", padrao=True) == (
        "Feminina — af_heart (padrão)"
    )
    assert rotulo_voz("am_onyx") == "Masculina — am_onyx"


def test_idioma_e_imutavel() -> None:
    idioma = Idioma("x", "Teste", "x", "x", ("v",), "v")
    with pytest.raises((AttributeError, TypeError)):
        idioma.chave = "y"  # type: ignore[misc]
