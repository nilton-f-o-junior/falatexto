"""Testes da TUI com prompts e conversão simulados."""

from __future__ import annotations

from io import StringIO
from pathlib import Path
from typing import Any

import pytest
from rich.console import Console

import app.tui as modulo_tui
from app.fila import CODIGO_INTERROMPIDO, CODIGO_SUCESSO
from app.idiomas import obter_idioma


class Resposta:
    def __init__(self, valor: object) -> None:
        self.valor = valor

    def execute(self) -> object:
        return self.valor


class InquirerFalso:
    def __init__(
        self,
        *,
        idiomas: list[str] | None = None,
        vozes: list[str] | None = None,
        velocidades: list[str] | None = None,
        texto: str | list[str] = "1.0",
        arquivos: list[str] | None = None,
        sequencia_arquivos: list[list[str]] | None = None,
        acoes: list[str] | None = None,
        modos: list[str] | None = None,
        confirmar: bool = True,
        interromper_select: bool = False,
    ) -> None:
        self.idiomas = idiomas or ["pt-br"]
        self.vozes = vozes or ["pf_dora"]
        self.velocidades = (
            velocidades if velocidades is not None else ["1.0"]
        )
        self.texto = texto
        self.arquivos = arquivos or []
        self.sequencia_arquivos = sequencia_arquivos
        self.acoes = acoes or ["sair"]
        self.modos = modos or ["pendentes"]
        self.confirmar = confirmar
        self.interromper_select = interromper_select
        self.chamadas: list[tuple[str, dict[str, Any]]] = []

    def select(self, **kwargs: Any) -> Resposta:
        self.chamadas.append(("select", kwargs))
        if self.interromper_select:
            raise KeyboardInterrupt
        mensagem = str(kwargs.get("message", "")).lower()
        if "agora" in mensagem:
            return Resposta(self.acoes.pop(0) if self.acoes else "sair")
        if "modo de seleção" in mensagem:
            return Resposta(
                self.modos.pop(0) if self.modos else "pendentes"
            )
        if "idioma" in mensagem:
            return Resposta(self.idiomas.pop(0))
        if "velocidade" in mensagem:
            return Resposta(
                self.velocidades.pop(0) if self.velocidades else "1.0"
            )
        return Resposta(self.vozes.pop(0))

    def text(self, **kwargs: Any) -> Resposta:
        self.chamadas.append(("text", kwargs))
        valor = (
            self.texto.pop(0) if isinstance(self.texto, list) else self.texto
        )
        return Resposta(valor)

    def checkbox(self, **kwargs: Any) -> Resposta:
        self.chamadas.append(("checkbox", kwargs))
        if self.sequencia_arquivos is not None:
            resposta = (
                self.sequencia_arquivos.pop(0)
                if self.sequencia_arquivos
                else []
            )
        else:
            resposta = self.arquivos
        return Resposta(resposta)

    def confirm(self, **kwargs: Any) -> Resposta:
        self.chamadas.append(("confirm", kwargs))
        return Resposta(self.confirmar)


def _console() -> tuple[Console, StringIO]:
    arquivo = StringIO()
    return (
        Console(file=arquivo, force_terminal=False, no_color=True),
        arquivo,
    )


def _preparar_entrada(tmp_path: Path) -> Path:
    entrada = tmp_path / "input"
    (entrada / "sub").mkdir(parents=True)
    (entrada / "a.md").write_text("A", encoding="utf-8")
    (entrada / "sub" / "b.md").write_text("B", encoding="utf-8")
    return entrada


