"""Testes da CLI, da integração com a fila e do resumo em português."""

from __future__ import annotations

from io import StringIO
from pathlib import Path
from typing import Any

import pytest
from rich.console import Console

import app.cli as modulo_cli
from app.cli import (
    SessaoConversao,
    criar_parser,
    executar_conversao,
    exibir_resumo,
    main,
    resolver_arquivos,
)
from app.configuracao import Configuracao
from app.fila import (
    CODIGO_FALHAS,
    CODIGO_INTERROMPIDO,
    CODIGO_SUCESSO,
    ConflitoSaida,
    Fila,
    ResultadoArquivo,
    ResultadoFila,
    StatusArquivo,
)
from app.estagios import EstagioConversao
from app.idiomas import obter_idioma

DIRETORIO_CONFIG = Path(__file__).resolve().parents[1] / "config"


class ProgressoFalso:
    def __init__(self, console: Console) -> None:
        self.console = console
        self.total = 0
        self.iniciado = False
        self.parado = False
        self.eventos: list[tuple[str, object]] = []

    def iniciar(self, total: int) -> None:
        self.total = total
        self.iniciado = True

    def ao_inicio_arquivo(
        self,
        entrada: Path,
        indice: int,
        total: int,
        total_trechos: int,
    ) -> None:
        self.eventos.append(
            ("inicio", (entrada, indice, total, total_trechos))
        )

    def ao_progresso_trecho(
        self,
        entrada: Path,
        atual: int,
        total: int,
    ) -> None:
        self.eventos.append(("trecho", (entrada, atual, total)))

    def ao_resultado(self, resultado: ResultadoArquivo) -> None:
        self.eventos.append(("resultado", resultado))

    def ao_estagio(self, estagio: EstagioConversao) -> None:
        self.eventos.append(("estagio", estagio))

    def parar(self) -> None:
        self.parado = True


class FilaFalsa:
    def __init__(
        self,
        resultado: ResultadoFila | None = None,
        erro: BaseException | None = None,
        **kwargs: Any,
    ) -> None:
        self.resultado = resultado
        self.erro = erro
        self.kwargs = kwargs
        self.arquivos: list[Path] = []

    def processar(self, arquivos: list[Path]) -> ResultadoFila:
        self.arquivos = list(arquivos)
        if self.erro is not None:
            raise self.erro

        assert self.resultado is not None
        for item in self.resultado.resultados:
            self.kwargs["ao_progresso"](item)
        return self.resultado


def _resultado(*itens: ResultadoArquivo, relatorio: Path | None = None, interrompido: bool = False) -> ResultadoFila:
    return ResultadoFila(
        tuple(itens),
        relatorio,
        interrompido=interrompido,
    )


def _conversao(entrada: Path) -> ResultadoArquivo:
    return ResultadoArquivo(
        entrada,
        entrada.with_suffix(".mp3"),
        StatusArquivo.CONVERTIDO,
    )


def _console() -> tuple[Console, StringIO]:
    arquivo = StringIO()
    return (
        Console(file=arquivo, force_terminal=False, no_color=True),
        arquivo,
    )


def _fabrica_fila(
    resultado: ResultadoFila | None = None,
    erro: BaseException | None = None,
) -> tuple[Any, list[FilaFalsa]]:
    criadas: list[FilaFalsa] = []

    def fabrica(**kwargs: Any) -> FilaFalsa:
        fila = FilaFalsa(resultado=resultado, erro=erro, **kwargs)
        criadas.append(fila)
        return fila

    return fabrica, criadas


def _fabrica_progresso() -> tuple[Any, list[ProgressoFalso]]:
    criadas: list[ProgressoFalso] = []

    def fabrica(console: Console) -> ProgressoFalso:
        progresso = ProgressoFalso(console)
        criadas.append(progresso)
        return progresso

    return fabrica, criadas


