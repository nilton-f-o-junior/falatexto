"""Sanitizador estrutural de Markdown, HTML e CSS.

A limpeza é dividida em duas responsabilidades:

- :func:`limpar_markdown` remove a estrutura do documento e preserva o texto
  falado, inclusive o conteúdo de código inline;
- :func:`remover_simbolos` aplica a lista final de símbolos configuráveis.

A ordem do pipeline é importante: a limpeza estrutural acontece antes da
normalização (Etapa 4) e a remoção final de símbolos acontece depois dela.
Por isso, :func:`limpar_markdown` não remove ``%``, moedas, ordinais nem
hífens de intervalo.
"""

from __future__ import annotations

import html
import re
from collections.abc import Iterable
from pathlib import Path

from .configuracao import carregar_simbolos
from .erros import ErroEntrada

# ---------------------------------------------------------------------------
# Expressões regulares de estrutura
# ---------------------------------------------------------------------------

_RE_BOM = re.compile(r"^\ufeff")
_RE_FRONT_MATTER_YAML = re.compile(
    r"\A---[ \t]*\n(?:.*?\n)?(?:---|\.\.\.)[ \t]*(?:\n|\Z)",
    re.S,
)
_RE_FRONT_MATTER_TOML = re.compile(
    r"\A\+\+\+[ \t]*\n(?:.*?\n)?\+\+\+[ \t]*(?:\n|\Z)",
    re.S,
)

_RE_BLOCO_CODIGO = re.compile(
    r"^[ \t]{0,3}(?P<cerca>`{3,}|~{3,})[^\n]*\n"
    r".*?"
    r"^[ \t]{0,3}(?P=cerca)[ \t]*(?:\n|\Z)",
    re.M | re.S,
)
_RE_BLOCO_CODIGO_ABERTO = re.compile(
    r"^[ \t]{0,3}(?P<cerca>`{3,}|~{3,})[^\n]*(?:\n.*)?\Z",
    re.M | re.S,
)

_RE_CODIGO_INLINE = re.compile(r"(?<!`)(`+)(?!`)(.+?)(?<!`)\1(?!`)", re.S)
_RE_ESCAPE_MARKDOWN = re.compile(r"\\([\\`*{}\[\]()#$%&<>+\-.!_>~|])")

_RE_COMENTARIO_HTML = re.compile(
    r"^[ \t]*<!--.*?-->[ \t]*(?:\n|\Z)|<!--.*?-->",
    re.M | re.S,
)
_RE_SCRIPT = re.compile(
    r"^[ \t]*<script\b[^>]*>.*?</script\s*>[ \t]*(?:\n|\Z)"
    r"|<script\b[^>]*>.*?</script\s*>",
    re.I | re.M | re.S,
)
_RE_ESTILO = re.compile(
    r"^[ \t]*<style\b[^>]*>.*?</style\s*>[ \t]*(?:\n|\Z)"
    r"|<style\b[^>]*>.*?</style\s*>",
    re.I | re.M | re.S,
)
_RE_NOSCRIPT = re.compile(
    r"^[ \t]*<noscript\b[^>]*>.*?</noscript\s*>[ \t]*(?:\n|\Z)"
    r"|<noscript\b[^>]*>.*?</noscript\s*>",
    re.I | re.M | re.S,
)
_RE_BR = re.compile(r"<br\b[^>]*>[ \t]*(?:\n|\Z)", re.I)
_RE_PROCESSAMENTO = re.compile(r"<\?.*?\?>", re.S)
_RE_DECLARACAO_HTML = re.compile(r"<![^>]*>", re.S)
_RE_TAG_BLOCO = re.compile(
    r"<(?P<fechamento>/)?(?P<nome>address|article|aside|blockquote|br|dd|"
    r"div|dl|dt|fieldset|figcaption|figure|footer|form|h[1-6]|header|hr|"
    r"li|main|nav|ol|p|pre|section|table|tbody|td|tfoot|th|thead|tr|ul)"
    r"\b[^>]*>",
    re.I,
)
_RE_TAG_HTML = re.compile(r"</?[A-Za-z][^>]*>", re.S)

