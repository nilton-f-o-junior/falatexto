"""Testes da síntese Kokoro com pipeline falso, sem carregar o modelo."""

from __future__ import annotations

import logging
import sys
import types
import warnings
from typing import Any

import numpy as np
import pytest

from app.chunking import Trecho
from app.configuracao import Configuracao, Pausas
from app.erros import (
    ErroEntrada,
    ErroNenhumAudio,
    ErroSintese,
    ErroTextoVazio,
    ErroVelocidade,
    ErroVoz,
)
from app.estagios import EstagioConversao
from app.idiomas import obter_idioma
from app.tts import (
    KOKORO_REPO_ID,
    Sintetizador,
    TTS,
    _criar_pipeline_padrao,
    _silenciar_avisos_das_bibliotecas,
    sintetizar_texto,
)


class PipelineFalso:
    def __init__(
        self,
        audios: list[object] | None = None,
        erro: Exception | None = None,
    ) -> None:
        self.audios = audios if audios is not None else [np.array([0.5], dtype=np.float32)]
        self.erro = erro
        self.chamadas: list[tuple[str, str, float]] = []

    def __call__(self, texto: str, *, voice: str, speed: float) -> Any:
        self.chamadas.append((texto, voice, speed))
        if self.erro is not None:
            raise self.erro
        return iter([(None, None, audio) for audio in self.audios])


class ResultadoFalso:
    def __init__(self, audio: object) -> None:
        self.audio = audio


class PipelineComResultadoFalso(PipelineFalso):
    def __call__(self, texto: str, *, voice: str, speed: float) -> Any:
        self.chamadas.append((texto, voice, speed))
        if self.erro is not None:
            raise self.erro
        return iter([ResultadoFalso(audio) for audio in self.audios])


def test_pipeline_e_criado_uma_unica_vez_e_reutilizado() -> None:
    pipeline = PipelineFalso()
    criacoes: list[str] = []

    def fabrica(idioma: object) -> PipelineFalso:
        criacoes.append(idioma.chave)  # type: ignore[attr-defined]
        return pipeline

    sintetizador = Sintetizador("pt-br", fabrica_pipeline=fabrica)

    primeiro = sintetizador.sintetizar("Primeiro")
    segundo = sintetizador.sintetizar("Segundo")

    assert criacoes == ["pt-br"]
    assert len(pipeline.chamadas) == 2
    assert primeiro.tolist() == pytest.approx([0.5])
    assert segundo.tolist() == pytest.approx([0.5])
    assert sintetizador.voz == "pf_dora"
    assert sintetizador.velocidade == 1.0


def test_callback_recebe_carregando_modelo_apenas_na_primeira_carga() -> None:
    pipeline = PipelineFalso()
    estagios: list[EstagioConversao] = []
    sintetizador = Sintetizador(
        "pt-br",
        fabrica_pipeline=lambda idioma: pipeline,
        ao_estagio=estagios.append,
    )

    sintetizador.carregar_modelo()
    sintetizador.sintetizar("Primeiro")
    sintetizador.sintetizar("Segundo")

    assert estagios == [EstagioConversao.CARREGANDO_MODELO]


def test_carregar_modelo_cria_pipeline_antes_da_sintese() -> None:
    criacoes: list[str] = []
    estagios: list[EstagioConversao] = []

    def fabrica(idioma: object) -> PipelineFalso:
        criacoes.append(idioma.chave)  # type: ignore[attr-defined]
        return PipelineFalso()

    sintetizador = Sintetizador(
        "pt-br",
        fabrica_pipeline=fabrica,
        ao_estagio=estagios.append,
    )

    sintetizador.carregar_modelo()
    sintetizador.sintetizar("Olá")

    assert criacoes == ["pt-br"]
    assert estagios == [EstagioConversao.CARREGANDO_MODELO]


def test_voz_e_velocidade_sao_repassadas_ao_pipeline() -> None:
    pipeline = PipelineFalso()

    sintetizador = Sintetizador(
        "pt-br",
        voz="pm_alex",
        velocidade="1,25",
        fabrica_pipeline=lambda idioma: pipeline,
    )
    sintetizador.sintetizar("Olá")

    assert sintetizador.voz == "pm_alex"
    assert sintetizador.velocidade == 1.25
    assert pipeline.chamadas == [("Olá", "pm_alex", 1.25)]


