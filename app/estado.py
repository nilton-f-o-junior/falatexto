"""Persistência leve de preferências da TUI entre execuções."""

from __future__ import annotations

import json
import os
from pathlib import Path

NOME_ARQUIVO_ESTADO = "estado.json"


def diretorio_estado() -> Path:
    """Diretório de estado, respeitando ``ESTADO_DIR`` ou o cache."""

    valor = os.environ.get("ESTADO_DIR")
    if valor:
        return Path(valor).expanduser()
    cache = os.environ.get("XDG_CACHE_HOME")
    base = Path(cache).expanduser() if cache else Path.home() / ".cache"
    return base / "falatexto"


def caminho_estado() -> Path:
    """Caminho do arquivo JSON de estado da TUI."""

    return diretorio_estado() / NOME_ARQUIVO_ESTADO


def _ler_dados() -> dict[str, object]:
    caminho = caminho_estado()
    try:
        texto = caminho.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return {}

    try:
        dados = json.loads(texto)
    except json.JSONDecodeError:
        return {}

    if not isinstance(dados, dict):
        return {}
    return dados


def ler_ultimo_diretorio_usado() -> Path | None:
    """Lê o último diretório de entrada usado em uma conversão da TUI."""

    valor = _ler_dados().get("ultimo_diretorio_usado")
    if not isinstance(valor, str) or not valor.strip():
        return None
    return Path(valor)


def registrar_diretorio_usado(diretorio: str | Path) -> None:
    """Salva o diretório de entrada usado, sem interromper em caso de erro."""

    caminho = caminho_estado()
    temporario = caminho.with_name(caminho.name + ".tmp")
    dados = _ler_dados()
    dados["ultimo_diretorio_usado"] = str(
        Path(diretorio).expanduser().resolve()
    )

    try:
        caminho.parent.mkdir(parents=True, exist_ok=True)
        temporario.write_text(
            json.dumps(dados, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        os.replace(temporario, caminho)
    except OSError:
        # A persistência é opcional e nunca deve impedir a conversão.
        try:
            temporario.unlink(missing_ok=True)
        except OSError:
            pass