_RE_TITULO_SETEXT = re.compile(
    r"(?m)^[ \t]{0,3}(\S[^\n]*?)[ \t]*\n[ \t]{0,3}(?:=+|-+)[ \t]*$"
)
_RE_TITULO_ATX = re.compile(
    r"(?m)^[ \t]{0,3}#{1,6}[ \t]+(.*?)[ \t]*#*[ \t]*$"
)
_RE_TITULO_ATX_VAZIO = re.compile(r"(?m)^[ \t]{0,3}#{1,6}[ \t]*$")

_RE_CITACAO = re.compile(r"(?m)^[ \t]{0,3}(?:>[ \t]?)+")
_RE_LINHA_HORIZONTAL = re.compile(
    r"(?m)^[ \t]{0,3}(?:(?:\*[ \t]*){3,}|(?:-[ \t]*){3,}|(?:_[ \t]*){3,})$"
)
_RE_MARCADOR_LISTA = re.compile(
    r"(?m)^[ \t]*(?:[-+*]|\d{1,9}[.)])[ \t]+"
)
_RE_TAREFA = re.compile(r"(?m)^[ \t]*\[[ xX]\][ \t]+")

_RE_CELULA_SEPARADOR = re.compile(r":?-{3,}:?")

_DESTINO_LINK = r"(?:[^()\n]|\([^()\n]*\))*"
_RE_IMAGEM_INLINE = re.compile(
    r"!\[[^\]\n]*\]\(" + _DESTINO_LINK + r"\)"
)
_RE_IMAGEM_REFERENCIA = re.compile(r"!\[[^\]\n]*\]\[[^\]\n]*\]")
_RE_IMAGEM_CURTA = re.compile(r"!\[[^\]\n]*\]")
_RE_DEFINICAO_LINK = re.compile(
    r"(?m)^[ \t]{0,3}\[[^\]]+\]:[ \t]*\S+.*(?:\n|\Z)"
)
_RE_DEFINICAO_NOTA = re.compile(r"(?m)^[ \t]{0,3}\[\^[^\]]+\]:[ \t]*")
_RE_REFERENCIA_NOTA = re.compile(r"\[\^[^\]]+\]")
_RE_LINK_INLINE = re.compile(
    r"\[([^\]\n]+)\]\(" + _DESTINO_LINK + r"\)"
)
_RE_LINK_REFERENCIA = re.compile(r"\[([^\]\n]+)\]\[[^\]\n]*\]")
_RE_LINK_CURTO = re.compile(r"\[([^\]\n]+)\]")

_RE_URL = re.compile(r"(?i)\b(?:https?://|www\.)[^\s<>\"']+")
_RE_PAR_VAZIO = re.compile(r"\(\s*\)|\[\s*\]")
_PONTUACAO_FINAL_URL = ".,;:!?)]}"

_RE_FORTE_ITALICO_ASTERISCO = re.compile(
    r"(?<!\w)\*\*\*(?=\S)(.+?)(?<=\S)\*\*\*(?!\w)", re.S
)
_RE_FORTE_ITALICO_UNDERSCORE = re.compile(
    r"(?<!\w)___(?=\S)(.+?)(?<=\S)___(?!\w)", re.S
)
_RE_FORTE_ASTERISCO = re.compile(
    r"(?<!\w)\*\*(?=\S)(.+?)(?<=\S)\*\*(?!\w)", re.S
)
_RE_FORTE_UNDERSCORE = re.compile(
    r"(?<!\w)__(?=\S)(.+?)(?<=\S)__(?!\w)", re.S
)
_RE_TACHADO = re.compile(
    r"(?<!\w)~~(?=\S)(.+?)(?<=\S)~~(?!\w)", re.S
)
_RE_ITALICO_ASTERISCO = re.compile(
    r"(?<!\w)\*(?=\S)(.+?)(?<=\S)\*(?!\w)", re.S
)
_RE_ITALICO_UNDERSCORE = re.compile(
    r"(?<!\w)_(?=\S)(.+?)(?<=\S)_(?!\w)", re.S
)