def test_executar_conversao_integra_barras_e_resumo(tmp_path: Path) -> None:
    entrada = tmp_path / "entrada" / "texto.md"
    entrada.parent.mkdir(parents=True)
    entrada.write_text("Conteúdo", encoding="utf-8")
    console, saida = _console()
    resultado = _resultado(_conversao(entrada))
    fabrica_fila, filas = _fabrica_fila(resultado)
    fabrica_progresso, progressos = _fabrica_progresso()

    codigo = executar_conversao(
        [entrada],
        idioma=obter_idioma("pt-br"),
        voz="pf_dora",
        velocidade=1.0,
        console=console,
        diretorio_saida=tmp_path / "saida",
        diretorio_config=DIRETORIO_CONFIG,
        fabrica_fila=fabrica_fila,
        fabrica_progresso=fabrica_progresso,
    )

    assert codigo == CODIGO_SUCESSO
    assert filas[0].arquivos == [entrada]
    assert progressos[0].iniciado is True
    assert progressos[0].total == 1
    assert progressos[0].parado is True
    assert progressos[0].eventos[0][0] == "resultado"
    texto = saida.getvalue()
    assert "Resumo da conversão" in texto
    assert "Concluídos: 1" in texto
    assert str(entrada) in texto
    assert "Pulados: 0" in texto
    assert "Falhas: 0" in texto


def test_sessao_reutiliza_fila_e_atualiza_barra_de_cada_execucao(
    tmp_path: Path,
) -> None:
    entrada = tmp_path / "entrada" / "texto.md"
    entrada.parent.mkdir(parents=True)
    entrada.write_text("Conteúdo", encoding="utf-8")
    console, _ = _console()
    resultado = _resultado(_conversao(entrada))
    fabrica_fila, filas = _fabrica_fila(resultado)
    fabrica_progresso, progressos = _fabrica_progresso()
    sessao = SessaoConversao(fabrica_fila=fabrica_fila)

    for _ in range(2):
        codigo = executar_conversao(
            [entrada],
            idioma=obter_idioma("pt-br"),
            voz="pf_dora",
            velocidade=1.0,
            console=console,
            diretorio_saida=tmp_path / "saida",
            diretorio_config=DIRETORIO_CONFIG,
            fabrica_fila=fabrica_fila,
            fabrica_progresso=fabrica_progresso,
            sessao=sessao,
        )
        assert codigo == CODIGO_SUCESSO

    assert len(filas) == 1
    assert len(progressos) == 2
    assert progressos[0].iniciado is True
    assert progressos[0].parado is True
    assert progressos[1].iniciado is True
    assert progressos[1].parado is True
    assert progressos[1].eventos[0][0] == "resultado"


class FilaComEstagios(FilaFalsa):
    def processar(self, arquivos: list[Path]) -> ResultadoFila:
        self.kwargs["ao_estagio"](EstagioConversao.CARREGANDO_MODELO)
        return super().processar(arquivos)


def test_executar_conversao_encaminha_estagios_para_barra(
    tmp_path: Path,
) -> None:
    entrada = tmp_path / "entrada" / "texto.md"
    entrada.parent.mkdir(parents=True)
    entrada.write_text("Conteúdo", encoding="utf-8")
    console, _ = _console()
    resultado = _resultado(_conversao(entrada))
    fabrica_progresso, progressos = _fabrica_progresso()

    def fabrica_fila(**kwargs: Any) -> FilaComEstagios:
        return FilaComEstagios(resultado=resultado, **kwargs)

    codigo = executar_conversao(
        [entrada],
        idioma=obter_idioma("pt-br"),
        voz="pf_dora",
        velocidade=1.0,
        console=console,
        diretorio_saida=tmp_path / "saida",
        diretorio_config=DIRETORIO_CONFIG,
        fabrica_fila=fabrica_fila,
        fabrica_progresso=fabrica_progresso,
    )

    assert codigo == CODIGO_SUCESSO
    assert progressos[0].eventos[0] == (
        "estagio",
        EstagioConversao.CARREGANDO_MODELO,
    )


