"""Normalização de texto para fala.

A normalização acontece entre a limpeza estrutural do Markdown e a remoção
final de símbolos. Ela é responsável por transformar em palavras aquilo que
o sintetizador não deve ler como símbolo:

- abreviações configuradas por idioma;
- ordinais;
- valores monetários;
- porcentagens;
- intervalos numéricos;
- números e decimais.

Hífens e travessões entre palavras são preservados. Apenas ``-`` e ``–``
entre números viram intervalo; ``—`` continua sendo uma pausa de fala.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from pathlib import Path

from num2words import num2words

from .configuracao import Configuracao, carregar_abreviacoes
from .erros import ErroConfiguracao, ErroEntrada
from .idiomas import Idioma, obter_idioma

ABREVIACOES_AMBIGUAS = frozenset(
    {
        "no.",
        "in.",
        "p.",
        "ch.",
        "sec.",
        "est.",
        "par.",
        "cap.",
        "art.",
    }
)

# Abreviações que normalmente não encerram a frase quando são seguidas por
# outra palavra. O ponto final ainda é mantido quando elas aparecem no fim
# absoluto do texto.
ABREVIACOES_SEM_PONTO_FINAL = frozenset(
    {
        "dr.",
        "dra.",
        "drs.",
        "dras.",
        "sr.",
        "sra.",
        "srs.",
        "sras.",
        "prof.",
        "profa.",
        "profs.",
        "profas.",
        "eng.",
        "enga.",
        "engs.",
        "engas.",
        "mr.",
        "mrs.",
        "ms.",
        "mx.",
        "jr.",
        "ph.d.",
        "m.d.",
        "a.m.",
        "p.m.",
        "s.a.",
        "s.l.",
        "ltda.",
        "inc.",
        "corp.",
        "co.",
        "ltd.",
        "u.s.",
        "u.s.a.",
        "u.k.",
        "e.u.",
    }
)

# Limites que aceitam números ao redor de abreviações, mas não letras. Isso
# permite expandir ``10km`` sem transformar letras de palavras comuns.
_LIMITE_ANTES = r"(?<![^\W\d_])"
_LIMITE_DEPOIS = r"(?![^\W\d_])"

_NUMERO = r"(?:\d{1,3}(?:[.,]\d{3})+|\d+)(?:[.,]\d+)?"

_RE_INTERVALO = re.compile(
    rf"(?<!\w)(?P<inicio>{_NUMERO})\s*[-–]\s*"
    rf"(?P<fim>{_NUMERO})(?!\w)"
)
_RE_PORCENTAGEM = re.compile(
    rf"(?<!\w)(?P<valor>{_NUMERO})\s*%(?!\w)"
)
_RE_MOEDA = re.compile(
    rf"(?<!\w)(?P<simbolo>US\$|R\$|€|£|¥|\$)\s*"
    rf"(?P<valor>{_NUMERO})(?!\w)"
)
_RE_ORDINAL = re.compile(
    rf"(?<!\w)(?P<numero>\d+)(?:\.)?\s*"
    rf"(?P<indicador>[ºª])(?!\w)"
)
_RE_ORDINAL_EN = re.compile(
    rf"(?<!\w)(?P<numero>\d+)"
    rf"(?P<sufixo>st|nd|rd|th)(?!\w)",
    re.I,
)
_RE_NUMERO = re.compile(
    rf"(?<!\w)(?P<numero>{_NUMERO})(?!\w)"
)

_CONECTOR_INTERVALO = {
    "pt-br": "a",
    "en": "to",
    "es": "a",
}

_POR_CENTO = {
    "pt-br": "por cento",
    "en": "percent",
    "es": "por ciento",
}

_CONECTOR_MOEDA = {
    "pt-br": "e",
    "en": "and",
    "es": "y",
}

_CENTAVOS = {
    "pt-br": ("centavo", "centavos"),
    "en": ("cent", "cents"),
    "es": ("centavo", "centavos"),
}

# símbolo -> (singular, plural, gênero)
_MOEDAS: dict[str, dict[str, tuple[str, str, str]]] = {
    "pt-br": {
        "R$": ("real", "reais", "m"),
        "US$": ("dólar", "dólares", "m"),
        "$": ("dólar", "dólares", "m"),
        "€": ("euro", "euros", "m"),
        "£": ("libra", "libras", "f"),
        "¥": ("iene", "ienes", "m"),
    },
    "en": {
        "R$": ("Brazilian real", "Brazilian reais", "m"),
        "US$": ("US dollar", "US dollars", "m"),
        "$": ("dollar", "dollars", "m"),
        "€": ("euro", "euros", "m"),
        "£": ("pound", "pounds", "f"),
        "¥": ("yen", "yen", "m"),
    },
    "es": {
        "R$": ("real brasileño", "reales brasileños", "m"),
        "US$": ("dólar estadounidense", "dólares estadounidenses", "m"),
        "$": ("dólar", "dólares", "m"),
        "€": ("euro", "euros", "m"),
        "£": ("libra", "libras", "f"),
        "¥": ("yen", "yenes", "m"),
    },
}


def _validar_texto(texto: object) -> str:
    if not isinstance(texto, str):
        raise ErroEntrada("O texto a normalizar deve ser uma string.")
    return texto


def _preparar_abreviacoes(
    abreviacoes: Mapping[str, str],
) -> tuple[
    re.Pattern[str] | None,
    dict[str, str],
    re.Pattern[str] | None,
    dict[str, str],
]:
    """Separa as abreviações livres das que exigem número depois."""

    if not isinstance(abreviacoes, Mapping):
        raise ErroConfiguracao(
            "As abreviações devem ser um mapeamento de abreviação para forma "
            "falada."
        )

    livres: dict[str, str] = {}
    ambiguas: dict[str, str] = {}

    for chave, valor in abreviacoes.items():
        if not isinstance(chave, str) or not chave.strip():
            raise ErroConfiguracao("Abreviação inválida nas configurações.")
        if not isinstance(valor, str) or not valor.strip():
            raise ErroConfiguracao(
                f"Forma falada vazia para a abreviação {chave!r}."
            )

        chave = chave.strip().casefold()
        valor = valor.strip()
        if chave in ABREVIACOES_AMBIGUAS:
            ambiguas[chave] = valor
        else:
            livres[chave] = valor

    def compilar(
        mapa: dict[str, str], exigir_numero: bool
    ) -> tuple[re.Pattern[str] | None, dict[str, str]]:
        if not mapa:
            return None, {}

        chaves = sorted(mapa, key=lambda chave: (-len(chave), chave))
        alternancia = "|".join(re.escape(chave) for chave in chaves)
        sufixo = r"(?=\s*\d)" if exigir_numero else _LIMITE_DEPOIS
        padrao = re.compile(
            rf"{_LIMITE_ANTES}({alternancia}){sufixo}",
            re.I,
        )
        return padrao, mapa

    padrao_livre, mapa_livre = compilar(livres, exigir_numero=False)
    padrao_ambiguo, mapa_ambiguo = compilar(ambiguas, exigir_numero=True)
    return padrao_livre, mapa_livre, padrao_ambiguo, mapa_ambiguo


def _manter_ponto_final(
    texto: str,
    correspondencia: re.Match[str],
    chave: str,
    valor: str,
) -> bool:
    """Mantém o ponto quando a abreviação também encerra a frase."""

    if not chave.endswith(".") or valor.endswith("."):
        return False

    resto = texto[correspondencia.end() :]
    if not resto.strip():
        return True

    proximo = texto[correspondencia.end()]
    if proximo in ",;:!?)]}" or proximo == ".":
        return False

    seguinte = re.match(r"\s+(\S)", resto)
    return bool(
        seguinte
        and seguinte.group(1).isupper()
        and chave not in ABREVIACOES_SEM_PONTO_FINAL
    )


def _aplicar_abreviacoes(
    texto: str,
    padrao: re.Pattern[str] | None,
    mapa: Mapping[str, str],
) -> str:
    if padrao is None:
        return texto

    def substituir(correspondencia: re.Match[str]) -> str:
        chave = correspondencia.group(1).casefold()
        valor = mapa.get(chave)
        if valor is None:
            return correspondencia.group(0)

        prefixo = ""
        if (
            correspondencia.start() > 0
            and texto[correspondencia.start() - 1].isdigit()
            and valor[0].isalnum()
        ):
            prefixo = " "

        sufixo = ""
        if (
            correspondencia.end() < len(texto)
            and texto[correspondencia.end()].isdigit()
            and valor[-1].isalnum()
        ):
            sufixo = " "

        if _manter_ponto_final(texto, correspondencia, chave, valor):
            valor += "."

        return f"{prefixo}{valor}{sufixo}"

    return padrao.sub(substituir, texto)


def _separador_decimal(token: str, idioma: Idioma) -> str | None:
    """Descobre o separador decimal conforme o idioma e o formato do token."""

    if "." in token and "," in token:
        return "," if token.rfind(",") > token.rfind(".") else "."

    if "." in token:
        if token.count(".") > 1:
            return None
        if idioma.chave == "en":
            return "."
        if re.fullmatch(r"\d{1,3}(?:\.\d{3})+", token):
            return None
        return "."

    if "," in token:
        if token.count(",") > 1:
            return None
        if idioma.chave in {"pt-br", "es"}:
            return ","
        if re.fullmatch(r"\d{1,3}(?:,\d{3})+", token):
            return None
        return ","

    return None


def _decimal_do_token(token: str, idioma: Idioma) -> Decimal:
    token = token.replace("\u00a0", "").replace(" ", "")
    if not token:
        raise ValueError("Token numérico vazio.")

    separador = _separador_decimal(token, idioma)
    if separador == ".":
        limpo = token.replace(",", "")
    elif separador == ",":
        limpo = token.replace(".", "").replace(",", ".")
    else:
        limpo = token.replace(".", "").replace(",", "")

    try:
        return Decimal(limpo)
    except InvalidOperation as exc:
        raise ValueError(f"Token numérico inválido: {token!r}.") from exc


def _inteiro_para_palavras(numero: int, idioma: Idioma) -> str:
    return num2words(numero, lang=idioma.num2words)


def _numero_para_palavras(token: str, idioma: Idioma) -> str:
    try:
        valor = _decimal_do_token(token, idioma)
        if valor == valor.to_integral_value():
            return _inteiro_para_palavras(int(valor), idioma)
        return num2words(float(valor), lang=idioma.num2words)
    except Exception:
        # A falha em um trecho não deve interromper o arquivo inteiro.
        return token


def _numero_moeda(numero: int, idioma: Idioma, genero: str) -> str:
    texto = _inteiro_para_palavras(numero, idioma)
    if idioma.chave != "es":
        return texto

    # Em espanhol, "uno" vira "un" antes de substantivo masculino e "una"
    # antes de substantivo feminino.
    if texto == "uno":
        return "un" if genero == "m" else "una"
    if texto.endswith("veintiuno"):
        base = texto[: -len("veintiuno")]
        return base + ("veintiún" if genero == "m" else "veintiuna")
    if texto.endswith(" y uno"):
        return texto[:-3] + ("un" if genero == "m" else "una")
    return texto


def _formatar_moeda(simbolo: str, token: str, idioma: Idioma) -> str:
    valor = _decimal_do_token(token, idioma)
    total_centavos = int(
        (valor * 100).quantize(Decimal("1"), rounding=ROUND_HALF_UP)
    )
    maior, centavos = divmod(total_centavos, 100)

    singular, plural, genero = _MOEDAS[idioma.chave][simbolo]
    nome = singular if maior == 1 else plural

    if maior == 0 and centavos == 0:
        return f"{_numero_moeda(0, idioma, genero)} {plural}"

    partes: list[str] = []
    if maior:
        partes.append(f"{_numero_moeda(maior, idioma, genero)} {nome}")

    if centavos:
        cent_singular, cent_plural = _CENTAVOS[idioma.chave]
        cent_nome = cent_singular if centavos == 1 else cent_plural
        partes.append(
            f"{_numero_moeda(centavos, idioma, 'm')} {cent_nome}"
        )

    conector = _CONECTOR_MOEDA[idioma.chave]
    return f" {conector} ".join(partes)


def _feminizar_ordinal(texto: str) -> str:
    return " ".join(re.sub(r"o$", "a", parte) for parte in texto.split())


def _formatar_ordinal(numero: int, indicador: str, idioma: Idioma) -> str:
    texto = num2words(numero, lang=idioma.num2words, to="ordinal")
    if indicador == "ª" and idioma.chave in {"pt-br", "es"}:
        return _feminizar_ordinal(texto)
    return texto


def _normalizar_espacos(texto: str) -> str:
    texto = texto.replace("\r\n", "\n").replace("\r", "\n")
    texto = texto.replace("\u00a0", " ").replace("\t", " ")
    texto = re.sub(r"[ \f\v]+", " ", texto)
    texto = re.sub(r" *\n *", "\n", texto)
    texto = re.sub(r"\n{3,}", "\n\n", texto)
    texto = re.sub(r" +([,.;:!?…])", r"\1", texto)
    return texto.strip()


def normalizar(
    texto: str,
    idioma: str | Idioma | Configuracao = "pt-br",
    abreviacoes: Mapping[str, str] | None = None,
    diretorio_config: str | Path | None = None,
) -> str:
    """Normaliza o texto para leitura pelo Kokoro.

    ``idioma`` pode ser uma chave, um :class:`~app.idiomas.Idioma` ou uma
    :class:`~app.configuracao.Configuracao`. Quando ``abreviacoes`` não é
    informado, o arquivo do idioma é carregado de ``config/``.

    A lista de abreviações ambíguas conhecida só é expandida quando seguida
    de número. As demais abreviações configuradas são expandidas sempre.
    """

    texto = _validar_texto(texto)

    if isinstance(idioma, Configuracao):
        configuracao = idioma
        idioma = configuracao.idioma
        if abreviacoes is None:
            abreviacoes = configuracao.abreviacoes
    else:
        idioma = obter_idioma(idioma)

    if abreviacoes is None:
        abreviacoes = carregar_abreviacoes(idioma, diretorio_config)

    (
        padrao_livre,
        mapa_livre,
        padrao_ambiguo,
        mapa_ambiguo,
    ) = _preparar_abreviacoes(abreviacoes)

    texto = _aplicar_abreviacoes(texto, padrao_livre, mapa_livre)
    texto = _aplicar_abreviacoes(texto, padrao_ambiguo, mapa_ambiguo)

    def substituir_ordinal(correspondencia: re.Match[str]) -> str:
        try:
            return _formatar_ordinal(
                int(correspondencia.group("numero")),
                correspondencia.group("indicador"),
                idioma,
            )
        except Exception:
            return correspondencia.group(0)

    def substituir_ordinal_en(correspondencia: re.Match[str]) -> str:
        try:
            return _formatar_ordinal(
                int(correspondencia.group("numero")),
                "º",
                idioma,
            )
        except Exception:
            return correspondencia.group(0)

    texto = _RE_ORDINAL.sub(substituir_ordinal, texto)
    if idioma.chave == "en":
        texto = _RE_ORDINAL_EN.sub(substituir_ordinal_en, texto)

    def substituir_moeda(correspondencia: re.Match[str]) -> str:
        try:
            return _formatar_moeda(
                correspondencia.group("simbolo"),
                correspondencia.group("valor"),
                idioma,
            )
        except Exception:
            return correspondencia.group(0)

    def substituir_porcentagem(correspondencia: re.Match[str]) -> str:
        original = correspondencia.group("valor")
        valor = _numero_para_palavras(original, idioma)
        if valor == original:
            return correspondencia.group(0)
        return f"{valor} {_POR_CENTO[idioma.chave]}"

    def substituir_intervalo(correspondencia: re.Match[str]) -> str:
        original_inicio = correspondencia.group("inicio")
        original_fim = correspondencia.group("fim")
        inicio = _numero_para_palavras(original_inicio, idioma)
        fim = _numero_para_palavras(original_fim, idioma)
        if inicio == original_inicio or fim == original_fim:
            return correspondencia.group(0)
        conector = _CONECTOR_INTERVALO[idioma.chave]
        return f"{inicio} {conector} {fim}"

    def substituir_numero(correspondencia: re.Match[str]) -> str:
        return _numero_para_palavras(
            correspondencia.group("numero"), idioma
        )

    texto = _RE_MOEDA.sub(substituir_moeda, texto)
    texto = _RE_PORCENTAGEM.sub(substituir_porcentagem, texto)
    texto = _RE_INTERVALO.sub(substituir_intervalo, texto)
    texto = _RE_NUMERO.sub(substituir_numero, texto)

    return _normalizar_espacos(texto)


# Nome alternativo usado pela camada de fila e pelos testes.
normalizar_texto = normalizar
