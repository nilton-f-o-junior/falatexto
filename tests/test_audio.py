"""Testes de conversão, pausas e gravação atômica do MP3."""

from __future__ import annotations

import subprocess
from pathlib import Path

import numpy as np
import pytest

import app.audio as modulo_audio
from app.audio import (
    TAXA_AMOSTRAGEM,
    concatenar_audios,
    converter_audio,
    salvar_mp3,
    silencio,
)
from app.erros import ErroAudio, ErroConversao, ErroGravacao, ErroNenhumAudio


class TensorFalso:
    def detach(self) -> "TensorFalso":
        return self

    def cpu(self) -> "TensorFalso":
        return self

    def numpy(self) -> np.ndarray:
        return np.array([[0.1, 0.2]], dtype=np.float64)


def test_converter_lista_para_float32_mono() -> None:
    resultado = converter_audio([[0.1, 0.2], [0.3, 0.4]])

    assert resultado.dtype == np.float32
    assert resultado.tolist() == pytest.approx([0.1, 0.2, 0.3, 0.4])


def test_converter_tensor_falso() -> None:
    resultado = converter_audio(TensorFalso())

    assert resultado.dtype == np.float32
    assert resultado.tolist() == pytest.approx([0.1, 0.2])


def test_converter_audio_vazio_gera_erro() -> None:
    with pytest.raises(ErroNenhumAudio):
        converter_audio(np.array([], dtype=np.float32))


def test_converter_audio_com_nan_gera_erro() -> None:
    with pytest.raises(ErroAudio):
        converter_audio([0.1, float("nan")])


def test_converter_none_gera_erro() -> None:
    with pytest.raises(ErroNenhumAudio):
        converter_audio(None)


@pytest.mark.parametrize(
    ("duracao", "amostras"),
    [(0, 0), (150, 3600), (300, 7200)],
)
def test_silencio_tem_a_duracao_correta(duracao: int, amostras: int) -> None:
    resultado = silencio(duracao)

    assert len(resultado) == amostras
    assert resultado.dtype == np.float32
    assert not np.any(resultado)


@pytest.mark.parametrize("duracao", [-1, 1.5, True, "100"])
def test_silencio_invalido_gera_erro(duracao: object) -> None:
    with pytest.raises(ErroAudio):
        silencio(duracao)  # type: ignore[arg-type]


def test_concatenar_insere_pausas() -> None:
    resultado = concatenar_audios(
        [np.array([0.1, 0.2]), np.array([0.3])],
        [150, 0],
    )

    assert len(resultado) == 2 + 3600 + 1
    assert resultado[:2].tolist() == pytest.approx([0.1, 0.2])
    assert not np.any(resultado[2:-1])
    assert resultado[-1] == pytest.approx(0.3)


def test_concatenar_sem_partes_gera_erro() -> None:
    with pytest.raises(ErroNenhumAudio):
        concatenar_audios([])


def test_concatenar_com_pausas_incompativeis_gera_erro() -> None:
    with pytest.raises(ErroAudio):
        concatenar_audios([np.array([0.1])], [150, 0])


def test_salvar_mp3_usa_ffmpeg_e_formato_correto(tmp_path: Path) -> None:
    comandos: list[list[str]] = []

    def executar(comando: list[str], **kwargs: object) -> subprocess.CompletedProcess[str]:
        comandos.append(comando)
        Path(comando[-1]).write_bytes(b"ID3-fake")
        return subprocess.CompletedProcess(comando, 0)

    destino = tmp_path / "saida.mp3"
    resultado = salvar_mp3(
        np.zeros(240, dtype=np.float32),
        destino,
        executar=executar,
    )

    assert resultado == destino
    assert destino.read_bytes() == b"ID3-fake"
    assert len(comandos) == 1
    comando = comandos[0]
    assert "-ac" in comando and comando[comando.index("-ac") + 1] == "1"
    assert "-ar" in comando and comando[comando.index("-ar") + 1] == "24000"
    assert "-b:a" in comando and comando[comando.index("-b:a") + 1] == "128k"
    assert "libmp3lame" in comando
    assert not list(tmp_path.glob(".saida-*.mp3"))


def test_falha_do_ffmpeg_preserva_arquivo_antigo(tmp_path: Path) -> None:
    destino = tmp_path / "saida.mp3"
    destino.write_bytes(b"antigo")

    def falhar(comando: list[str], **kwargs: object) -> None:
        raise subprocess.CalledProcessError(
            1, comando, stderr="falha simulada"
        )

    with pytest.raises(ErroConversao):
        salvar_mp3(
            np.zeros(240, dtype=np.float32),
            destino,
            executar=falhar,
        )

    assert destino.read_bytes() == b"antigo"
    assert not list(tmp_path.glob(".saida-*.mp3"))


def test_interrupcao_do_ffmpeg_remove_temporario(tmp_path: Path) -> None:
    destino = tmp_path / "saida.mp3"

    def interromper(comando: list[str], **kwargs: object) -> None:
        Path(comando[-1]).write_bytes(b"PARCIAL")
        raise KeyboardInterrupt

    with pytest.raises(KeyboardInterrupt):
        salvar_mp3(
            np.zeros(240, dtype=np.float32),
            destino,
            executar=interromper,
        )

    assert not destino.exists()
    assert not list(tmp_path.glob(".saida-*.mp3"))


def test_ffmpeg_sem_arquivo_de_saida_gera_erro(tmp_path: Path) -> None:
    def executar(comando: list[str], **kwargs: object) -> None:
        return None

    with pytest.raises(ErroConversao):
        salvar_mp3(
            np.zeros(240, dtype=np.float32),
            tmp_path / "saida.mp3",
            executar=executar,
        )


def test_ffmpeg_ausente_gera_erro(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(modulo_audio.shutil, "which", lambda _: None)

    with pytest.raises(ErroConversao):
        salvar_mp3(
            np.zeros(240, dtype=np.float32),
            tmp_path / "saida.mp3",
        )


def test_destino_precisa_ter_extensao_mp3(tmp_path: Path) -> None:
    with pytest.raises(ErroGravacao):
        salvar_mp3(
            np.zeros(240, dtype=np.float32),
            tmp_path / "saida.wav",
            executar=lambda *args, **kwargs: None,
        )


def test_diretorio_de_destino_precisa_existir(tmp_path: Path) -> None:
    with pytest.raises(ErroGravacao):
        salvar_mp3(
            np.zeros(240, dtype=np.float32),
            tmp_path / "ausente" / "saida.mp3",
            executar=lambda *args, **kwargs: None,
        )


def test_audio_vazio_nao_grava_mp3(tmp_path: Path) -> None:
    with pytest.raises(ErroNenhumAudio):
        salvar_mp3(
            np.array([], dtype=np.float32),
            tmp_path / "saida.mp3",
            executar=lambda *args, **kwargs: None,
        )


def test_taxa_de_amostragem_padrao() -> None:
    assert TAXA_AMOSTRAGEM == 24_000
