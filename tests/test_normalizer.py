"""Testes do normalizador de texto para fala."""

from __future__ import annotations

from pathlib import Path

import pytest

import app.normalizer as modulo_normalizador
from app.configuracao import Configuracao, Pausas
from app.erros import ErroConfiguracao, ErroEntrada, ErroIdioma
from app.idiomas import obter_idioma
from app.normalizer import normalizar, normalizar_texto

DIRETORIO_CONFIG = Path(__file__).resolve().parents[1] / "config"


def test_expande_abreviacao_livre_sem_numero() -> None:
    texto = "Dr. Silva chegou."

    assert (
        normalizar(texto, "pt-br", {"dr.": "Doutor"})
        == "Doutor Silva chegou."
    )


def test_abreviacao_e_insensivel_a_maiusculas() -> None:
    assert (
        normalizar("DR. Silva", "pt-br", {"dr.": "Doutor"})
        == "Doutor Silva"
    )


@pytest.mark.parametrize(
    ("idioma", "abreviacoes", "texto", "esperado"),
    [
        ("en", {"no.": "number"}, "No. 5", "number five"),
        ("en", {"in.": "inches"}, "in. 5", "inches five"),
        ("en", {"p.": "page"}, "p. 5", "page five"),
        ("en", {"ch.": "chapter"}, "ch. 5", "chapter five"),
        ("en", {"sec.": "section"}, "sec. 5", "section five"),
        ("en", {"est.": "Estimated"}, "Est. 5", "Estimated five"),
        ("pt-br", {"par.": "parágrafo"}, "par. 5", "parágrafo cinco"),
        ("pt-br", {"cap.": "capítulo"}, "cap. 5", "capítulo cinco"),
        ("pt-br", {"art.": "artigo"}, "art. 5", "artigo cinco"),
    ],
)
def test_abreviacoes_ambiguas_com_numero_sao_expandidas(
    idioma: str,
    abreviacoes: dict[str, str],
    texto: str,
    esperado: str,
) -> None:
    assert normalizar(texto, idioma, abreviacoes) == esperado


@pytest.mark.parametrize(
    ("idioma", "abreviacoes", "texto"),
    [
        ("en", {"no.": "number"}, "No. idea"),
        ("en", {"in.": "inches"}, "in. theory"),
        ("en", {"p.": "page"}, "p. text"),
        ("en", {"ch.": "chapter"}, "ch. title"),
        ("en", {"sec.": "section"}, "sec. intro"),
        ("en", {"est.": "Estimated"}, "Est. value"),
        ("pt-br", {"par.": "parágrafo"}, "par. texto"),
        ("pt-br", {"cap.": "capítulo"}, "cap. disto"),
        ("pt-br", {"art.": "artigo"}, "art. qualquer"),
    ],
)
def test_abreviacoes_ambiguas_sem_numero_nao_sao_expandidas(
    idioma: str,
    abreviacoes: dict[str, str],
    texto: str,
) -> None:
    assert normalizar(texto, idioma, abreviacoes) == texto


def test_abreviacao_ambigua_nao_consome_abreviacao_maior() -> None:
    abreviacoes = {"p.": "page", "p. ex.": "for example"}

    assert (
        normalizar("p. ex. 5", "en", abreviacoes)
        == "for example five"
    )


def test_abreviacoes_reais_do_idioma() -> None:
    assert (
        normalizar(
            "Dr. Silva e 10km.",
            "pt-br",
            diretorio_config=DIRETORIO_CONFIG,
        )
        == "Doutor Silva e dez quilômetros."
    )


def test_abreviacao_real_ambigua_com_numero() -> None:
    assert (
        normalizar(
            "No. 5 and p. 10.",
            "en",
            diretorio_config=DIRETORIO_CONFIG,
        )
        == "number five and page ten."
    )


def test_abreviacao_real_ambigua_sem_numero() -> None:
    assert (
        normalizar(
            "No. idea and p. text; cap. 3 e cap. texto.",
            "pt-br",
            diretorio_config=DIRETORIO_CONFIG,
        )
        == "No. idea and p. text; capítulo três e cap. texto."
    )