def test_multiplos_resultados_do_pipeline_sao_concatenados() -> None:
    pipeline = PipelineFalso(
        audios=[
            np.array([0.1, 0.2], dtype=np.float32),
            np.array([0.3], dtype=np.float32),
        ]
    )
    sintetizador = Sintetizador(
        "pt-br", fabrica_pipeline=lambda idioma: pipeline
    )

    resultado = sintetizador.sintetizar("Texto")

    assert resultado.tolist() == pytest.approx([0.1, 0.2, 0.3])


def test_resultado_com_atributo_audio_e_aceito() -> None:
    pipeline = PipelineComResultadoFalso(
        audios=[np.array([0.4, 0.6], dtype=np.float32)]
    )
    sintetizador = Sintetizador(
        "pt-br", fabrica_pipeline=lambda idioma: pipeline
    )

    resultado = sintetizador.sintetizar("Texto")

    assert resultado.tolist() == pytest.approx([0.4, 0.6])


def test_pausas_da_configuracao_sao_usadas_pelo_sintetizador() -> None:
    pipeline = PipelineFalso(audios=[np.array([1.0], dtype=np.float32)])
    configuracao = Configuracao(
        idioma=obter_idioma("pt-br"),
        simbolos=(),
        abreviacoes={},
        pausas=Pausas(400, 100),
    )
    sintetizador = Sintetizador(
        configuracao, fabrica_pipeline=lambda idioma: pipeline
    )

    resultado = sintetizador.sintetizar_texto("A. B.")

    assert len(resultado) == 1 + 2400 + 1


def test_voz_invalida_gera_erro() -> None:
    with pytest.raises(ErroVoz):
        Sintetizador("pt-br", voz="af_heart")


def test_velocidade_invalida_gera_erro() -> None:
    with pytest.raises(ErroVelocidade):
        Sintetizador("pt-br", velocidade=3.0)


def test_falha_ao_criar_pipeline_gera_erro_de_sintese() -> None:
    def fabrica(idioma: object) -> object:
        raise RuntimeError("falha simulada")

    sintetizador = Sintetizador("pt-br", fabrica_pipeline=fabrica)

    with pytest.raises(ErroSintese):
        sintetizador.sintetizar("Texto")


def test_falha_do_pipeline_gera_erro_de_sintese() -> None:
    pipeline = PipelineFalso(erro=RuntimeError("falha simulada"))
    sintetizador = Sintetizador(
        "pt-br", fabrica_pipeline=lambda idioma: pipeline
    )

    with pytest.raises(ErroSintese):
        sintetizador.sintetizar("Texto")


def test_pipeline_sem_audio_gera_erro() -> None:
    pipeline = PipelineFalso(audios=[])
    sintetizador = Sintetizador(
        "pt-br", fabrica_pipeline=lambda idioma: pipeline
    )

    with pytest.raises(ErroNenhumAudio):
        sintetizador.sintetizar("Texto")


def test_sintetizar_trechos_insere_pausas() -> None:
    pipeline = PipelineFalso(audios=[np.array([1.0], dtype=np.float32)])
    sintetizador = Sintetizador(
        "pt-br", fabrica_pipeline=lambda idioma: pipeline
    )

    resultado = sintetizador.sintetizar_trechos(
        [Trecho("A.", 150), Trecho("B.", 0)]
    )

    assert len(resultado) == 1 + 3600 + 1
    assert resultado[0] == pytest.approx(1.0)
    assert not np.any(resultado[1:-1])
    assert resultado[-1] == pytest.approx(1.0)
    assert [chamada[0] for chamada in pipeline.chamadas] == ["A.", "B."]


def test_sintetizar_trechos_informa_progresso_por_trecho() -> None:
    pipeline = PipelineFalso(audios=[np.array([1.0], dtype=np.float32)])
    sintetizador = Sintetizador(
        "pt-br", fabrica_pipeline=lambda idioma: pipeline
    )
    eventos: list[tuple[int, int]] = []

    sintetizador.sintetizar_trechos(
        [Trecho("A.", 150), Trecho("B.", 0)],
        ao_progresso=lambda atual, total: eventos.append((atual, total)),
    )

    assert eventos == [(1, 2), (2, 2)]


def test_sintetizar_texto_segmenta_e_sintetiza() -> None:
    pipeline = PipelineFalso(audios=[np.array([1.0], dtype=np.float32)])
    sintetizador = Sintetizador(
        "pt-br", fabrica_pipeline=lambda idioma: pipeline
    )

    resultado = sintetizador.sintetizar_texto(
        "A. B.",
        pausas=Pausas(300, 150),
    )

    assert len(resultado) == 1 + 3600 + 1
    assert [chamada[0] for chamada in pipeline.chamadas] == ["A.", "B."]