def test_sessao_encaminha_estagios_para_barra_atual(
    tmp_path: Path,
) -> None:
    entrada = tmp_path / "entrada" / "texto.md"
    entrada.parent.mkdir(parents=True)
    entrada.write_text("Conteúdo", encoding="utf-8")
    console, _ = _console()
    resultado = _resultado(_conversao(entrada))
    fabrica_progresso, progressos = _fabrica_progresso()

    def fabrica_fila(**kwargs: Any) -> FilaComEstagios:
        return FilaComEstagios(resultado=resultado, **kwargs)

    sessao = SessaoConversao(fabrica_fila=fabrica_fila)
    codigo = executar_conversao(
        [entrada],
        idioma=obter_idioma("pt-br"),
        voz="pf_dora",
        velocidade=1.0,
        console=console,
        diretorio_saida=tmp_path / "saida",
        diretorio_config=DIRETORIO_CONFIG,
        fabrica_progresso=fabrica_progresso,
        sessao=sessao,
    )

    assert codigo == CODIGO_SUCESSO
    assert progressos[0].eventos[0] == (
        "estagio",
        EstagioConversao.CARREGANDO_MODELO,
    )


def test_sessao_cria_fila_quando_configuracao_muda(
    tmp_path: Path,
) -> None:
    entrada = tmp_path / "entrada" / "texto.md"
    entrada.parent.mkdir(parents=True)
    entrada.write_text("Conteúdo", encoding="utf-8")
    console, _ = _console()
    resultado = _resultado(_conversao(entrada))
    fabrica_fila, filas = _fabrica_fila(resultado)
    fabrica_progresso, _ = _fabrica_progresso()
    sessao = SessaoConversao(fabrica_fila=fabrica_fila)

    def rodar(voz: str) -> None:
        executar_conversao(
            [entrada],
            idioma=obter_idioma("pt-br"),
            voz=voz,
            velocidade=1.0,
            console=console,
            diretorio_saida=tmp_path / "saida",
            diretorio_config=DIRETORIO_CONFIG,
            fabrica_fila=fabrica_fila,
            fabrica_progresso=fabrica_progresso,
            sessao=sessao,
        )

    rodar("pf_dora")
    rodar("pf_dora")
    assert len(filas) == 1

    rodar("pm_alex")
    assert len(filas) == 2

    rodar("pf_dora")
    assert len(filas) == 2


def test_resumo_mostra_origens_de_duplicados(tmp_path: Path) -> None:
    primeiro = tmp_path / "entrada" / "a" / "texto.md"
    segundo = tmp_path / "entrada" / "b" / "texto.md"
    saida_mp3 = tmp_path / "saida" / "texto.mp3"
    conflito = ConflitoSaida(saida_mp3, primeiro, segundo)
    resultado = _resultado(
        _conversao(primeiro),
        ResultadoArquivo(
            segundo,
            saida_mp3,
            StatusArquivo.PULADO_DUPLICADO,
            "pulado (nome de saída já existe): o .mp3 não foi alterado.",
            conflito,
        ),
    )
    console, arquivo = _console()

    exibir_resumo(console, resultado)

    texto = arquivo.getvalue()
    assert "Pulados: 1" in texto
    assert "Origem anterior:" in texto
    assert str(primeiro) in texto
    assert "Origem duplicada:" in texto
    assert str(segundo) in texto
    assert ".mp3 não foi alterado" in texto


def test_resumo_mostra_falhas_e_relatorio(tmp_path: Path) -> None:
    entrada = tmp_path / "falha.md"
    relatorio = tmp_path / "falhas.txt"
    resultado = _resultado(
        ResultadoArquivo(
            entrada,
            None,
            StatusArquivo.FALHOU,
            "Falha simulada.",
        ),
        relatorio=relatorio,
    )
    console, arquivo = _console()

    exibir_resumo(console, resultado)

    texto = arquivo.getvalue()
    assert "Falhas: 1" in texto
    assert "Falha simulada." in texto
    assert "Relatório de falhas:" in texto
    assert str(relatorio) in texto


