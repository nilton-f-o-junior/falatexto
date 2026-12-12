"""Caminhos de entrada e saída, listagem e geração do nome do MP3."""

from __future__ import annotations

import os
from pathlib import Path

from .erros import (
    ErroArquivoNaoEncontrado,
    ErroCaminhoInvalido,
    ErroExtensaoInvalida,
    ErroSaida,
)

EXTENSAO_MARKDOWN = ".md"
EXTENSAO_MP3 = ".mp3"

DIRETORIOS_IGNORADOS_PADRAO = ("audios_gerados",)


def diretorio_entrada_padrao() -> Path:
    """Diretório de entrada padrão, respeitando ``INPUT_DIR``."""

    valor = os.environ.get("INPUT_DIR") or "/app/input"
    return Path(valor).expanduser()


def diretorio_saida_padrao() -> Path:
    """Diretório de saída padrão, respeitando ``OUTPUT_DIR``."""

    valor = os.environ.get("OUTPUT_DIR") or "/app/output"
    return Path(valor).expanduser()


def e_arquivo_markdown(caminho: str | Path) -> bool:
    """Retorna ``True`` para nomes com extensão ``.md``, sem diferenciar caixa."""

    return Path(caminho).suffix.casefold() == EXTENSAO_MARKDOWN


def nome_saida_mp3(entrada: str | Path) -> str:
    """Gera o nome plano do MP3 a partir do nome do Markdown.

    Subdiretórios não são reproduzidos na saída: ``a/b/texto.md`` gera
    ``texto.mp3``.
    """

    arquivo = Path(entrada)
    if not e_arquivo_markdown(arquivo):
        raise ErroExtensaoInvalida(
            f"O arquivo de entrada deve ter a extensão .md: {arquivo}."
        )

    nome_base = arquivo.stem
    if not nome_base:
        raise ErroCaminhoInvalido(
            f"Não foi possível obter o nome de saída de: {arquivo}."
        )

    return f"{nome_base}{EXTENSAO_MP3}"


# Nome alternativo curto para uso em camadas superiores.
gerar_nome_saida = nome_saida_mp3


def caminho_saida_mp3(
    entrada: str | Path,
    diretorio_saida: str | Path | None = None,
) -> Path:
    """Monta o caminho plano do MP3 no diretório de saída (sem criar pasta)."""

    base = (
        Path(diretorio_saida).expanduser()
        if diretorio_saida is not None
        else diretorio_saida_padrao()
    )
    return base / nome_saida_mp3(entrada)


def garantir_diretorio_saida(diretorio: str | Path) -> Path:
    """Cria o diretório de saída, se necessário, e o devolve resolvido."""

    caminho = Path(diretorio).expanduser()
    try:
        caminho.mkdir(parents=True, exist_ok=True)
        if not caminho.is_dir():
            raise ErroSaida(
                f"O caminho de saída não é um diretório: {caminho}."
            )
        return caminho.resolve()
    except ErroSaida:
        raise
    except OSError as exc:
        raise ErroSaida(
            f"Não foi possível preparar o diretório de saída: "
            f"{caminho} ({exc})."
        ) from exc


def _resolver_raiz_entrada(raiz: str | Path) -> Path:
    caminho = Path(raiz).expanduser()
    try:
        if not caminho.is_dir():
            raise ErroCaminhoInvalido(
                f"O diretório de entrada não existe ou não é um diretório: "
                f"{caminho}."
            )
        return caminho.resolve()
    except ErroCaminhoInvalido:
        raise
    except OSError as exc:
        raise ErroCaminhoInvalido(
            f"Não foi possível acessar o diretório de entrada: "
            f"{caminho} ({exc})."
        ) from exc


def resolver_caminho_entrada(
    relativo: str | Path,
    raiz: str | Path | None = None,
) -> Path:
    """Resolve e valida um arquivo informado em relação à raiz de entrada.

    Rejeita caminhos absolutos, segmentos ``..`` e links simbólicos que
    escapem da raiz. O arquivo precisa existir e ter extensão ``.md``.
    """

    if not isinstance(relativo, (str, Path)):
        raise ErroCaminhoInvalido(f"Caminho de entrada inválido: {relativo!r}.")

    relativo = Path(relativo)
    if not relativo.parts:
        raise ErroCaminhoInvalido("O caminho de entrada não pode ficar vazio.")

    if relativo.is_absolute():
        raise ErroCaminhoInvalido(
            f"Informe um caminho relativo ao diretório de entrada: {relativo}."
        )

    if any(parte == ".." for parte in relativo.parts):
        raise ErroCaminhoInvalido(
            f"O caminho de entrada não pode conter '..': {relativo}."
        )

    base = _resolver_raiz_entrada(
        raiz if raiz is not None else diretorio_entrada_padrao()
    )

    try:
        destino = (base / relativo).resolve()
    except OSError as exc:
        raise ErroCaminhoInvalido(
            f"Não foi possível resolver o caminho de entrada: "
            f"{relativo} ({exc})."
        ) from exc

    if destino != base and base not in destino.parents:
        raise ErroCaminhoInvalido(
            f"O caminho de entrada escapa do diretório permitido: {relativo}."
        )

    if not destino.exists():
        raise ErroArquivoNaoEncontrado(
            f"Arquivo de entrada não encontrado: {relativo} "
            f"(em {base})."
        )

    if not destino.is_file():
        raise ErroCaminhoInvalido(
            f"O caminho de entrada não aponta para um arquivo: {relativo}."
        )

    if not e_arquivo_markdown(destino):
        raise ErroExtensaoInvalida(
            f"O arquivo de entrada deve ter a extensão .md: {relativo}."
        )

    return destino


def listar_markdown(
    raiz: str | Path | None = None,
    ignorar_diretorios: tuple[str, ...] = DIRETORIOS_IGNORADOS_PADRAO,
) -> list[Path]:
    """Lista arquivos ``.md`` recursivamente, como caminhos relativos.

    Diretórios e arquivos ocultos são ignorados, assim como os nomes em
    ``ignorar_diretorios`` (por padrão, ``audios_gerados``). A ordem é
    estável e não diferencia maiúsculas de minúsculas.
    """

    base = _resolver_raiz_entrada(
        raiz if raiz is not None else diretorio_entrada_padrao()
    )
    ignorados = set(ignorar_diretorios)
    encontrados: list[Path] = []

    for atual, diretorios, arquivos in os.walk(base, followlinks=False):
        diretorios[:] = sorted(
            nome
            for nome in diretorios
            if not nome.startswith(".") and nome not in ignorados
        )

        for nome in sorted(arquivos):
            if nome.startswith("."):
                continue
            if not e_arquivo_markdown(nome):
                continue

            absoluto = Path(atual) / nome
            encontrados.append(absoluto.relative_to(base))

    encontrados.sort(key=lambda caminho: caminho.as_posix().casefold())
    return encontrados