_RE_INVISIVEIS = re.compile(r"[\u200b-\u200f\u202a-\u202e\u2060\ufeff]")
_RE_CONTROLES = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
_RE_ESPACOS_UNICODE = re.compile(r"[\u2000-\u200a\u202f\u205f\u3000]")

_RE_EMOJI_TECLA = re.compile(r"[0-9#*]\ufe0f?\u20e3")
_RE_EMOJI = re.compile(
    "["
    "\U0001f000-\U0001faff"
    "\u2190-\u21ff"
    "\u2300-\u23ff"
    "\u25a0-\u27bf"
    "\u2934-\u2935"
    "\u2b00-\u2bff"
    "\u3030\u303d\u3297\u3299"
    "\ufe0e\ufe0f\u200d\u20e3"
    "\U000e0020-\U000e007f"
    "]"
)

_RE_HIFEN_SOLTO = re.compile(r"(?<!\w)-|-(?!\w)")
_RE_UNDERSCORE_SOLTO = re.compile(r"__+|(?<!\w)_|_(?!\w)")
_RE_APOSTROFO_SOLTO = re.compile(r"(?<!\w)['’]|['’](?!\w)")


def _validar_texto(texto: object) -> str:
    if not isinstance(texto, str):
        raise ErroEntrada("O texto de entrada deve ser uma string.")
    return texto


def _normalizar_entrada(texto: str) -> str:
    texto = texto.replace("\r\n", "\n").replace("\r", "\n")
    return _RE_BOM.sub("", texto)


def _remover_front_matter(texto: str) -> str:
    for padrao in (_RE_FRONT_MATTER_YAML, _RE_FRONT_MATTER_TOML):
        correspondencia = padrao.match(texto)
        if correspondencia:
            return texto[correspondencia.end() :]
    return texto


def _remover_blocos_de_codigo(texto: str) -> str:
    texto = _RE_BLOCO_CODIGO.sub("", texto)
    return _RE_BLOCO_CODIGO_ABERTO.sub("", texto)


def _marcador_livre(texto: str) -> str:
    for codigo in range(0xE000, 0xF8FF + 1):
        marcador = chr(codigo)
        if marcador not in texto:
            return marcador
    raise ErroEntrada("Não foi possível reservar um marcador interno.")


def _proteger_codigo_inline(
    texto: str, marcador: str
) -> tuple[str, list[str]]:
    trechos: list[str] = []

    def substituir(correspondencia: re.Match[str]) -> str:
        conteudo = correspondencia.group(2)
        if (
            conteudo.startswith(" ")
            and conteudo.endswith(" ")
            and conteudo.strip(" ")
        ):
            conteudo = conteudo[1:-1]
        indice = len(trechos)
        trechos.append(conteudo)
        return f"{marcador}c{indice}{marcador}"

    return _RE_CODIGO_INLINE.sub(substituir, texto), trechos


def _proteger_escapes(texto: str, marcador: str) -> tuple[str, list[str]]:
    caracteres: list[str] = []

    def substituir(correspondencia: re.Match[str]) -> str:
        indice = len(caracteres)
        caracteres.append(correspondencia.group(1))
        return f"{marcador}e{indice}{marcador}"

    return _RE_ESCAPE_MARKDOWN.sub(substituir, texto), caracteres


def _restaurar_protecoes(
    texto: str,
    marcador: str,
    codigos: list[str],
    escapes: list[str],
) -> str:
    for indice, conteudo in enumerate(codigos):
        texto = texto.replace(f"{marcador}c{indice}{marcador}", conteudo)
    for indice, caractere in enumerate(escapes):
        texto = texto.replace(f"{marcador}e{indice}{marcador}", caractere)
    return texto


def _substituir_tag_bloco(correspondencia: re.Match[str]) -> str:
    fechamento = correspondencia.group("fechamento")
    nome = correspondencia.group("nome").lower()

    if fechamento or nome in {"br", "hr"}:
        return "\n"
    return ""