def test_texto_vazio_gera_erro() -> None:
    sintetizador = Sintetizador(
        "pt-br", fabrica_pipeline=lambda idioma: PipelineFalso()
    )

    with pytest.raises(ErroTextoVazio):
        sintetizador.sintetizar("   ")

    with pytest.raises(ErroTextoVazio):
        sintetizador.sintetizar_texto(" \n\n ")


def test_lista_de_trechos_vazia_gera_erro() -> None:
    sintetizador = Sintetizador(
        "pt-br", fabrica_pipeline=lambda idioma: PipelineFalso()
    )

    with pytest.raises(ErroTextoVazio):
        sintetizador.sintetizar_trechos([])


def test_item_invalido_em_trechos_gera_erro() -> None:
    sintetizador = Sintetizador(
        "pt-br", fabrica_pipeline=lambda idioma: PipelineFalso()
    )

    with pytest.raises(ErroEntrada):
        sintetizador.sintetizar_trechos(["A."])  # type: ignore[list-item]


def test_string_nao_e_aceita_como_lista_de_trechos() -> None:
    sintetizador = Sintetizador(
        "pt-br", fabrica_pipeline=lambda idioma: PipelineFalso()
    )

    with pytest.raises(ErroEntrada):
        sintetizador.sintetizar_trechos("A.")


def test_funcao_sintetizar_texto_usa_configuracao() -> None:
    pipeline = PipelineFalso(audios=[np.array([0.7], dtype=np.float32)])
    configuracao = Configuracao(
        idioma=obter_idioma("en"),
        simbolos=(),
        abreviacoes={},
        pausas=Pausas(300, 150),
    )

    resultado = sintetizar_texto(
        "Hello.",
        idioma=configuracao,
        fabrica_pipeline=lambda idioma: pipeline,
    )

    assert resultado.tolist() == pytest.approx([0.7])
    assert pipeline.chamadas[0][1] == "af_heart"


def test_pipeline_padrao_informa_repo_id_do_kokoro(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    argumentos: dict[str, Any] = {}

    class PipelineKokoroFalso:
        def __init__(self, **kwargs: Any) -> None:
            argumentos.update(kwargs)

    modulo_kokoro = types.ModuleType("kokoro")
    modulo_kokoro.KPipeline = PipelineKokoroFalso  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "kokoro", modulo_kokoro)
    idioma = obter_idioma("pt-br")

    _criar_pipeline_padrao(idioma)

    assert argumentos == {
        "lang_code": idioma.lang_code,
        "repo_id": KOKORO_REPO_ID,
        "device": "cpu",
    }


def test_avisos_conhecidos_do_kokoro_sao_silenciados(
    caplog: pytest.LogCaptureFixture,
) -> None:
    logger_hf = logging.getLogger("huggingface_hub.utils._http")

    with warnings.catch_warnings(record=True) as capturados:
        warnings.simplefilter("always")
        with caplog.at_level(logging.WARNING, logger=logger_hf.name):
            with _silenciar_avisos_das_bibliotecas():
                warnings.warn(
                    "dropout option adds dropout after all but last "
                    "recurrent layer",
                    UserWarning,
                )
                warnings.warn(
                    "`torch.nn.utils.weight_norm` is deprecated in favor "
                    "of `torch.nn.utils.parametrizations.weight_norm`.",
                    FutureWarning,
                )
                logger_hf.warning(
                    "Warning: You are sending unauthenticated requests "
                    "to the HF Hub. Please set a HF_TOKEN to enable "
                    "higher rate limits and faster downloads."
                )

    assert capturados == []
    assert "unauthenticated requests" not in caplog.text


def test_supressao_de_avisos_nao_oculta_outros_alertas(
    caplog: pytest.LogCaptureFixture,
) -> None:
    logger_hf = logging.getLogger("huggingface_hub.utils._http")

    with warnings.catch_warnings(record=True) as capturados:
        warnings.simplefilter("always")
        with caplog.at_level(logging.WARNING, logger=logger_hf.name):
            with _silenciar_avisos_das_bibliotecas():
                warnings.warn("alerta relevante", UserWarning)
                logger_hf.warning("erro relevante do Hugging Face")

    assert len(capturados) == 1
    assert str(capturados[0].message) == "alerta relevante"
    assert "erro relevante do Hugging Face" in caplog.text


def test_alias_tts() -> None:
    assert TTS is Sintetizador