def test_interrupcao_generica_na_fila_mostra_resumo_parcial(
    tmp_path: Path,
) -> None:
    entrada = tmp_path / "entrada.md"
    console, arquivo = _console()
    fabrica_fila, _ = _fabrica_fila(erro=KeyboardInterrupt())
    fabrica_progresso, progressos = _fabrica_progresso()

    codigo = executar_conversao(
        [entrada],
        idioma=obter_idioma("pt-br"),
        voz="pf_dora",
        velocidade=1.0,
        console=console,
        diretorio_saida=tmp_path / "saida",
        diretorio_config=DIRETORIO_CONFIG,
        fabrica_fila=fabrica_fila,
        fabrica_progresso=fabrica_progresso,
    )

    assert codigo == CODIGO_INTERROMPIDO
    assert progressos[0].parado is True
    texto = arquivo.getvalue()
    assert "Resumo parcial:" in texto
    assert "pendente" in texto
    assert "Traceback" not in texto


def test_interrupcao_durante_carga_do_modelo_sem_traceback(
    tmp_path: Path,
) -> None:
    entrada = tmp_path / "entrada" / "texto.md"
    entrada.parent.mkdir(parents=True)
    entrada.write_text("Conteúdo para sintetizar.", encoding="utf-8")
    console, arquivo = _console()

    class SintetizadorInterrompido:
        def sintetizar_trechos(self, trechos: object, **kwargs: object) -> object:
            raise KeyboardInterrupt

    def fabrica_sintetizador(
        configuracao: Configuracao,
        voz: str | None = None,
        velocidade: float = 1.0,
        ao_estagio: object = None,
    ) -> SintetizadorInterrompido:
        return SintetizadorInterrompido()

    def fabrica_fila(**kwargs: Any) -> Fila:
        kwargs["diretorio_saida"] = tmp_path / "saida"
        kwargs["diretorio_config"] = DIRETORIO_CONFIG
        kwargs["fabrica_sintetizador"] = fabrica_sintetizador
        kwargs["salvar_mp3"] = lambda audio, destino: Path(destino)
        return Fila(**kwargs)

    fabrica_progresso, progressos = _fabrica_progresso()

    codigo = executar_conversao(
        [entrada],
        idioma=obter_idioma("pt-br"),
        voz="pf_dora",
        velocidade=1.0,
        console=console,
        diretorio_saida=tmp_path / "saida",
        diretorio_config=DIRETORIO_CONFIG,
        fabrica_fila=fabrica_fila,
        fabrica_progresso=fabrica_progresso,
    )

    assert codigo == CODIGO_INTERROMPIDO
    assert progressos[0].parado is True
    texto = arquivo.getvalue()
    assert "Pendentes: 1" in texto
    assert "Convertido" not in texto
    assert "Traceback" not in texto
    assert not (tmp_path / "saida" / "texto.mp3").exists()


