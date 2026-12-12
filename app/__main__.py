"""Permite executar a aplicação com ``python -m app``."""

from __future__ import annotations

from .cli import main

if __name__ == "__main__":
    raise SystemExit(main())
