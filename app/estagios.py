"""Estágios emitidos enquanto um arquivo é convertido.

O núcleo emite o estágio atual para que a camada de interface possa mostrar
mensagens claras durante esperas longas, como o carregamento do modelo Kokoro.
"""

from __future__ import annotations

from collections.abc import Callable
from enum import Enum


class EstagioConversao(str, Enum):
    """Etapas visíveis do processamento de um arquivo."""

    CARREGANDO_MODELO = "carregando modelo"
    LENDO = "lendo"
    SINTETIZANDO = "sintetizando"
    GRAVANDO = "gravando"

    def __str__(self) -> str:
        return self.value


CallbackEstagio = Callable[[EstagioConversao], None]
