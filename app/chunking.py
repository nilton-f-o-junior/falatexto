"""Segmentação do texto normalizado em trechos para síntese de voz.

O Kokoro não precisa receber o texto inteiro de uma vez. Este módulo divide o
conteúdo em trechos curtos, respeitando sentenças e parágrafos, e associa a
pausa que deve ser inserida depois de cada trecho:

- entre sentenças do mesmo parágrafo: pausa de sentença;
- entre parágrafos: pausa de parágrafo;
- no último trecho: nenhuma pausa adicional.

Sentenças maiores que o limite configurado são quebradas preferencialmente em
espaços, sem perder palavras. Uma palavra isolada maior que o limite é dividida
em partes para garantir o tamanho máximo.

A detecção de sentença exige que o texto seguinte comece com maiúscula, dígito
ou sinal de abertura. Isso evita que uma abreviação expandida como
``et cetera.`` quebre a frase quando a continuação é minúscula:
``"... et cetera. e outras frutas."`` permanece em um único trecho.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Iterable

from .configuracao import Pausas
from .erros import ErroConfiguracao, ErroEntrada

# O Kokoro trunca fonemas acima de 510 tokens e, para idiomas diferentes do
# inglês, já subdivide o texto em blocos de aproximadamente 400 caracteres.
# Usar 400 como limite mantém os blocos alinhados a esse comportamento e reduz
# o risco de truncamento também no inglês.
LIMITE_CARACTERES_TRECHO = 400

_RE_PARAGRAFO = re.compile(r"\n[ \t]*\n+")
_RE_ESPACOS = re.compile(r"\s+")
_RE_FIM_SENTENCA = re.compile(r"[.!?…]+[\"'”’)\]]*\s+")
_ABERTURAS = frozenset("\"'“”‘’([{—–-¿¡")


@dataclass(frozen=True, slots=True)
class Trecho:
    """Texto que será enviado ao sintetizador e a pausa posterior."""

    texto: str
    pausa_apos_ms: int = 0

    def __post_init__(self) -> None:
        if not isinstance(self.texto, str):
            raise ErroEntrada("O texto do trecho deve ser uma string.")

        texto = self.texto.strip()
        if not texto:
            raise ErroEntrada("O trecho de síntese não pode ficar vazio.")

        if type(self.pausa_apos_ms) is not int:
            raise ErroEntrada(
                "A pausa depois do trecho deve ser um número inteiro de "
                "milissegundos."
            )

        if self.pausa_apos_ms < 0:
            raise ErroEntrada("A pausa depois do trecho não pode ser negativa.")

        object.__setattr__(self, "texto", texto)


def _validar_limite(max_caracteres: object) -> int:
    if type(max_caracteres) is not int or max_caracteres <= 0:
        raise ErroEntrada(
            "O limite de caracteres por trecho deve ser um inteiro positivo."
        )
    return max_caracteres


def _normalizar_paragrafos(texto: str) -> list[str]:
    texto = texto.replace("\r\n", "\n").replace("\r", "\n")
    partes = _RE_PARAGRAFO.split(texto)
    paragrafos: list[str] = []

    for parte in partes:
        paragrafo = _RE_ESPACOS.sub(" ", parte).strip()
        if paragrafo:
            paragrafos.append(paragrafo)

    return paragrafos


def _inicia_nova_sentenca(resto: str) -> bool:
    """Verifica se o texto após a pontuação começa uma nova sentença."""

    for caractere in resto:
        if caractere in _ABERTURAS:
            continue
        return caractere.isupper() or caractere.isdigit()

    return False


def _dividir_sentencas(paragrafo: str) -> list[str]:
    sentencas: list[str] = []
    inicio = 0

    for correspondencia in _RE_FIM_SENTENCA.finditer(paragrafo):
        if not _inicia_nova_sentenca(paragrafo[correspondencia.end() :]):
            continue

        sentenca = paragrafo[inicio : correspondencia.end()].strip()
        if sentenca:
            sentencas.append(sentenca)
        inicio = correspondencia.end()

    resto = paragrafo[inicio:].strip()
    if resto:
        sentencas.append(resto)

    return sentencas


def _dividir_por_limite(texto: str, limite: int) -> list[str]:
    """Quebra um texto longo em partes de até ``limite`` caracteres."""

    if len(texto) <= limite:
        return [texto]

    partes: list[str] = []
    atual = ""

    for palavra in texto.split():
        if not atual:
            if len(palavra) <= limite:
                atual = palavra
                continue

            partes.extend(
                palavra[indice : indice + limite]
                for indice in range(0, len(palavra), limite)
            )
            continue

        if len(atual) + 1 + len(palavra) <= limite:
            atual = f"{atual} {palavra}"
            continue

        partes.append(atual)
        atual = palavra

    if atual:
        partes.append(atual)

    return [parte for parte in partes if parte]


def dividir_em_trechos(
    texto: str,
    pausas: Pausas | None = None,
    max_caracteres: int = LIMITE_CARACTERES_TRECHO,
) -> tuple[Trecho, ...]:
    """Divide o texto em trechos com as pausas de fala correspondentes.

    O texto é primeiro separado em parágrafos por linhas em branco. Cada
    parágrafo é dividido em sentenças por pontuação final (``.``, ``!``, ``?``
    ou ``…``). Sentenças longas são quebradas em espaços para respeitar
    ``max_caracteres``.
    """

    if not isinstance(texto, str):
        raise ErroEntrada("O texto para segmentação deve ser uma string.")

    if pausas is None:
        pausas = Pausas()
    elif not isinstance(pausas, Pausas):
        raise ErroConfiguracao("As pausas devem ser uma instância de Pausas.")

    limite = _validar_limite(max_caracteres)
    paragrafos = _normalizar_paragrafos(texto)
    if not paragrafos:
        return ()

    trechos: list[Trecho] = []
    ultimo_paragrafo = len(paragrafos) - 1

    for indice_paragrafo, paragrafo in enumerate(paragrafos):
        sentencas = _dividir_sentencas(paragrafo)
        ultima_sentenca = len(sentencas) - 1

        for indice_sentenca, sentenca in enumerate(sentencas):
            partes = _dividir_por_limite(sentenca, limite)
            ultima_parte = len(partes) - 1

            for indice_parte, parte in enumerate(partes):
                fecha_paragrafo = (
                    indice_sentenca == ultima_sentenca
                    and indice_parte == ultima_parte
                )

                if fecha_paragrafo:
                    pausa = (
                        0
                        if indice_paragrafo == ultimo_paragrafo
                        else pausas.pausa_paragrafo_ms
                    )
                else:
                    pausa = pausas.pausa_sentenca_ms

                trechos.append(Trecho(parte, pausa))

    return tuple(trechos)


def textos_dos_trechos(trechos: Iterable[Trecho]) -> tuple[str, ...]:
    """Atalho para inspecionar apenas os textos de uma sequência de trechos."""

    return tuple(trecho.texto for trecho in trechos)


# Nome alternativo usado pela camada de fila e pelos testes.
dividir_texto = dividir_em_trechos
