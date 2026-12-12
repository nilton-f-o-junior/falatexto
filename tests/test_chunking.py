"""Testes da segmentação de texto para síntese."""

from __future__ import annotations

from pathlib import Path

import pytest

from app.chunking import (
    LIMITE_CARACTERES_TRECHO,
    Trecho,
    dividir_em_trechos,
    textos_dos_trechos,
)
from app.configuracao import Pausas
from app.erros import ErroConfiguracao, ErroEntrada
from app.normalizer import normalizar

DIRETORIO_CONFIG = Path(__file__).resolve().parents[1] / "config"


def test_texto_vazio_retorna_tupla_vazia() -> None:
    assert dividir_em_trechos(" \n\n ") == ()


def test_paragrafos_e_sentencas_recebem_as_pausas_corretas() -> None:
    trechos = dividir_em_trechos(
        "Primeira frase. Segunda frase.\n\nTerceira frase.",
        Pausas(300, 150),
    )

    assert textos_dos_trechos(trechos) == (
        "Primeira frase.",
        "Segunda frase.",
        "Terceira frase.",
    )
    assert [trecho.pausa_apos_ms for trecho in trechos] == [150, 300, 0]


def test_texto_sem_pontuacao_gera_um_unico_trecho() -> None:
    trechos = dividir_em_trechos("Texto sem ponto final")

    assert len(trechos) == 1
    assert trechos[0].texto == "Texto sem ponto final"
    assert trechos[0].pausa_apos_ms == 0


def test_linhas_simples_do_mesmo_paragrafo_sao_unidas() -> None:
    trechos = dividir_em_trechos("linha um\nlinha dois")

    assert textos_dos_trechos(trechos) == ("linha um linha dois",)


def test_paragrafos_separados_por_linha_com_espacos() -> None:
    trechos = dividir_em_trechos("A.\n \nB.")

    assert textos_dos_trechos(trechos) == ("A.", "B.")
    assert [trecho.pausa_apos_ms for trecho in trechos] == [300, 0]


def test_et_cetera_seguido_de_minuscula_nao_quebra_a_sentenca() -> None:
    trechos = dividir_em_trechos("Usamos et cetera. e outras frutas.")

    assert textos_dos_trechos(trechos) == (
        "Usamos et cetera. e outras frutas.",
    )


def test_et_cetera_no_fim_real_da_frase_quebra_antes_da_proxima() -> None:
    trechos = dividir_em_trechos("Isso é et cetera. Fim.")

    assert textos_dos_trechos(trechos) == ("Isso é et cetera.", "Fim.")


def test_abreviacao_expandida_pelo_normalizador_nao_quebra_sentenca() -> None:
    texto = normalizar(
        "Usamos maçãs, bananas, etc. e outras frutas.",
        "pt-br",
        diretorio_config=DIRETORIO_CONFIG,
    )

    assert texto == "Usamos maçãs, bananas, et cetera e outras frutas."
    assert textos_dos_trechos(dividir_em_trechos(texto)) == (texto,)


def test_limite_padrao_de_caracteres_e_400() -> None:
    assert LIMITE_CARACTERES_TRECHO == 400


def test_sentenca_longa_e_quebrada_sem_perder_palavras() -> None:
    texto = " ".join(["palavra"] * 10)
    trechos = dividir_em_trechos(texto, max_caracteres=20)

    assert len(trechos) > 1
    assert all(len(trecho.texto) <= 20 for trecho in trechos)
    assert " ".join(textos_dos_trechos(trechos)) == texto


def test_partes_de_uma_sentenca_usam_pausa_de_sentenca() -> None:
    trechos = dividir_em_trechos("uma frase muito longa", max_caracteres=10)

    assert len(trechos) > 1
    assert all(trecho.pausa_apos_ms == 150 for trecho in trechos[:-1])
    assert trechos[-1].pausa_apos_ms == 0


def test_palavra_maior_que_o_limite_e_dividida() -> None:
    trechos = dividir_em_trechos("a" * 25 + " fim", max_caracteres=10)

    assert all(len(trecho.texto) <= 10 for trecho in trechos)
    assert "".join(textos_dos_trechos(trechos[:-1])) == "a" * 25


def test_trecho_remove_espacos_das_bordas() -> None:
    trecho = Trecho("  texto  ", 10)

    assert trecho.texto == "texto"
    assert trecho.pausa_apos_ms == 10


@pytest.mark.parametrize("texto", [None, 1, [], b"texto"])
def test_texto_invalido_gera_erro(texto: object) -> None:
    with pytest.raises(ErroEntrada):
        dividir_em_trechos(texto)  # type: ignore[arg-type]


@pytest.mark.parametrize("limite", [0, -1, 1.5, True, "10"])
def test_limite_invalido_gera_erro(limite: object) -> None:
    with pytest.raises(ErroEntrada):
        dividir_em_trechos("texto", max_caracteres=limite)  # type: ignore[arg-type]


def test_pausas_invalidas_geram_erro() -> None:
    with pytest.raises(ErroConfiguracao):
        dividir_em_trechos("texto", pausas=object())  # type: ignore[arg-type]


@pytest.mark.parametrize(
    ("texto", "pausa"),
    [("", 0), ("   ", 0), (None, 0), ("texto", -1), ("texto", 1.5)],
)
def test_trecho_invalido_gera_erro(texto: object, pausa: object) -> None:
    with pytest.raises(ErroEntrada):
        Trecho(texto, pausa)  # type: ignore[arg-type]