def test_main_files_relativo_ao_input_dir(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    entrada_dir = tmp_path / "input"
    arquivo = entrada_dir / "sub" / "texto.md"
    arquivo.parent.mkdir(parents=True)
    arquivo.write_text("Conteúdo", encoding="utf-8")
    monkeypatch.setenv("INPUT_DIR", str(entrada_dir))
    monkeypatch.setenv("OUTPUT_DIR", str(tmp_path / "output"))
    monkeypatch.setenv("CONFIG_DIR", str(DIRETORIO_CONFIG))
    console, saida = _console()
    resultado = _resultado(_conversao(arquivo.resolve()))
    fabrica_fila, filas = _fabrica_fila(resultado)
    fabrica_progresso, _ = _fabrica_progresso()

    codigo = main(
        ["--files", "sub/texto.md", "--yes"],
        console=console,
        fabrica_fila=fabrica_fila,
        fabrica_progresso=fabrica_progresso,
    )

    assert codigo == CODIGO_SUCESSO
    assert filas[0].arquivos == [arquivo.resolve()]
    assert "Concluídos: 1" in saida.getvalue()


def test_main_rejeita_files_absoluto(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    entrada_dir = tmp_path / "input"
    arquivo = entrada_dir / "texto.md"
    arquivo.parent.mkdir(parents=True)
    arquivo.write_text("Conteúdo", encoding="utf-8")
    monkeypatch.setenv("INPUT_DIR", str(entrada_dir))
    console, saida = _console()

    codigo = main(
        ["--files", str(arquivo), "--yes"],
        console=console,
    )

    assert codigo == CODIGO_FALHAS
    assert "relativo" in saida.getvalue()
    assert "Traceback" not in saida.getvalue()


def test_main_sem_arquivos_retorna_sucesso(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("INPUT_DIR", str(tmp_path / "entrada"))
    (tmp_path / "entrada").mkdir()
    console, saida = _console()

    codigo = main(["--cli", "--yes"], console=console)

    assert codigo == CODIGO_SUCESSO
    assert "Nenhum arquivo Markdown" in saida.getvalue()


def test_main_tui_sem_terminal_retorna_erro(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(modulo_cli, "_tem_terminal_interativo", lambda: False)
    console, saida = _console()

    codigo = main(["--tui"], console=console)

    assert codigo == CODIGO_FALHAS
    assert "terminal interativo" in saida.getvalue()


def test_main_tui_com_terminal_chama_tui(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(modulo_cli, "_tem_terminal_interativo", lambda: True)
    chamadas: list[dict[str, object]] = []

    def tui_falsa(**kwargs: object) -> int:
        chamadas.append(kwargs)
        return CODIGO_SUCESSO

    monkeypatch.setattr("app.tui.executar_tui", tui_falsa)
    console, _ = _console()

    codigo = main(["--tui", "--idioma", "en"], console=console)

    assert codigo == CODIGO_SUCESSO
    assert chamadas[0]["idioma"] == "en"
    assert chamadas[0]["arquivos"] is None


def test_main_yes_suprime_confirmacao(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("INPUT_DIR", str(tmp_path))
    (tmp_path / "texto.md").write_text("Conteúdo", encoding="utf-8")
    monkeypatch.setenv("CONFIG_DIR", str(DIRETORIO_CONFIG))
    monkeypatch.setattr(modulo_cli, "_tem_terminal_interativo", lambda: True)

    def confirmar_nao_deveria(*args: object, **kwargs: object) -> bool:
        raise AssertionError("A confirmação não deveria ser chamada.")

    monkeypatch.setattr(modulo_cli.Confirm, "ask", confirmar_nao_deveria)
    console, _ = _console()
    resultado = _resultado(_conversao((tmp_path / "texto.md").resolve()))
    fabrica_fila, _ = _fabrica_fila(resultado)
    fabrica_progresso, _ = _fabrica_progresso()

    codigo = main(
        ["--cli", "--yes"],
        console=console,
        fabrica_fila=fabrica_fila,
        fabrica_progresso=fabrica_progresso,
    )

    assert codigo == CODIGO_SUCESSO


def test_main_cancelamento_no_preflight_nao_processa(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("INPUT_DIR", str(tmp_path))
    (tmp_path / "texto.md").write_text("Conteúdo", encoding="utf-8")
    monkeypatch.setattr(modulo_cli, "_tem_terminal_interativo", lambda: True)
    monkeypatch.setattr(modulo_cli.Confirm, "ask", lambda *a, **k: False)
    console, _ = _console()
    fabrica_fila, filas = _fabrica_fila(_resultado())

    codigo = main(
        ["--cli"],
        console=console,
        fabrica_fila=fabrica_fila,
    )

    assert codigo == CODIGO_SUCESSO
    assert filas == []


def test_parser_aceita_alias_e_velocidade() -> None:
    parser = criar_parser()
    args = parser.parse_args(
        ["--files", "a.md", "--idioma", "en", "--speed", "1,25"]
    )

    assert args.arquivos == [["a.md"]]
    assert args.idioma == "en"
    assert args.velocidade == "1,25"


def test_resolver_arquivos_usa_raiz_informada(tmp_path: Path) -> None:
    arquivo = tmp_path / "sub" / "texto.md"
    arquivo.parent.mkdir()
    arquivo.write_text("Conteúdo", encoding="utf-8")

    assert resolver_arquivos(["sub/texto.md"], tmp_path) == [arquivo.resolve()]