def test_tui_pergunta_configuracao_e_arquivos(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    entrada = _preparar_entrada(tmp_path)
    monkeypatch.setenv("INPUT_DIR", str(entrada))
    monkeypatch.setenv("OUTPUT_DIR", str(tmp_path / "output"))
    prompt = InquirerFalso(
        idiomas=["pt-br"],
        vozes=["pf_dora"],
        velocidades=["1.25"],
        arquivos=["a.md", "sub/b.md"],
        confirmar=True,
    )
    monkeypatch.setattr(modulo_tui, "inquirer", prompt)
    chamadas: list[dict[str, Any]] = []

    def conversao_falsa(arquivos: object, **kwargs: Any) -> int:
        chamadas.append({"arquivos": arquivos, **kwargs})
        return CODIGO_SUCESSO

    monkeypatch.setattr(modulo_tui, "executar_conversao", conversao_falsa)
    console, saida = _console()

    codigo = modulo_tui.executar_tui(console=console)

    assert codigo == CODIGO_SUCESSO
    assert [nome for nome, _ in prompt.chamadas] == [
        "select",
        "select",
        "select",
        "select",
        "checkbox",
        "confirm",
        "select",
    ]
    assert chamadas[0]["idioma"].chave == "pt-br"
    assert chamadas[0]["voz"] == "pf_dora"
    assert chamadas[0]["velocidade"] == 1.25
    assert chamadas[0]["arquivos"] == [
        (entrada / "a.md").resolve(),
        (entrada / "sub" / "b.md").resolve(),
    ]
    assert "Conversão de Markdown para MP3" in saida.getvalue()


def test_tui_usa_argumentos_sem_perguntar(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    entrada = _preparar_entrada(tmp_path)
    monkeypatch.setenv("INPUT_DIR", str(entrada))
    monkeypatch.setenv("OUTPUT_DIR", str(tmp_path / "output"))
    prompt = InquirerFalso()
    monkeypatch.setattr(modulo_tui, "inquirer", prompt)
    chamadas: list[dict[str, Any]] = []

    def conversao_falsa(arquivos: object, **kwargs: Any) -> int:
        chamadas.append({"arquivos": arquivos, **kwargs})
        return CODIGO_SUCESSO

    monkeypatch.setattr(modulo_tui, "executar_conversao", conversao_falsa)
    console, _ = _console()

    codigo = modulo_tui.executar_tui(
        console=console,
        idioma="en",
        voz="af_heart",
        velocidade="1.0",
        arquivos=["a.md"],
        sim=True,
    )

    assert codigo == CODIGO_SUCESSO
    assert [nome for nome, _ in prompt.chamadas] == ["select"]
    assert "agora" in prompt.chamadas[0][1]["message"]
    assert chamadas[0]["idioma"].chave == "en"
    assert chamadas[0]["voz"] == "af_heart"
    assert chamadas[0]["arquivos"] == [(entrada / "a.md").resolve()]


def test_tui_preserva_voz_fornecida_ao_escolher_idioma(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    entrada = _preparar_entrada(tmp_path)
    monkeypatch.setenv("INPUT_DIR", str(entrada))
    monkeypatch.setenv("OUTPUT_DIR", str(tmp_path / "output"))
    prompt = InquirerFalso(idiomas=["en"], vozes=[])
    monkeypatch.setattr(modulo_tui, "inquirer", prompt)
    chamadas: list[dict[str, Any]] = []

    def conversao_falsa(arquivos: object, **kwargs: Any) -> int:
        chamadas.append({"arquivos": arquivos, **kwargs})
        return CODIGO_SUCESSO

    monkeypatch.setattr(modulo_tui, "executar_conversao", conversao_falsa)
    console, _ = _console()

    codigo = modulo_tui.executar_tui(
        console=console,
        voz="af_heart",
        velocidade="1.0",
        arquivos=["a.md"],
        sim=True,
    )

    assert codigo == CODIGO_SUCESSO
    assert [nome for nome, _ in prompt.chamadas] == ["select", "select"]
    assert chamadas[0]["voz"] == "af_heart"


def test_selecao_voz_rotula_genero_e_limita_ingles_a_tres(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    prompt = InquirerFalso(vozes=["af_bella"])
    monkeypatch.setattr(modulo_tui, "inquirer", prompt)

    voz = modulo_tui._selecionar_voz(obter_idioma("en"), "af_heart")

    assert voz == "af_bella"
    dados = prompt.chamadas[0][1]
    assert dados["default"] == "af_heart"
    assert [escolha["value"] for escolha in dados["choices"]] == [
        "af_heart",
        "af_bella",
        "am_onyx",
    ]
    assert [escolha["name"] for escolha in dados["choices"]] == [
        "Feminina — af_heart (padrão)",
        "Feminina — af_bella",
        "Masculina — am_onyx",
    ]


def test_selecao_velocidade_oferece_presets(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    prompt = InquirerFalso(velocidades=["1.25"])
    monkeypatch.setattr(modulo_tui, "inquirer", prompt)

    velocidade = modulo_tui._selecionar_velocidade(1.0)

    assert velocidade == 1.25
    dados = prompt.chamadas[0][1]
    assert prompt.chamadas[0][0] == "select"
    assert dados["default"] == "1.0"
    assert [escolha["name"] for escolha in dados["choices"]] == [
        "0,75",
        "1,0",
        "1,25",
        "1,5",
        "2,0",
        "Personalizado",
    ]
    assert [escolha["value"] for escolha in dados["choices"]] == [
        "0.75",
        "1.0",
        "1.25",
        "1.5",
        "2.0",
        modulo_tui.VELOCIDADE_PERSONALIZADA,
    ]


def test_selecao_velocidade_personalizada_abre_campo_texto(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    prompt = InquirerFalso(
        velocidades=[modulo_tui.VELOCIDADE_PERSONALIZADA],
        texto="1,1",
    )
    monkeypatch.setattr(modulo_tui, "inquirer", prompt)

    velocidade = modulo_tui._selecionar_velocidade(1.1)

    assert velocidade == 1.1
    assert prompt.chamadas[0][1]["default"] == (
        modulo_tui.VELOCIDADE_PERSONALIZADA
    )
    assert prompt.chamadas[1][0] == "text"
    assert "personalizada" in prompt.chamadas[1][1]["message"].lower()
    assert prompt.chamadas[1][1]["default"] == "1,1"


def test_tui_cancelamento_na_confirmacao_nao_converte(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    entrada = _preparar_entrada(tmp_path)
    monkeypatch.setenv("INPUT_DIR", str(entrada))
    prompt = InquirerFalso(
        idiomas=["pt-br"],
        vozes=["pf_dora"],
        arquivos=["a.md"],
        confirmar=False,
    )
    monkeypatch.setattr(modulo_tui, "inquirer", prompt)
    chamadas: list[dict[str, Any]] = []

    def conversao_falsa(arquivos: object, **kwargs: Any) -> int:
        chamadas.append({"arquivos": arquivos, **kwargs})
        return CODIGO_SUCESSO

    monkeypatch.setattr(modulo_tui, "executar_conversao", conversao_falsa)
    console, saida = _console()

    codigo = modulo_tui.executar_tui(console=console)

    assert codigo == CODIGO_SUCESSO
    assert chamadas == []
    assert "Conversão cancelada." in saida.getvalue()


def test_tui_ctrl_c_no_prompt_retorna_130_sem_traceback(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    entrada = _preparar_entrada(tmp_path)
    monkeypatch.setenv("INPUT_DIR", str(entrada))
    prompt = InquirerFalso(
        idiomas=["pt-br"],
        vozes=["pf_dora"],
        arquivos=["a.md"],
        interromper_select=True,
    )
    monkeypatch.setattr(modulo_tui, "inquirer", prompt)
    console, saida = _console()

    codigo = modulo_tui.executar_tui(console=console)

    assert codigo == CODIGO_INTERROMPIDO
    texto = saida.getvalue()
    assert "cancelada" in texto
    assert "Traceback" not in texto


def test_tui_sem_arquivos_retorna_sucesso(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    entrada = tmp_path / "input"
    entrada.mkdir()
    monkeypatch.setenv("INPUT_DIR", str(entrada))
    console, saida = _console()

    codigo = modulo_tui.executar_tui(
        console=console,
        idioma="pt-br",
        voz="pf_dora",
        velocidade="1.0",
        sim=True,
    )

    assert codigo == CODIGO_SUCESSO
    assert "Nenhum arquivo Markdown" in saida.getvalue()


def test_tui_sem_selecao_retorna_sucesso(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    entrada = _preparar_entrada(tmp_path)
    monkeypatch.setenv("INPUT_DIR", str(entrada))
    prompt = InquirerFalso(
        idiomas=["pt-br"],
        vozes=["pf_dora"],
        arquivos=[],
        confirmar=True,
    )
    monkeypatch.setattr(modulo_tui, "inquirer", prompt)
    console, saida = _console()

    codigo = modulo_tui.executar_tui(console=console)

    assert codigo == CODIGO_SUCESSO
    assert "Nenhum arquivo selecionado." in saida.getvalue()


def test_tui_sessao_converte_outros_arquivos_com_mesma_configuracao(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    entrada = _preparar_entrada(tmp_path)
    monkeypatch.setenv("INPUT_DIR", str(entrada))
    monkeypatch.setenv("OUTPUT_DIR", str(tmp_path / "output"))
    prompt = InquirerFalso(
        idiomas=["pt-br"],
        vozes=["pf_dora"],
        texto="1.0",
        sequencia_arquivos=[["a.md"], ["sub/b.md"]],
        acoes=["converter", "sair"],
    )
    monkeypatch.setattr(modulo_tui, "inquirer", prompt)
    chamadas: list[dict[str, Any]] = []

    def conversao_falsa(arquivos: object, **kwargs: Any) -> int:
        chamadas.append({"arquivos": arquivos, **kwargs})
        return CODIGO_SUCESSO

    monkeypatch.setattr(modulo_tui, "executar_conversao", conversao_falsa)
    console, _ = _console()

    codigo = modulo_tui.executar_tui(console=console)

    assert codigo == CODIGO_SUCESSO
    assert len(chamadas) == 2
    assert chamadas[0]["arquivos"] == [(entrada / "a.md").resolve()]
    assert chamadas[1]["arquivos"] == [(entrada / "sub" / "b.md").resolve()]
    assert chamadas[0]["sessao"] is chamadas[1]["sessao"]
    assert chamadas[0]["idioma"].chave == "pt-br"
    assert chamadas[1]["idioma"].chave == "pt-br"
    assert chamadas[0]["voz"] == "pf_dora"
    assert chamadas[1]["voz"] == "pf_dora"
    assert chamadas[0]["velocidade"] == 1.0
    assert chamadas[1]["velocidade"] == 1.0
    menus = [
        kwargs
        for nome, kwargs in prompt.chamadas
        if nome == "select" and "agora" in kwargs.get("message", "")
    ]
    assert len(menus) == 2
    assert [nome for nome, _ in prompt.chamadas].count("checkbox") == 2


def test_tui_alterar_configuracoes_pergunta_novamente(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    entrada = _preparar_entrada(tmp_path)
    monkeypatch.setenv("INPUT_DIR", str(entrada))
    monkeypatch.setenv("OUTPUT_DIR", str(tmp_path / "output"))
    prompt = InquirerFalso(
        idiomas=["pt-br", "en"],
        vozes=["pf_dora", "af_heart"],
        velocidades=["1.0", "1.25"],
        sequencia_arquivos=[["a.md"], ["sub/b.md"]],
        acoes=["configurar", "sair"],
    )
    monkeypatch.setattr(modulo_tui, "inquirer", prompt)
    chamadas: list[dict[str, Any]] = []

    def conversao_falsa(arquivos: object, **kwargs: Any) -> int:
        chamadas.append({"arquivos": arquivos, **kwargs})
        return CODIGO_SUCESSO

    monkeypatch.setattr(modulo_tui, "executar_conversao", conversao_falsa)
    console, _ = _console()

    codigo = modulo_tui.executar_tui(console=console)

    assert codigo == CODIGO_SUCESSO
    assert len(chamadas) == 2
    assert chamadas[0]["idioma"].chave == "pt-br"
    assert chamadas[0]["voz"] == "pf_dora"
    assert chamadas[0]["velocidade"] == 1.0
    assert chamadas[1]["idioma"].chave == "en"
    assert chamadas[1]["voz"] == "af_heart"
    assert chamadas[1]["velocidade"] == 1.25
    assert chamadas[0]["sessao"] is chamadas[1]["sessao"]
    assert [nome for nome, _ in prompt.chamadas].count("text") == 0
    assert [nome for nome, _ in prompt.chamadas].count("checkbox") == 2


def test_selecao_arquivos_marca_apenas_pendentes_e_mostra_metadados(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    entrada = _preparar_entrada(tmp_path)
    saida = tmp_path / "output"
    saida.mkdir()
    (entrada / "convertido.md").write_text("Já convertido", encoding="utf-8")
    (saida / "convertido.mp3").write_bytes(b"mp3")
    monkeypatch.setenv("OUTPUT_DIR", str(saida))
    prompt = InquirerFalso(
        arquivos=["a.md"],
        modos=["pendentes"],
    )
    monkeypatch.setattr(modulo_tui, "inquirer", prompt)

    selecionados = modulo_tui._selecionar_arquivos(
        entrada,
        saida,
        1.0,
    )

    assert selecionados == [(entrada / "a.md").resolve()]
    modos_kwargs = prompt.chamadas[0][1]
    assert modos_kwargs["default"] == "pendentes"
    nomes_modos = [
        escolha["name"] for escolha in modos_kwargs["choices"]
    ]
    assert any("Pendentes (2)" in nome for nome in nomes_modos)
    assert any("Todos (3)" in nome for nome in nomes_modos)
    assert any("Nenhum" in nome for nome in nomes_modos)
    assert any("Filtrar por caminho" in nome for nome in nomes_modos)
    assert modos_kwargs["choices"][-1] == {
        "name": "← Voltar",
        "value": modulo_tui.MODO_VOLTAR,
    }

    checkbox_kwargs = prompt.chamadas[1][1]
    rotulos = {
        escolha["value"]: escolha["name"]
        for escolha in checkbox_kwargs["choices"]
    }
    habilitados = {
        escolha["value"]
        for escolha in checkbox_kwargs["choices"]
        if escolha["enabled"]
    }
    assert habilitados == {"a.md", "sub/b.md"}
    assert checkbox_kwargs["default"] == "a.md"
    assert "B" in rotulos["a.md"]
    assert "~" in rotulos["a.md"]
    assert "já convertido" not in rotulos["convertido.md"]
    assert "pendente" not in rotulos["convertido.md"]
    assert "~" in rotulos["convertido.md"]
    assert checkbox_kwargs["choices"][-1] == {
        "name": "← Voltar",
        "value": modulo_tui.MODO_VOLTAR,
        "enabled": False,
    }


def test_selecao_arquivos_mostra_apenas_tamanho_e_tempo(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    entrada = tmp_path / "input"
    (entrada / "a").mkdir(parents=True)
    (entrada / "b").mkdir(parents=True)
    (entrada / "a" / "texto.md").write_text("A", encoding="utf-8")
    (entrada / "b" / "texto.md").write_text("B", encoding="utf-8")
    saida = tmp_path / "output"
    saida.mkdir()
    monkeypatch.setenv("OUTPUT_DIR", str(saida))
    prompt = InquirerFalso(
        arquivos=["a/texto.md", "b/texto.md"],
        modos=["todos"],
    )
    monkeypatch.setattr(modulo_tui, "inquirer", prompt)

    selecionados = modulo_tui._selecionar_arquivos(entrada, saida, 1.0)

    assert selecionados == [
        (entrada / "a" / "texto.md").resolve(),
        (entrada / "b" / "texto.md").resolve(),
    ]
    checkbox_kwargs = prompt.chamadas[1][1]
    assert {
        escolha["value"]
        for escolha in checkbox_kwargs["choices"]
        if escolha["enabled"]
    } == {"a/texto.md", "b/texto.md"}
    rotulos = {
        escolha["value"]: escolha["name"]
        for escolha in checkbox_kwargs["choices"]
        if escolha["value"] != modulo_tui.MODO_VOLTAR
    }
    for relativo, rotulo in rotulos.items():
        assert rotulo.startswith(f"{relativo} · ")
        assert "colisão" not in rotulo
        assert "pendente" not in rotulo
        assert "já convertido" not in rotulo
        assert "~" in rotulo


def test_selecao_arquivos_permite_nenhum_e_filtro_por_caminho(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    entrada = _preparar_entrada(tmp_path)
    saida = tmp_path / "output"
    saida.mkdir()
    monkeypatch.setenv("OUTPUT_DIR", str(saida))

    prompt = InquirerFalso(
        arquivos=["sub/b.md"],
        modos=["filtrar", "pendentes"],
        texto="sub",
    )
    monkeypatch.setattr(modulo_tui, "inquirer", prompt)
    selecionados = modulo_tui._selecionar_arquivos(
        entrada,
        saida,
        1.0,
    )
    assert selecionados == [(entrada / "sub" / "b.md").resolve()]
    modos_com_filtro = prompt.chamadas[2][1]
    assert 'filtro: "sub"' in modos_com_filtro["message"]
    checkbox_kwargs = prompt.chamadas[3][1]
    assert [
        escolha["value"] for escolha in checkbox_kwargs["choices"]
    ] == ["sub/b.md", modulo_tui.MODO_VOLTAR]
    assert [
        escolha["enabled"] for escolha in checkbox_kwargs["choices"]
    ] == [True, False]

    prompt_nenhum = InquirerFalso(
        arquivos=[],
        modos=["nenhum"],
    )
    monkeypatch.setattr(modulo_tui, "inquirer", prompt_nenhum)
    assert (
        modulo_tui._selecionar_arquivos(entrada, saida, 1.0) == []
    )
    assert not any(
        escolha["enabled"]
        for escolha in prompt_nenhum.chamadas[1][1]["choices"]
    )


def test_selecao_arquivos_oferece_voltar_em_todos_os_modos(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    entrada = _preparar_entrada(tmp_path)
    saida = tmp_path / "output"
    saida.mkdir()
    monkeypatch.setenv("OUTPUT_DIR", str(saida))
    prompt = InquirerFalso(
        modos=["pendentes", "todos", "nenhum", "pendentes"],
        sequencia_arquivos=[
            [modulo_tui.MODO_VOLTAR],
            [modulo_tui.MODO_VOLTAR],
            [modulo_tui.MODO_VOLTAR],
            ["a.md"],
        ],
    )
    monkeypatch.setattr(modulo_tui, "inquirer", prompt)

    selecionados = modulo_tui._selecionar_arquivos(
        entrada,
        saida,
        1.0,
    )

    assert selecionados == [(entrada / "a.md").resolve()]
    checkboxes = [
        dados
        for nome, dados in prompt.chamadas
        if nome == "checkbox"
    ]
    assert len(checkboxes) == 4
    assert len(checkboxes[0]["choices"]) == 3
    assert len(checkboxes[1]["choices"]) == 3
    assert len(checkboxes[2]["choices"]) == 3
    assert len(checkboxes[3]["choices"]) == 3
    for dados in checkboxes:
        assert dados["choices"][-1] == {
            "name": "← Voltar",
            "value": modulo_tui.MODO_VOLTAR,
            "enabled": False,
        }


def test_selecao_arquivos_voltar_no_modo_retorna_none(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    entrada = _preparar_entrada(tmp_path)
    saida = tmp_path / "output"
    saida.mkdir()
    monkeypatch.setenv("OUTPUT_DIR", str(saida))
    prompt = InquirerFalso(modos=[modulo_tui.MODO_VOLTAR])
    monkeypatch.setattr(modulo_tui, "inquirer", prompt)

    assert (
        modulo_tui._selecionar_arquivos(entrada, saida, 1.0) is None
    )
    modos_kwargs = prompt.chamadas[0][1]
    assert modos_kwargs["choices"][-1] == {
        "name": "← Voltar",
        "value": modulo_tui.MODO_VOLTAR,
    }


def test_selecao_arquivos_filtro_vazio_volta_ao_modo(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    entrada = _preparar_entrada(tmp_path)
    saida = tmp_path / "output"
    saida.mkdir()
    monkeypatch.setenv("OUTPUT_DIR", str(saida))
    prompt = InquirerFalso(
        arquivos=["a.md"],
        modos=["filtrar", "pendentes"],
        texto="",
    )
    monkeypatch.setattr(modulo_tui, "inquirer", prompt)

    selecionados = modulo_tui._selecionar_arquivos(
        entrada,
        saida,
        1.0,
    )

    assert selecionados == [(entrada / "a.md").resolve()]
    assert "vazio volta" in prompt.chamadas[1][1]["message"]
    assert "Modo de seleção" in prompt.chamadas[2][1]["message"]


def test_tui_voltar_da_selecao_reabre_configuracao(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    entrada = _preparar_entrada(tmp_path)
    monkeypatch.setenv("INPUT_DIR", str(entrada))
    monkeypatch.setenv("OUTPUT_DIR", str(tmp_path / "output"))
    prompt = InquirerFalso(
        idiomas=["pt-br", "en"],
        vozes=["pf_dora", "af_heart"],
        velocidades=["1.0", "1.25"],
        modos=[modulo_tui.MODO_VOLTAR, "pendentes"],
        arquivos=["a.md"],
        acoes=["sair"],
    )
    monkeypatch.setattr(modulo_tui, "inquirer", prompt)
    chamadas: list[dict[str, Any]] = []

    def conversao_falsa(arquivos: object, **kwargs: Any) -> int:
        chamadas.append({"arquivos": arquivos, **kwargs})
        return CODIGO_SUCESSO

    monkeypatch.setattr(modulo_tui, "executar_conversao", conversao_falsa)
    console, _ = _console()

    codigo = modulo_tui.executar_tui(console=console)

    assert codigo == CODIGO_SUCESSO
    assert len(chamadas) == 1
    assert chamadas[0]["idioma"].chave == "en"
    assert chamadas[0]["voz"] == "af_heart"
    assert chamadas[0]["velocidade"] == 1.25
    assert chamadas[0]["arquivos"] == [(entrada / "a.md").resolve()]
    assert [nome for nome, _ in prompt.chamadas].count("text") == 0
    assert [nome for nome, _ in prompt.chamadas].count("checkbox") == 1


def test_tui_repassa_interrupcao_da_conversao(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    entrada = _preparar_entrada(tmp_path)
    monkeypatch.setenv("INPUT_DIR", str(entrada))
    monkeypatch.setenv("OUTPUT_DIR", str(tmp_path / "output"))

    def conversao_falsa(arquivos: object, **kwargs: Any) -> int:
        return CODIGO_INTERROMPIDO

    monkeypatch.setattr(modulo_tui, "executar_conversao", conversao_falsa)
    console, saida = _console()

    codigo = modulo_tui.executar_tui(
        console=console,
        idioma="pt-br",
        voz="pf_dora",
        velocidade="1.0",
        arquivos=["a.md"],
        sim=True,
    )

    assert codigo == CODIGO_INTERROMPIDO
    assert "Traceback" not in saida.getvalue()
