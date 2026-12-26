"""Síntese de voz com Kokoro e montagem dos trechos em um único áudio.

O import do Kokoro é feito apenas quando o pipeline é realmente necessário.
Assim, os testes e as demais camadas podem usar o módulo sem baixar pesos nem
carregar o modelo. A instância do pipeline é criada uma única vez por
:class:`Sintetizador` e reutilizada nas chamadas seguintes.
"""

from __future__ import annotations

import logging
import warnings
from collections.abc import Callable, Iterable, Iterator
from contextlib import contextmanager
from typing import Any

import numpy as np

from .audio import concatenar_audios, converter_audio, silencio
from .chunking import (
    LIMITE_CARACTERES_TRECHO,
    Trecho,
    dividir_em_trechos,
)
from .configuracao import Configuracao, Pausas, validar_velocidade
from .erros import (
    ErroAplicacao,
    ErroAudio,
    ErroEntrada,
    ErroNenhumAudio,
    ErroSintese,
    ErroTextoVazio,
)
from .estagios import CallbackEstagio, EstagioConversao
from .idiomas import Idioma, obter_idioma, validar_voz

FabricaPipeline = Callable[[Idioma], Any]
ProgressoTrecho = Callable[[int, int], None]

KOKORO_REPO_ID = "hexgrad/Kokoro-82M"
_LOGGER_AVISOS_HF = "huggingface_hub.utils._http"
_AVISO_HF_SEM_TOKEN = "unauthenticated requests to the HF Hub"


class _FiltroAvisoHuggingFace(logging.Filter):
    """Oculta apenas o aviso de requisições anônimas ao Hugging Face Hub."""

    def filter(self, record: logging.LogRecord) -> bool:
        return _AVISO_HF_SEM_TOKEN not in record.getMessage()


@contextmanager
def _silenciar_avisos_das_bibliotecas() -> Iterator[None]:
    """Silencia avisos conhecidos e inofensivos de inicialização do Kokoro."""

    logger_hf = logging.getLogger(_LOGGER_AVISOS_HF)
    filtro = _FiltroAvisoHuggingFace()
    logger_hf.addFilter(filtro)
    try:
        with warnings.catch_warnings():
            warnings.filterwarnings(
                "ignore",
                message=r"dropout option adds dropout",
                category=UserWarning,
            )
            warnings.filterwarnings(
                "ignore",
                message=r"`torch\.nn\.utils\.weight_norm` is deprecated",
                category=FutureWarning,
            )
            yield
    finally:
        logger_hf.removeFilter(filtro)


def _criar_pipeline_padrao(idioma: Idioma) -> Any:
    """Importa e cria o ``KPipeline`` somente no momento da síntese."""

    from kokoro import KPipeline

    with _silenciar_avisos_das_bibliotecas():
        return KPipeline(
            lang_code=idioma.lang_code,
            repo_id=KOKORO_REPO_ID,
            device="cpu",
        )


def _extrair_audio(resultado: object) -> object:
    """Aceita o ``Result`` atual do Kokoro e o antigo ``(gs, ps, audio)``."""

    if hasattr(resultado, "audio"):
        return resultado.audio  # type: ignore[union-attr]

    if isinstance(resultado, (tuple, list)):
        if not resultado:
            raise ErroSintese("O Kokoro retornou um resultado vazio.")
        return resultado[-1]

    return resultado


