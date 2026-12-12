"""Conversão de amostras, pausas e gravação atômica do MP3 final.

O Kokoro produz amostras em 24 kHz. A gravação segue o formato definido para o
projeto: WAV temporário em mono, conversão para MP3 com ffmpeg em 128 kbps e
substituição atômica do arquivo de destino.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
from collections.abc import Callable, Sequence
from pathlib import Path

import numpy as np
import soundfile as sf

from .erros import ErroAudio, ErroConversao, ErroGravacao, ErroNenhumAudio

TAXA_AMOSTRAGEM = 24_000
CANAIS = 1
BITRATE_MP3 = "128k"


def converter_audio(audio: object) -> np.ndarray:
    """Converte tensor, lista ou array para amostras ``float32`` mono."""

    if audio is None:
        raise ErroNenhumAudio("O sintetizador não retornou amostras de áudio.")

    if hasattr(audio, "detach"):
        try:
            audio = audio.detach().cpu().numpy()  # type: ignore[union-attr]
        except Exception as exc:
            raise ErroAudio("Não foi possível converter o áudio do tensor.") from exc

    try:
        amostras = np.asarray(audio, dtype=np.float32)
    except (TypeError, ValueError, OverflowError) as exc:
        raise ErroAudio("O áudio recebido não é uma sequência numérica.") from exc

    amostras = np.ravel(amostras)
    if amostras.size == 0:
        raise ErroNenhumAudio("O sintetizador retornou um áudio vazio.")

    if not np.all(np.isfinite(amostras)):
        raise ErroAudio("O áudio contém valores inválidos.")

    return amostras


def silencio(
    duracao_ms: int,
    taxa_amostragem: int = TAXA_AMOSTRAGEM,
) -> np.ndarray:
    """Cria uma pausa de silêncio com a duração informada."""

    if type(duracao_ms) is not int or duracao_ms < 0:
        raise ErroAudio(
            "A duração do silêncio deve ser um inteiro não negativo em "
            "milissegundos."
        )

    if type(taxa_amostragem) is not int or taxa_amostragem <= 0:
        raise ErroAudio("A taxa de amostragem deve ser um inteiro positivo.")

    quantidade = round(taxa_amostragem * duracao_ms / 1000)
    return np.zeros(quantidade, dtype=np.float32)


def concatenar_audios(
    partes: Sequence[object],
    pausas_ms: Sequence[int] | None = None,
) -> np.ndarray:
    """Concatena amostras, opcionalmente inserindo pausas após cada parte."""

    if pausas_ms is not None and len(pausas_ms) != len(partes):
        raise ErroAudio(
            "A quantidade de pausas deve ser igual à quantidade de áudios."
        )

    amostras: list[np.ndarray] = []
    for indice, parte in enumerate(partes):
        amostras.append(converter_audio(parte))

        if pausas_ms is not None:
            pausa = pausas_ms[indice]
            if pausa:
                amostras.append(silencio(pausa))

    if not amostras:
        raise ErroNenhumAudio("Nenhuma amostra de áudio foi informada.")

    return np.concatenate(amostras)


def _validar_destino(destino: str | Path) -> Path:
    caminho = Path(destino).expanduser()
    if caminho.suffix.casefold() != ".mp3":
        raise ErroGravacao(
            f"O arquivo de saída deve ter a extensão .mp3: {caminho}."
        )

    if not caminho.parent.exists():
        raise ErroGravacao(
            f"O diretório de saída não existe: {caminho.parent}."
        )

    if not caminho.parent.is_dir():
        raise ErroGravacao(
            f"O caminho de saída não é um diretório: {caminho.parent}."
        )

    return caminho


def _executar_ffmpeg(
    comando: list[str],
    executar: Callable[..., object],
) -> None:
    try:
        executar(comando, check=True, capture_output=True, text=True)
    except FileNotFoundError as exc:
        raise ErroConversao(
            "O ffmpeg não foi encontrado. Instale o ffmpeg para gerar MP3."
        ) from exc
    except subprocess.CalledProcessError as exc:
        detalhe = (exc.stderr or "").strip()
        sufixo = f" Detalhe: {detalhe}" if detalhe else ""
        raise ErroConversao(
            f"O ffmpeg falhou ao converter o áudio para MP3.{sufixo}"
        ) from exc
    except OSError as exc:
        raise ErroConversao(f"Não foi possível executar o ffmpeg: {exc}.") from exc


def salvar_mp3(
    audio: object,
    destino: str | Path,
    *,
    taxa_amostragem: int = TAXA_AMOSTRAGEM,
    bitrate: str = BITRATE_MP3,
    ffmpeg: str = "ffmpeg",
    executar: Callable[..., object] | None = None,
) -> Path:
    """Grava o áudio em MP3 de forma atômica.

    Um WAV temporário é criado e convertido pelo ffmpeg para um arquivo
    temporário no mesmo diretório do destino. Só depois de uma conversão bem
    sucedida o arquivo final é substituído com :func:`os.replace`.

    ``executar`` permite injetar um executor falso nos testes, sem chamar o
    ffmpeg real.
    """

    amostras = converter_audio(audio)
    caminho = _validar_destino(destino)

    if executar is None:
        if shutil.which(ffmpeg) is None:
            raise ErroConversao(
                "O ffmpeg não foi encontrado. Instale o ffmpeg para gerar MP3."
            )
        executar = subprocess.run

    temp_mp3: Path | None = None
    try:
        with tempfile.TemporaryDirectory(prefix="md-para-mp3-") as diretorio:
            wav = Path(diretorio) / "audio.wav"
            try:
                sf.write(
                    str(wav),
                    amostras,
                    taxa_amostragem,
                    format="WAV",
                    subtype="PCM_16",
                )
            except Exception as exc:
                raise ErroAudio(
                    "Não foi possível gravar o WAV temporário."
                ) from exc

            descritor, nome_temp = tempfile.mkstemp(
                prefix=f".{caminho.stem}-",
                suffix=".mp3",
                dir=caminho.parent,
            )
            # Registra o temporário antes de fechar o descritor para que uma
            # interrupção por Ctrl+C também passe pela limpeza do ``finally``.
            temp_mp3 = Path(nome_temp)
            os.close(descritor)

            comando = [
                ffmpeg,
                "-y",
                "-loglevel",
                "error",
                "-i",
                str(wav),
                "-ac",
                str(CANAIS),
                "-ar",
                str(taxa_amostragem),
                "-codec:a",
                "libmp3lame",
                "-b:a",
                bitrate,
                str(temp_mp3),
            ]
            _executar_ffmpeg(comando, executar)

            if not temp_mp3.is_file() or temp_mp3.stat().st_size == 0:
                raise ErroConversao("O ffmpeg não gerou o arquivo MP3.")

            try:
                os.replace(temp_mp3, caminho)
            except OSError as exc:
                raise ErroGravacao(
                    f"Não foi possível gravar o MP3 final: {caminho} ({exc})."
                ) from exc
    finally:
        if temp_mp3 is not None:
            try:
                temp_mp3.unlink(missing_ok=True)
            except OSError:
                pass

    return caminho