def test_falha_em_um_trecho_mantem_original_sem_derrubar_o_texto(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    original = modulo_normalizador._inteiro_para_palavras

    def falhar_apenas_no_22(numero: int, idioma: object) -> str:
        if numero == 22:
            raise RuntimeError("falha simulada")
        return original(numero, idioma)  # type: ignore[arg-type]

    monkeypatch.setattr(
        modulo_normalizador,
        "_inteiro_para_palavras",
        falhar_apenas_no_22,
    )

    assert (
        normalizar("Capítulo 22 e 31", "pt-br", {})
        == "Capítulo 22 e trinta e um"
    )


@pytest.mark.parametrize(
    "texto",
    [
        "Capítulo 22",
        "Faixa 22-31.",
        "Taxa de 50%.",
        "Custa R$ 10,00.",
        "1º lugar",
    ],
)
def test_falha_de_conversao_nao_propaga_excecao(
    monkeypatch: pytest.MonkeyPatch,
    texto: str,
) -> None:
    def falhar(*args: object, **kwargs: object) -> str:
        raise RuntimeError("falha simulada")

    monkeypatch.setattr(modulo_normalizador, "num2words", falhar)

    assert normalizar(texto, "pt-br", {}) == texto


@pytest.mark.parametrize(
    ("idioma", "texto", "esperado"),
    [
        ("pt-br", "Temos 10 livros.", "Temos dez livros."),
        ("en", "We have 10 books.", "We have ten books."),
        ("es", "Tenemos 10 libros.", "Tenemos diez libros."),
    ],
)
def test_normaliza_inteiros(
    idioma: str, texto: str, esperado: str
) -> None:
    assert normalizar(texto, idioma, {}) == esperado


@pytest.mark.parametrize(
    ("idioma", "texto", "esperado"),
    [
        ("pt-br", "O valor é 10,5.", "O valor é dez vírgula cinco."),
        ("en", "The value is 10.5.", "The value is ten point five."),
        ("es", "El valor es 10,5.", "El valor es diez punto cinco."),
    ],
)
def test_normaliza_decimais(
    idioma: str, texto: str, esperado: str
) -> None:
    assert normalizar(texto, idioma, {}) == esperado


@pytest.mark.parametrize(
    ("idioma", "texto", "esperado"),
    [
        ("pt-br", "1.000 páginas", "mil páginas"),
        ("en", "1,000 pages", "one thousand pages"),
        ("es", "1.000 páginas", "mil páginas"),
    ],
)
def test_normaliza_separador_de_milhar(
    idioma: str, texto: str, esperado: str
) -> None:
    assert normalizar(texto, idioma, {}) == esperado


def test_capitulo_22_vira_capitulo_vinte_e_dois() -> None:
    assert (
        normalizar(
            "Capítulo 22",
            "pt-br",
            diretorio_config=DIRETORIO_CONFIG,
        )
        == "Capítulo vinte e dois"
    )


def test_numero_negativo_nao_e_tratado_como_intervalo() -> None:
    resultado = normalizar("-5", "pt-br", {})

    assert resultado == "-cinco"
    assert " a " not in resultado


def test_um_milhao_funciona() -> None:
    assert normalizar("1.000.000", "pt-br", {}) == "um milhão"
    assert normalizar("1,000,000", "en", {}) == "one million"


def test_etc_no_fim_da_frase_mantem_ponto_final() -> None:
    assert (
        normalizar(
            "Isso é etc.",
            "pt-br",
            diretorio_config=DIRETORIO_CONFIG,
        )
        == "Isso é et cetera."
    )
    assert (
        normalizar(
            "Isso é etc. Fim.",
            "pt-br",
            diretorio_config=DIRETORIO_CONFIG,
        )
        == "Isso é et cetera. Fim."
    )


def test_data_e_hora_comportamento_atual_sem_tratamento_especial() -> None:
    # Comportamento atual apenas documentado; datas e horas não têm
    # normalização especial nesta etapa.
    assert (
        normalizar("22/05/2026", "pt-br", {})
        == "vinte e dois/cinco/dois mil e vinte e seis"
    )
    assert normalizar("10:30", "pt-br", {}) == "dez:trinta"


@pytest.mark.parametrize(
    ("idioma", "texto", "esperado"),
    [
        ("pt-br", "Faixa 22-31.", "Faixa vinte e dois a trinta e um."),
        ("pt-br", "Faixa 22–31.", "Faixa vinte e dois a trinta e um."),
        ("en", "Range 22-31.", "Range twenty-two to thirty-one."),
        ("en", "Range 22–31.", "Range twenty-two to thirty-one."),
        ("es", "Rango 22-31.", "Rango veintidós a treinta y uno."),
        ("es", "Rango 22–31.", "Rango veintidós a treinta y uno."),
    ],
)
def test_hifen_e_meia_risca_entre_numeros_viram_intervalo(
    idioma: str, texto: str, esperado: str
) -> None:
    assert normalizar(texto, idioma, {}) == esperado


@pytest.mark.parametrize("travessao", ["-", "–", "—"])
def test_travessao_entre_palavras_nao_vira_intervalo(
    travessao: str,
) -> None:
    texto = f"palavra {travessao} palavra"

    assert normalizar(texto, "pt-br", {}) == texto


def test_intervalo_com_espacos() -> None:
    assert (
        normalizar("Faixa 22 - 31.", "pt-br", {})
        == "Faixa vinte e dois a trinta e um."
    )


@pytest.mark.parametrize(
    ("idioma", "texto", "esperado"),
    [
        ("pt-br", "Taxa de 50%.", "Taxa de cinquenta por cento."),
        ("en", "Rate of 50%.", "Rate of fifty percent."),
        ("es", "Tasa de 50%.", "Tasa de cincuenta por ciento."),
    ],
)
def test_normaliza_porcentagem(
    idioma: str, texto: str, esperado: str
) -> None:
    assert normalizar(texto, idioma, {}) == esperado


def test_normaliza_porcentagem_com_espaco_e_decimal() -> None:
    assert (
        normalizar("Taxa de 10,5 %.", "pt-br", {})
        == "Taxa de dez vírgula cinco por cento."
    )


@pytest.mark.parametrize(
    ("idioma", "texto", "esperado"),
    [
        ("pt-br", "Custa R$ 10,00.", "Custa dez reais."),
        (
            "pt-br",
            "Custa R$ 1,50.",
            "Custa um real e cinquenta centavos.",
        ),
        ("pt-br", "Custa US$ 10.", "Custa dez dólares."),
        ("pt-br", "Custa $ 10.", "Custa dez dólares."),
        ("en", "It costs $10.", "It costs ten dollars."),
        (
            "en",
            "It costs $1.50.",
            "It costs one dollar and fifty cents.",
        ),
        ("en", "It costs US$10.", "It costs ten US dollars."),
        ("es", "Cuesta €1.", "Cuesta un euro."),
        ("es", "Cuesta €21.", "Cuesta veintiún euros."),
        ("es", "Cuesta $10.", "Cuesta diez dólares."),
    ],
)
def test_normaliza_moeda(
    idioma: str, texto: str, esperado: str
) -> None:
    assert normalizar(texto, idioma, {}) == esperado


def test_normaliza_moeda_feminina_em_espanhol() -> None:
    assert normalizar("Cuesta £1.", "es", {}) == "Cuesta una libra."


@pytest.mark.parametrize(
    ("idioma", "texto", "esperado"),
    [
        (
            "pt-br",
            "1º, 2º, 1ª e 2ª.",
            "primeiro, segundo, primeira e segunda.",
        ),
        (
            "pt-br",
            "22º e 22ª.",
            "vigésimo segundo e vigésima segunda.",
        ),
        (
            "en",
            "1st, 2nd, 3rd e 4th.",
            "first, second, third e fourth.",
        ),
        ("es", "1.º y 1.ª.", "primero y primera."),
    ],
)
def test_normaliza_ordinais(
    idioma: str, texto: str, esperado: str
) -> None:
    assert normalizar(texto, idioma, {}) == esperado


def test_abreviacao_n_ordinal_nao_e_confundida_com_ordinal() -> None:
    assert (
        normalizar(
            "n.º 5",
            "pt-br",
            diretorio_config=DIRETORIO_CONFIG,
        )
        == "número cinco"
    )


@pytest.mark.parametrize(
    ("texto", "esperado"),
    [
        ("10 km", "dez quilômetros"),
        ("10km", "dez quilômetros"),
        ("3 kg", "três quilogramas"),
        ("3kg", "três quilogramas"),
    ],
)
def test_expande_unidades_coladas_ou_separadas(
    texto: str, esperado: str
) -> None:
    assert (
        normalizar(texto, "pt-br", diretorio_config=DIRETORIO_CONFIG)
        == esperado
    )


def test_nao_normaliza_digitos_dentro_de_palavras() -> None:
    assert normalizar("MP3 e COVID19", "pt-br", {}) == "MP3 e COVID19"


def test_normaliza_espacos_e_preserva_paragrafos() -> None:
    texto = "  A   10  \n\n\n B  "

    assert normalizar(texto, "pt-br", {}) == "A dez\n\nB"


def test_aceita_configuracao_completa() -> None:
    configuracao = Configuracao(
        idioma=obter_idioma("en"),
        simbolos=(),
        abreviacoes={"no.": "number"},
        pausas=Pausas(),
    )

    assert normalizar("No. 5", configuracao) == "number five"


def test_alias_normalizar_texto() -> None:
    assert normalizar_texto("10 itens", "pt-br", {}) == "dez itens"


def test_normalizar_exige_string() -> None:
    with pytest.raises(ErroEntrada):
        normalizar(None)  # type: ignore[arg-type]


def test_normalizar_exige_mapeamento_de_abreviacoes() -> None:
    with pytest.raises(ErroConfiguracao):
        normalizar("Texto", "pt-br", ("dr.",))  # type: ignore[arg-type]


def test_normalizar_rejeita_abreviacao_vazia() -> None:
    with pytest.raises(ErroConfiguracao):
        normalizar("Texto", "pt-br", {"": "Doutor"})


def test_normalizar_rejeita_forma_falada_vazia() -> None:
    with pytest.raises(ErroConfiguracao):
        normalizar("Texto", "pt-br", {"dr.": ""})


def test_normalizar_rejeita_idioma_invalido() -> None:
    with pytest.raises(ErroIdioma):
        normalizar("Texto", "fr", {})