class Sintetizador:
    """Sintetizador Kokoro reutilizável para um idioma e uma voz."""

    def __init__(
        self,
        idioma: str | Idioma | Configuracao = "pt-br",
        voz: str | None = None,
        velocidade: float | int | str = 1.0,
        fabrica_pipeline: FabricaPipeline | None = None,
        ao_estagio: CallbackEstagio | None = None,
    ) -> None:
        pausas_configuradas: Pausas | None = None
        if isinstance(idioma, Configuracao):
            pausas_configuradas = idioma.pausas
            idioma = idioma.idioma

        self.idioma: Idioma = obter_idioma(idioma)
        self.voz: str = validar_voz(self.idioma, voz)
        self.velocidade: float = validar_velocidade(velocidade)
        self.pausas: Pausas | None = pausas_configuradas
        self._fabrica_pipeline: FabricaPipeline = (
            fabrica_pipeline or _criar_pipeline_padrao
        )
        self._pipeline: Any | None = None
        self._ao_estagio = ao_estagio

    def _notificar_estagio(self, estagio: EstagioConversao) -> None:
        if self._ao_estagio is not None:
            self._ao_estagio(estagio)

    def _obter_pipeline(self) -> Any:
        if self._pipeline is None:
            self._notificar_estagio(EstagioConversao.CARREGANDO_MODELO)
            try:
                self._pipeline = self._fabrica_pipeline(self.idioma)
            except ErroAplicacao:
                raise
            except Exception as exc:
                raise ErroSintese(
                    "Não foi possível iniciar o sintetizador Kokoro."
                ) from exc

        return self._pipeline

    def carregar_modelo(self) -> None:
        """Carrega o pipeline Kokoro agora, sem sintetizar áudio."""

        self._obter_pipeline()

    def sintetizar(self, texto: str) -> np.ndarray:
        """Sintetiza um trecho e retorna apenas as amostras de áudio."""

        if not isinstance(texto, str):
            raise ErroEntrada("O texto para síntese deve ser uma string.")

        texto = texto.strip()
        if not texto:
            raise ErroTextoVazio("O texto para síntese ficou vazio.")

        pipeline = self._obter_pipeline()
        partes: list[np.ndarray] = []

        try:
            saida = pipeline(
                texto,
                voice=self.voz,
                speed=self.velocidade,
            )
            for resultado in saida:
                audio = _extrair_audio(resultado)
                partes.append(converter_audio(audio))
        except ErroAplicacao:
            raise
        except Exception as exc:
            raise ErroSintese(
                f"Falha ao sintetizar o texto com o Kokoro: {exc}."
            ) from exc

        partes = [parte for parte in partes if parte.size]
        if not partes:
            raise ErroNenhumAudio("O Kokoro não gerou nenhuma amostra de áudio.")

        audio_final = np.concatenate(partes)
        if not np.all(np.isfinite(audio_final)):
            raise ErroAudio("O áudio sintetizado contém valores inválidos.")

        return audio_final

    def sintetizar_trechos(
        self,
        trechos: Iterable[Trecho],
        *,
        ao_progresso: ProgressoTrecho | None = None,
    ) -> np.ndarray:
        """Sintetiza uma sequência de trechos e insere as pausas indicadas.

        ``ao_progresso`` recebe ``(trechos_concluidos, total_trechos)`` depois
        de cada trecho sintetizado. A camada de CLI/TUI usa esse callback para
        atualizar a barra do arquivo atual; o núcleo continua sem depender de
        ``rich``.
        """

        if isinstance(trechos, (str, bytes)):
            raise ErroEntrada("Os trechos devem ser uma sequência de Trecho.")

        lista = list(trechos)
        if not lista:
            raise ErroTextoVazio("Nenhum trecho foi informado para síntese.")

        audios: list[np.ndarray] = []
        pausas: list[int] = []
        total = len(lista)

        for indice, trecho in enumerate(lista, start=1):
            if not isinstance(trecho, Trecho):
                raise ErroEntrada(
                    "Cada item da síntese deve ser uma instância de Trecho."
                )

            audios.append(self.sintetizar(trecho.texto))
            pausas.append(trecho.pausa_apos_ms)
            if ao_progresso is not None:
                ao_progresso(indice, total)

        return concatenar_audios(audios, pausas)

    def sintetizar_texto(
        self,
        texto: str,
        pausas: Pausas | None = None,
        max_caracteres: int = LIMITE_CARACTERES_TRECHO,
    ) -> np.ndarray:
        """Segmenta e sintetiza um texto completo com este sintetizador."""

        trechos = dividir_em_trechos(
            texto,
            pausas=pausas if pausas is not None else self.pausas,
            max_caracteres=max_caracteres,
        )
        if not trechos:
            raise ErroTextoVazio("Nenhum texto foi informado para síntese.")

        return self.sintetizar_trechos(trechos)

    def silencio(self, duracao_ms: int) -> np.ndarray:
        """Atalho para criar uma pausa de silêncio."""

        return silencio(duracao_ms)


def sintetizar_texto(
    texto: str,
    *,
    idioma: str | Idioma | Configuracao = "pt-br",
    voz: str | None = None,
    velocidade: float | int | str = 1.0,
    pausas: Pausas | None = None,
    max_caracteres: int = LIMITE_CARACTERES_TRECHO,
    fabrica_pipeline: FabricaPipeline | None = None,
) -> np.ndarray:
    """Atalho para sintetizar um texto criando um único :class:`Sintetizador`.

    Para processar vários arquivos com o mesmo idioma, prefira criar um
    :class:`Sintetizador` e reutilizá-lo, mantendo o pipeline do Kokoro
    carregado.
    """

    if isinstance(idioma, Configuracao):
        configuracao = idioma
        if pausas is None:
            pausas = configuracao.pausas
        idioma = configuracao.idioma

    sintetizador = Sintetizador(
        idioma=idioma,
        voz=voz,
        velocidade=velocidade,
        fabrica_pipeline=fabrica_pipeline,
    )
    return sintetizador.sintetizar_texto(
        texto,
        pausas=pausas,
        max_caracteres=max_caracteres,
    )


# Alias curto para camadas superiores.
TTS = Sintetizador
