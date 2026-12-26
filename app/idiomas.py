"""Idiomas suportados, códigos do Kokoro e vozes disponíveis."""

from __future__ import annotations

from dataclasses import dataclass
from types import MappingProxyType
from typing import Mapping

from .erros import ErroIdioma, ErroVoz


@dataclass(frozen=True, slots=True)
class Idioma:
    """Configuração imutável de um idioma suportado.

    ``lang_code`` é a inicial usada pelo Kokoro (``p``, ``a`` ou ``e``);
    ``num2words`` é o código aceito pelo pacote ``num2words``.
    """

    chave: str
    rotulo: str
    lang_code: str
    num2words: str
    vozes: tuple[str, ...]
    voz_padrao: str


IDIOMAS: Mapping[str, Idioma] = MappingProxyType(
    {
        "pt-br": Idioma(
            chave="pt-br",
            rotulo="Português (Brasil)",
            lang_code="p",
            num2words="pt_BR",
            vozes=("pf_dora", "pm_alex", "pm_santa"),
            voz_padrao="pf_dora",
        ),
        "en": Idioma(
            chave="en",
            rotulo="Inglês (Estados Unidos)",
            lang_code="a",
            num2words="en",
            vozes=("af_heart", "af_bella", "am_onyx"),
            voz_padrao="af_heart",
        ),
        "es": Idioma(
            chave="es",
            rotulo="Espanhol",
            lang_code="e",
            num2words="es",
            vozes=("ef_dora", "em_alex", "em_santa"),
            voz_padrao="ef_dora",
        ),
    }
)

# Formas aceitas na CLI/TUI e em variáveis de ambiente. A normalização é
# feita com ``strip().casefold()`` antes da consulta.
_ALIASES: Mapping[str, str] = MappingProxyType(
    {
        "pt-br": "pt-br",
        "pt_br": "pt-br",
        "ptbr": "pt-br",
        "pt": "pt-br",
        "p": "pt-br",
        "portugues": "pt-br",
        "português": "pt-br",
        "en": "en",
        "en-us": "en",
        "en_us": "en",
        "enus": "en",
        "a": "en",
        "ingles": "en",
        "inglês": "en",
        "es": "es",
        "es-es": "es",
        "es_es": "es",
        "eses": "es",
        "e": "es",
        "espanhol": "es",
    }
)


def idiomas_disponiveis() -> tuple[Idioma, ...]:
    """Retorna os idiomas na ordem estável de exibição."""

    return tuple(IDIOMAS.values())


def obter_idioma(valor: str | Idioma) -> Idioma:
    """Resolve uma chave, alias ou instância para um :class:`Idioma`.

    Levanta :class:`ErroIdioma` quando o valor não é reconhecido.
    """

    if isinstance(valor, Idioma):
        return valor

    if not isinstance(valor, str):
        raise ErroIdioma(f"Idioma inválido: {valor!r}.")

    normalizado = valor.strip().casefold()
    chave = _ALIASES.get(normalizado)
    if chave is None:
        validos = ", ".join(IDIOMAS)
        raise ErroIdioma(
            f"Idioma não suportado: {valor!r}. "
            f"Use um destes valores: {validos}."
        )

    return IDIOMAS[chave]


_GENERO_POR_CODIGO: Mapping[str, str] = MappingProxyType(
    {
        "f": "Feminina",
        "m": "Masculina",
    }
)


def genero_voz(voz: str) -> str:
    """Identifica o gênero pelo segundo caractere do código Kokoro."""

    if isinstance(voz, str) and len(voz.strip()) >= 2:
        codigo = voz.strip().casefold()
        genero = _GENERO_POR_CODIGO.get(codigo[1])
        if genero is not None:
            return genero
    return "Voz"


def rotulo_voz(voz: str, *, padrao: bool = False) -> str:
    """Monta um rótulo legível com gênero e código da voz."""

    rotulo = f"{genero_voz(voz)} — {voz}"
    if padrao:
        rotulo = f"{rotulo} (padrão)"
    return rotulo


def validar_voz(idioma: str | Idioma, voz: str | None = None) -> str:
    """Valida a voz e devolve seu nome canônico.

    Quando ``voz`` é ``None``, usa a voz padrão do idioma. Uma voz de outro
    idioma ou um nome desconhecido gera :class:`ErroVoz`.
    """

    idioma = obter_idioma(idioma)

    if voz is None:
        return idioma.voz_padrao

    if not isinstance(voz, str) or not voz.strip():
        raise ErroVoz(f"Voz inválida: {voz!r}.")

    voz_normalizada = voz.strip()
    if voz_normalizada not in idioma.vozes:
        disponiveis = ", ".join(idioma.vozes)
        raise ErroVoz(
            f"A voz {voz_normalizada!r} não está disponível para "
            f"{idioma.rotulo}. Vozes disponíveis: {disponiveis}."
        )

    return voz_normalizada


def vozes_do_idioma(idioma: str | Idioma) -> tuple[str, ...]:
    """Atalho para obter a tupla de vozes de um idioma."""

    return obter_idioma(idioma).vozes