def _limpar_html(texto: str) -> str:
    texto = _RE_COMENTARIO_HTML.sub("", texto)
    texto = _RE_SCRIPT.sub("", texto)
    texto = _RE_ESTILO.sub("", texto)
    texto = _RE_NOSCRIPT.sub("", texto)
    texto = _RE_PROCESSAMENTO.sub("", texto)
    texto = _RE_DECLARACAO_HTML.sub("", texto)
    texto = _RE_BR.sub("\n", texto)
    texto = _RE_TAG_BLOCO.sub(_substituir_tag_bloco, texto)
    texto = _RE_TAG_HTML.sub("", texto)
    return texto


def _formatar_titulo(texto: str) -> str:
    texto = texto.strip()
    if not texto:
        return ""
    if not re.search(r"[.!?…:;]$", texto):
        texto += "."
    return texto


def _limpar_titulos(texto: str) -> str:
    texto = _RE_TITULO_SETEXT.sub(
        lambda correspondencia: _formatar_titulo(correspondencia.group(1)),
        texto,
    )
    texto = _RE_TITULO_ATX_VAZIO.sub("", texto)
    return _RE_TITULO_ATX.sub(
        lambda correspondencia: _formatar_titulo(correspondencia.group(1)),
        texto,
    )


def _limpar_listas(texto: str) -> str:
    texto = _RE_MARCADOR_LISTA.sub("", texto)
    return _RE_TAREFA.sub("", texto)


def _e_separador_tabela(linha: str) -> bool:
    limpa = linha.strip()
    if "|" not in limpa:
        return False

    celulas = [
        celula.strip()
        for celula in limpa.strip("|").split("|")
        if celula.strip()
    ]
    return bool(celulas) and all(
        _RE_CELULA_SEPARADOR.fullmatch(celula) for celula in celulas
    )


def _remover_tabelas(texto: str) -> str:
    linhas = texto.split("\n")
    resultado: list[str] = []
    indice = 0

    while indice < len(linhas):
        tem_cabecalho = "|" in linhas[indice]
        tem_separador = (
            indice + 1 < len(linhas)
            and _e_separador_tabela(linhas[indice + 1])
        )

        if tem_cabecalho and tem_separador:
            indice += 2
            while (
                indice < len(linhas)
                and linhas[indice].strip()
                and "|" in linhas[indice]
            ):
                indice += 1
            continue

        resultado.append(linhas[indice])
        indice += 1

    return "\n".join(resultado)


def _limpar_links_e_notas(texto: str) -> str:
    texto = _RE_IMAGEM_INLINE.sub("", texto)
    texto = _RE_IMAGEM_REFERENCIA.sub("", texto)
    texto = _RE_IMAGEM_CURTA.sub("", texto)

    texto = _RE_DEFINICAO_NOTA.sub("", texto)
    texto = _RE_DEFINICAO_LINK.sub("", texto)
    texto = _RE_REFERENCIA_NOTA.sub("", texto)

    texto = _RE_LINK_INLINE.sub(r"\1", texto)
    texto = _RE_LINK_REFERENCIA.sub(r"\1", texto)
    return _RE_LINK_CURTO.sub(r"\1", texto)


def _remover_urls(texto: str) -> str:
    def substituir(correspondencia: re.Match[str]) -> str:
        restante = correspondencia.group(0)
        sufixo = ""

        while restante and restante[-1] in _PONTUACAO_FINAL_URL:
            sufixo = restante[-1] + sufixo
            restante = restante[:-1]

        return sufixo

    texto = _RE_URL.sub(substituir, texto)
    return _RE_PAR_VAZIO.sub("", texto)


def _limpar_enfase(texto: str) -> str:
    texto = _RE_FORTE_ITALICO_ASTERISCO.sub(r"\1", texto)
    texto = _RE_FORTE_ITALICO_UNDERSCORE.sub(r"\1", texto)
    texto = _RE_FORTE_ASTERISCO.sub(r"\1", texto)
    texto = _RE_FORTE_UNDERSCORE.sub(r"\1", texto)
    texto = _RE_TACHADO.sub(r"\1", texto)
    texto = _RE_ITALICO_ASTERISCO.sub(r"\1", texto)
    return _RE_ITALICO_UNDERSCORE.sub(r"\1", texto)


