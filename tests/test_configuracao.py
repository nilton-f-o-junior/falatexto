"""Testes das configurações externas e das validações numéricas."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from app.configuracao import (
    Pausas,
    caminho_abreviacoes,
    caminho_audio,
    caminho_simbolos,
    carregar_abreviacoes,
    carregar_configuracao,
    carregar_pausas,
    carregar_simbolos,
    diretorio_config_padrao,
    validar_velocidade,
)
from app.erros import ErroConfiguracao, ErroIdioma, ErroVelocidade

DIRETORIO_CONFIG = Path(__file__).resolve().parents[1] / "config"


@pytest.mark.parametrize("valor", [0.5, 1, 1.0, 1.25, 2, 2.0, "0,5", "1,25", " 2 "])
def test_velocidade_valida(valor: object) -> None:
    resultado = validar_velocidade(valor)
    assert isinstance(resultado, float)
    assert 0.5 <= resultado <= 2.0


@pytest.mark.parametrize(
    "valor",
    [0.49, 2.01, -1, 0, float("nan"), float("inf"), "nan", "inf", "", "abc", None, True, False],
)
def test_velocidade_invalida(valor: object) -> None:
    with pytest.raises(ErroVelocidade):
        validar_velocidade(valor)


def test_pausas_padrao() -> None:
    pausas = Pausas()
    assert pausas.pausa_paragrafo_ms == 300
    assert pausas.pausa_sentenca_ms == 150


@pytest.mark.parametrize(
    ("paragrafo", "sentenca"),
    [(300, 50), (400, 150), (500, 299)],
)
def test_pausas_validas(paragrafo: int, sentenca: int) -> None:
    pausas = Pausas(paragrafo, sentenca)
    assert pausas.pausa_paragrafo_ms == paragrafo
    assert pausas.pausa_sentenca_ms == sentenca


@pytest.mark.parametrize(
    ("paragrafo", "sentenca"),
    [
        (299, 150),
        (501, 150),
        (300, 49),
        (300, 300),
        (300, 301),
        (300, 150.0),
        (300.0, 150),
        (True, 150),
        (300, False),
    ],
)
def test_pausas_invalidas(paragrafo: object, sentenca: object) -> None:
    with pytest.raises(ErroConfiguracao):
        Pausas(paragrafo, sentenca)  # type: ignore[arg-type]


def test_carregar_simbolos_reais() -> None:
    simbolos = carregar_simbolos(DIRETORIO_CONFIG / "simbolos_removidos.txt")

    assert simbolos
    assert "#" in simbolos
    assert "→" in simbolos
    assert "R$" in simbolos
    assert "&nbsp;" in simbolos
    assert "😀" in simbolos

    # Preservados para não quebrar palavras, contrações e nomes internos.
    assert "_" not in simbolos
    assert "-" not in simbolos
    assert "'" not in simbolos
    assert "’" not in simbolos

    # Entradas mais longas vêm primeiro.
    tamanhos = [len(simbolo) for simbolo in simbolos]
    assert tamanhos == sorted(tamanhos, reverse=True)


def test_arquivo_de_simbolos_nao_tem_titulos_sem_hash() -> None:
    caminho = DIRETORIO_CONFIG / "simbolos_removidos.txt"
    for numero, linha in enumerate(
        caminho.read_text(encoding="utf-8").splitlines(), start=1
    ):
        limpa = linha.strip()
        if not limpa or limpa.startswith("#"):
            continue
        assert " " not in limpa, (
            f"Linha {numero} parece um título sem '#': {limpa!r}"
        )


def test_carregar_simbolos_customizados(tmp_path: Path) -> None:
    arquivo = tmp_path / "simbolos.txt"
    arquivo.write_text("# comentário\n\\#\n**\n→\n\\#\n", encoding="utf-8")

    assert carregar_simbolos(arquivo) == ("**", "#", "→")


def test_carregar_simbolos_com_barra_invertida(tmp_path: Path) -> None:
    arquivo = tmp_path / "simbolos.txt"
    arquivo.write_text("\\\\\n", encoding="utf-8")

    assert carregar_simbolos(arquivo) == ("\\",)


def test_carregar_simbolos_ignora_comentarios_e_linhas_vazias(
    tmp_path: Path,
) -> None:
    arquivo = tmp_path / "simbolos.txt"
    arquivo.write_text("\n# x\n\n→\n\n", encoding="utf-8")

    assert carregar_simbolos(arquivo) == ("→",)


def test_carregar_simbolos_arquivo_ausente(tmp_path: Path) -> None:
    with pytest.raises(ErroConfiguracao, match="não encontrado"):
        carregar_simbolos(tmp_path / "nao-existe.txt")


def test_carregar_simbolos_arquivo_vazio(tmp_path: Path) -> None:
    arquivo = tmp_path / "simbolos.txt"
    arquivo.write_text("# apenas comentário\n\n", encoding="utf-8")

    with pytest.raises(ErroConfiguracao, match="vazio"):
        carregar_simbolos(arquivo)


def test_carregar_simbolos_encoding_invalido(tmp_path: Path) -> None:
    arquivo = tmp_path / "simbolos.txt"
    arquivo.write_bytes(b"\xff\xfe\x00")

    with pytest.raises(ErroConfiguracao, match="UTF-8"):
        carregar_simbolos(arquivo)


def test_carregar_simbolos_como_diretorio(tmp_path: Path) -> None:
    (tmp_path / "simbolos_removidos.txt").write_text("→\n", encoding="utf-8")

    assert carregar_simbolos(tmp_path) == ("→",)


def test_carregar_simbolos_arquivo_aponta_para_diretorio(
    tmp_path: Path,
) -> None:
    (tmp_path / "simbolos_removidos.txt").mkdir()

    with pytest.raises(ErroConfiguracao, match="diretório"):
        carregar_simbolos(tmp_path)


@pytest.mark.parametrize(
    ("idioma", "chave", "esperado"),
    [
        ("pt-br", "dr.", "Doutor"),
        ("pt-br", "sr.", "Senhor"),
        ("pt-br", "etc.", "et cetera"),
        ("pt-br", "n.º", "número"),
        ("en", "dr.", "Doctor"),
        ("en", "e.g.", "for example"),
        ("en", "u.s.", "United States"),
        ("es", "dr.", "Doctor"),
        ("es", "dra.", "Doctora"),
        ("es", "ee. uu.", "Estados Unidos"),
    ],
)
def test_abreviacoes_reais(
    idioma: str, chave: str, esperado: str
) -> None:
    abreviacoes = carregar_abreviacoes(idioma, DIRETORIO_CONFIG)
    assert abreviacoes[chave] == esperado


@pytest.mark.parametrize("idioma", ["pt-br", "en", "es"])
def test_arquivos_de_abreviacoes_nao_ficam_vazios(idioma: str) -> None:
    abreviacoes = carregar_abreviacoes(idioma, DIRETORIO_CONFIG)
    assert len(abreviacoes) >= 10


def test_carregar_abreviacoes_customizadas(tmp_path: Path) -> None:
    arquivo = tmp_path / "abreviacoes.txt"
    arquivo.write_text(
        "# teste\nDr.=Doutor\nDra.=Doutora\n",
        encoding="utf-8",
    )

    assert carregar_abreviacoes("pt-br", arquivo) == {
        "dr.": "Doutor",
        "dra.": "Doutora",
    }


def test_carregar_abreviacoes_casefold(tmp_path: Path) -> None:
    arquivo = tmp_path / "abreviacoes.txt"
    arquivo.write_text("Dr.=Doutor\n", encoding="utf-8")

    assert carregar_abreviacoes("pt-br", arquivo) == {"dr.": "Doutor"}


def test_carregar_abreviacoes_duplicadas(tmp_path: Path) -> None:
    arquivo = tmp_path / "abreviacoes.txt"
    arquivo.write_text("Dr.=Doutor\ndr.=Doutora\n", encoding="utf-8")

    with pytest.raises(ErroConfiguracao, match="duplicada"):
        carregar_abreviacoes("pt-br", arquivo)


def test_carregar_abreviacoes_sem_igual(tmp_path: Path) -> None:
    arquivo = tmp_path / "abreviacoes.txt"
    arquivo.write_text("Dr. Doutor\n", encoding="utf-8")

    with pytest.raises(ErroConfiguracao, match="formato"):
        carregar_abreviacoes("pt-br", arquivo)


def test_carregar_abreviacoes_chave_vazia(tmp_path: Path) -> None:
    arquivo = tmp_path / "abreviacoes.txt"
    arquivo.write_text("=Doutor\n", encoding="utf-8")

    with pytest.raises(ErroConfiguracao, match="vazia"):
        carregar_abreviacoes("pt-br", arquivo)


def test_carregar_abreviacoes_valor_vazio(tmp_path: Path) -> None:
    arquivo = tmp_path / "abreviacoes.txt"
    arquivo.write_text("Dr.=\n", encoding="utf-8")

    with pytest.raises(ErroConfiguracao, match="vazia"):
        carregar_abreviacoes("pt-br", arquivo)


def test_carregar_abreviacoes_arquivo_vazio(tmp_path: Path) -> None:
    arquivo = tmp_path / "abreviacoes.txt"
    arquivo.write_text("# nada\n", encoding="utf-8")

    with pytest.raises(ErroConfiguracao, match="vazio"):
        carregar_abreviacoes("pt-br", arquivo)


def test_carregar_abreviacoes_arquivo_ausente(tmp_path: Path) -> None:
    with pytest.raises(ErroConfiguracao, match="não encontrado"):
        carregar_abreviacoes("pt-br", tmp_path / "nao-existe.txt")


def test_carregar_abreviacoes_idioma_invalido(tmp_path: Path) -> None:
    with pytest.raises(ErroIdioma):
        carregar_abreviacoes("fr", tmp_path / "abreviacoes.txt")


def test_carregar_pausas_reais() -> None:
    pausas = carregar_pausas(DIRETORIO_CONFIG / "audio.json")
    assert pausas == Pausas(300, 150)


def test_carregar_pausas_customizadas(tmp_path: Path) -> None:
    arquivo = tmp_path / "audio.json"
    arquivo.write_text(
        json.dumps(
            {"pausa_paragrafo_ms": 400, "pausa_sentenca_ms": 100}
        ),
        encoding="utf-8",
    )

    assert carregar_pausas(arquivo) == Pausas(400, 100)


@pytest.mark.parametrize(
    "dados",
    [
        {"pausa_paragrafo_ms": 299, "pausa_sentenca_ms": 150},
        {"pausa_paragrafo_ms": 501, "pausa_sentenca_ms": 150},
        {"pausa_paragrafo_ms": 300, "pausa_sentenca_ms": 49},
        {"pausa_paragrafo_ms": 300, "pausa_sentenca_ms": 300},
        {"pausa_paragrafo_ms": "300", "pausa_sentenca_ms": 150},
        {"pausa_paragrafo_ms": 300, "pausa_sentenca_ms": 150.0},
        {"pausa_paragrafo_ms": True, "pausa_sentenca_ms": 150},
        {"pausa_paragrafo_ms": 300, "pausa_sentenca_ms": False},
    ],
)
def test_carregar_pausas_invalidas(tmp_path: Path, dados: object) -> None:
    arquivo = tmp_path / "audio.json"
    arquivo.write_text(json.dumps(dados), encoding="utf-8")

    with pytest.raises(ErroConfiguracao):
        carregar_pausas(arquivo)


def test_carregar_pausas_chave_desconhecida(tmp_path: Path) -> None:
    arquivo = tmp_path / "audio.json"
    arquivo.write_text(
        json.dumps(
            {
                "pausa_paragrafo_ms": 300,
                "pausa_sentenca_ms": 150,
                "extra": 1,
            }
        ),
        encoding="utf-8",
    )

    with pytest.raises(ErroConfiguracao, match="desconhecida"):
        carregar_pausas(arquivo)


def test_carregar_pausas_chave_ausente(tmp_path: Path) -> None:
    arquivo = tmp_path / "audio.json"
    arquivo.write_text(json.dumps({"pausa_paragrafo_ms": 300}), encoding="utf-8")

    with pytest.raises(ErroConfiguracao, match="ausente"):
        carregar_pausas(arquivo)


def test_carregar_pausas_json_invalido(tmp_path: Path) -> None:
    arquivo = tmp_path / "audio.json"
    arquivo.write_text("{invalido", encoding="utf-8")

    with pytest.raises(ErroConfiguracao, match="JSON inválido"):
        carregar_pausas(arquivo)


def test_carregar_pausas_json_nao_objeto(tmp_path: Path) -> None:
    arquivo = tmp_path / "audio.json"
    arquivo.write_text("[]", encoding="utf-8")

    with pytest.raises(ErroConfiguracao, match="objeto JSON"):
        carregar_pausas(arquivo)


def test_carregar_pausas_arquivo_ausente(tmp_path: Path) -> None:
    with pytest.raises(ErroConfiguracao, match="não encontrado"):
        carregar_pausas(tmp_path / "audio.json")


def test_carregar_configuracao_agregada() -> None:
    configuracao = carregar_configuracao("pt-br", DIRETORIO_CONFIG)

    assert configuracao.idioma.chave == "pt-br"
    assert configuracao.idioma.lang_code == "p"
    assert "#" in configuracao.simbolos
    assert configuracao.abreviacoes["dr."] == "Doutor"
    assert configuracao.pausas == Pausas(300, 150)


def test_caminhos_de_configuracao(tmp_path: Path) -> None:
    assert caminho_simbolos(tmp_path) == tmp_path / "simbolos_removidos.txt"
    assert caminho_audio(tmp_path) == tmp_path / "audio.json"
    assert (
        caminho_abreviacoes("pt-br", tmp_path)
        == tmp_path / "abreviacoes_pt-br.txt"
    )
    assert caminho_abreviacoes("en", tmp_path) == tmp_path / "abreviacoes_en.txt"
    assert caminho_abreviacoes("es", tmp_path) == tmp_path / "abreviacoes_es.txt"


def test_diretorio_config_padrao_respeita_ambiente(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("CONFIG_DIR", str(tmp_path))
    assert diretorio_config_padrao() == tmp_path


def test_diretorio_config_padrao_sem_ambiente(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("CONFIG_DIR", raising=False)
    assert diretorio_config_padrao() == Path(__file__).resolve().parents[1] / "config"