def _remover_emojis(texto: str) -> str:
    texto = _RE_EMOJI_TECLA.sub(" ", texto)
    return _RE_EMOJI.sub(" ", texto)


def _limpar_contexto_final(texto: str) -> str:
    texto = _RE_HIFEN_SOLTO.sub(" ", texto)
    texto = _RE_UNDERSCORE_SOLTO.sub(" ", texto)
    return _RE_APOSTROFO_SOLTO.sub(" ", texto)


def _normalizar_espacos(texto: str) -> str:
    texto = _RE_INVISIVEIS.sub("", texto)
    texto = _RE_CONTROLES.sub("", texto)
    texto = _RE_ESPACOS_UNICODE.sub(" ", texto)
    texto = texto.replace("\u00a0", " ").replace("\t", " ")
    texto = re.sub(r"[ \f\v]+", " ", texto)
    texto = re.sub(r" +([,.;:!?…])", r"\1", texto)
    texto = re.sub(r" *\n *", "\n", texto)
    texto = re.sub(r"\n{3,}", "\n\n", texto)
    return texto.strip()


def limpar_markdown(texto: str) -> str:
    """Remove a estrutura de Markdown/HTML/CSS e devolve o texto falado.

    O conteúdo de código inline permanece como texto e apenas as crases são
    removidas. Blocos de código, imagens, tabelas, URLs soltas, emojis,
    comentários HTML e conteúdo de ``<script>``/``<style>`` são descartados.
    """

    texto = _normalizar_entrada(_validar_texto(texto))
    texto = _remover_front_matter(texto)
    texto = _remover_blocos_de_codigo(texto)

    marcador = _marcador_livre(texto)
    texto, codigos = _proteger_codigo_inline(texto, marcador)
    texto, escapes = _proteger_escapes(texto, marcador)

    texto = _limpar_html(texto)
    texto = _limpar_titulos(texto)
    texto = _RE_CITACAO.sub("", texto)
    texto = _RE_LINHA_HORIZONTAL.sub("", texto)
    texto = _limpar_listas(texto)
    texto = _remover_tabelas(texto)
    texto = _limpar_links_e_notas(texto)
    texto = _remover_urls(texto)
    texto = _limpar_enfase(texto)
    texto = html.unescape(texto)
    texto = _restaurar_protecoes(texto, marcador, codigos, escapes)
    texto = _remover_emojis(texto)
    return _normalizar_espacos(texto)


def remover_simbolos(texto: str, simbolos: Iterable[str]) -> str:
    """Remove os símbolos configurados substituindo-os por espaço.

    A função deve ser chamada depois da normalização, pois símbolos como
    moedas, porcentagens e ordinais já terão sido convertidos em palavras.
    Hífen, sublinhado e apóstrofo são tratados com contexto para preservar
    intervalos, nomes internos e contrações.
    """

    texto = _validar_texto(texto)
    if isinstance(simbolos, str):
        raise ErroEntrada("A lista de símbolos deve ser uma coleção de strings.")

    lista = sorted(
        {
            simbolo
            for simbolo in simbolos
            if isinstance(simbolo, str) and simbolo
        },
        key=lambda simbolo: (-len(simbolo), simbolo),
    )

    for simbolo in lista:
        texto = texto.replace(simbolo, " ")

    texto = _remover_emojis(texto)
    texto = _limpar_contexto_final(texto)
    return _normalizar_espacos(texto)


def limpar_simbolos(
    texto: str,
    simbolos: Iterable[str] | None = None,
    diretorio_config: str | Path | None = None,
) -> str:
    """Aplica a limpeza final usando a lista padrão ou uma lista fornecida."""

    if simbolos is None:
        simbolos = carregar_simbolos(diretorio_config)
    return remover_simbolos(texto, simbolos)


# Aliases curtos para uso na CLI/TUI.
limpar = limpar_markdown
sanitizar = limpar_markdown
