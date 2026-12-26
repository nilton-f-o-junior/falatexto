"""Testes da fila, com sintetizador e gravação falsos.

Os testes não carregam o Kokoro nem chamam o ffmpeg. A fila recebe fábricas
substitutas para verificar a orquestração, o cache por idioma, a tolerância a
falhas, os nomes duplicados, a interrupção por ``Ctrl+C`` e o relatório
``falhas.txt``.
"""

from __future__ import annotations

from collections.abc import Iterable
from pathlib import Path
from typing import Any

import numpy as np
import pytest

from app.chunking import Trecho
from app.configuracao import Configuracao
from app.erros import ErroGravacao
from app.estagios import CallbackEstagio, EstagioConversao
from app.fila import (
    CODIGO_FALHAS,
    CODIGO_INTERROMPIDO,
    CODIGO_SUCESSO,
    MENSAGEM_PENDENTE,
    MENSAGEM_PULADO_DUPLICADO,
    MENSAGEM_PULADO_EXISTENTE,
    NOME_ARQUIVO_FALHAS,
    ConflitoSaida,
    Fila,
    ResumoFila,
    ResultadoFila,
    StatusArquivo,
    processar_fila,
)

DIRETORIO_CONFIG = Path(__file__).resolve().parents[1] / "config"


class SintetizadorFalso:
    """Registra os trechos e permite simular uma falha de síntese."""

    def __init__(
        self,
        configuracao: Configuracao,
        voz: str | None = None,
        velocidade: float = 1.0,
        falhar_em: str | None = None,
        ao_estagio: CallbackEstagio | None = None,
    ) -> None:
        self.configuracao = configuracao
        self.voz = voz
        self.velocidade = velocidade
        self.falhar_em = falhar_em
        self.ao_estagio = ao_estagio
        self.modelo_carregado = False
        self.chamadas: list[tuple[Trecho, ...]] = []
        self.trechos: list[Trecho] = []

    def carregar_modelo(self) -> None:
        if self.modelo_carregado:
            return
        self.modelo_carregado = True
        if self.ao_estagio is not None:
            self.ao_estagio(EstagioConversao.CARREGANDO_MODELO)

    def sintetizar_trechos(
        self,
        trechos: Iterable[Trecho],
        *,
        ao_progresso: Any = None,
    ) -> np.ndarray:
        lista = tuple(trechos)
        self.chamadas.append(lista)
        self.trechos.extend(lista)

        for indice, _ in enumerate(lista, start=1):
            if ao_progresso is not None:
                ao_progresso(indice, len(lista))

        if self.falhar_em is not None and any(
            self.falhar_em in trecho.texto for trecho in lista
        ):
            raise RuntimeError("falha simulada\nsegunda linha")

        return np.array([0.1, 0.2], dtype=np.float32)


class FabricaSintetizadores:
    """Cria um sintetizador falso por idioma e guarda as instâncias."""

    def __init__(self, falhar_em: str | None = None) -> None:
        self.falhar_em = falhar_em
        self.criacoes: list[str] = []
        self.instancias: list[SintetizadorFalso] = []

    def __call__(
        self,
        configuracao: Configuracao,
        voz: str | None = None,
        velocidade: float = 1.0,
        ao_estagio: CallbackEstagio | None = None,
    ) -> SintetizadorFalso:
        self.criacoes.append(configuracao.idioma.chave)
        instancia = SintetizadorFalso(
            configuracao,
            voz=voz,
            velocidade=velocidade,
            falhar_em=self.falhar_em,
            ao_estagio=ao_estagio,
        )
        self.instancias.append(instancia)
        return instancia


class SalvarFalso:
    """Grava um MP3 fictício e permite simular falha ou interrupção."""

    def __init__(
        self,
        falhar_em: str | None = None,
        interromper_em: str | None = None,
    ) -> None:
        self.falhar_em = falhar_em
        self.interromper_em = interromper_em
        self.chamadas: list[Path] = []

    def __call__(self, audio: object, destino: str | Path) -> Path:
        caminho = Path(destino)
        self.chamadas.append(caminho)

        if self.falhar_em is not None and self.falhar_em in caminho.name:
            raise ErroGravacao(f"Falha simulada ao gravar {caminho.name}.")

        if self.interromper_em is not None and self.interromper_em in caminho.name:
            temporario = caminho.parent / f".{caminho.stem}-andamento.mp3"
            temporario.write_bytes(b"PARCIAL")
            raise KeyboardInterrupt

        caminho.write_bytes(b"MP3")
        return caminho


@pytest.fixture
def fabrica() -> FabricaSintetizadores:
    return FabricaSintetizadores()


@pytest.fixture
def salvar() -> SalvarFalso:
    return SalvarFalso()


def criar_fila(
    tmp_path: Path,
    *,
    fabrica: FabricaSintetizadores | None = None,
    salvar: SalvarFalso | None = None,
    **configuracoes: Any,
) -> Fila:
    return Fila(
        diretorio_saida=tmp_path / "saida",
        diretorio_config=DIRETORIO_CONFIG,
        fabrica_sintetizador=fabrica or FabricaSintetizadores(),
        salvar_mp3=salvar or SalvarFalso(),
        **configuracoes,
    )


def criar_markdown(caminho: Path, texto: str) -> Path:
    caminho.parent.mkdir(parents=True, exist_ok=True)
    caminho.write_text(texto, encoding="utf-8")
    return caminho


def test_converte_markdown_e_grava_mp3(
    tmp_path: Path,
    fabrica: FabricaSintetizadores,
    salvar: SalvarFalso,
) -> None:
    entrada = criar_markdown(
        tmp_path / "entrada" / "texto.md",
        "# Título\n\nOlá, mundo!",
    )
    saida = tmp_path / "saida"
    saida.mkdir()
    relatorio_antigo = saida / NOME_ARQUIVO_FALHAS
    relatorio_antigo.write_text("falha antiga", encoding="utf-8")
    fila = criar_fila(tmp_path, fabrica=fabrica, salvar=salvar)

    resultado = fila.processar([entrada])

    assert isinstance(resultado, ResultadoFila)
    assert resultado.total == 1
    item = resultado.resultados[0]
    assert item.status is StatusArquivo.CONVERTIDO
    assert item.saida == saida / "texto.mp3"
    assert item.saida is not None
    assert item.saida.read_bytes() == b"MP3"
    assert resultado.concluidos == (item,)
    assert resultado.convertidos == (item,)
    assert resultado.pulados == ()
    assert resultado.falhas == ()
    assert resultado.pendentes == ()
    assert resultado.sucesso is True
    assert resultado.codigo_saida == CODIGO_SUCESSO
    assert resultado.relatorio_falhas is None
    assert not relatorio_antigo.exists()
    assert isinstance(resultado.resumo, ResumoFila)
    assert resultado.resumo.concluidos == (item,)
    assert fabrica.criacoes == ["pt-br"]
    assert len(fabrica.instancias) == 1
    assert fabrica.instancias[0].chamadas
    assert "Título" in fabrica.instancias[0].chamadas[0][0].texto
    assert salvar.chamadas == [saida / "texto.mp3"]


def test_pula_mp3_existente_sem_carregar_configuracao_nem_sintetizador(
    tmp_path: Path,
    fabrica: FabricaSintetizadores,
    salvar: SalvarFalso,
) -> None:
    entrada = criar_markdown(tmp_path / "entrada" / "texto.md", "Conteúdo")
    saida = tmp_path / "saida"
    saida.mkdir()
    mp3 = saida / "texto.mp3"
    mp3.write_bytes(b"ANTIGO")

    chamadas_config: list[tuple[object, ...]] = []

    def fabrica_configuracao(*args: object) -> Configuracao:
        chamadas_config.append(args)
        raise AssertionError("A configuração não deveria ser carregada.")

    fila = criar_fila(
        tmp_path,
        fabrica=fabrica,
        salvar=salvar,
        fabrica_configuracao=fabrica_configuracao,
    )

    resultado = fila.processar([entrada])

    item = resultado.resultados[0]
    assert item.status is StatusArquivo.PULADO_EXISTENTE
    assert item.status is StatusArquivo.IGNORADO
    assert item.mensagem == MENSAGEM_PULADO_EXISTENTE
    assert item.pulado is True
    assert item.pulado_existente is True
    assert item.pulado_duplicado is False
    assert resultado.pulados == (item,)
    assert resultado.pulados_existentes == (item,)
    assert resultado.ignorados == (item,)
    assert resultado.pulados_duplicados == ()
    assert resultado.codigo_saida == CODIGO_SUCESSO
    assert mp3.read_bytes() == b"ANTIGO"
    assert resultado.relatorio_falhas is None
    assert chamadas_config == []
    assert fabrica.criacoes == []
    assert salvar.chamadas == []


def test_continua_apos_falha_e_registra_relatorio(
    tmp_path: Path,
    fabrica: FabricaSintetizadores,
    salvar: SalvarFalso,
) -> None:
    bom = criar_markdown(tmp_path / "entrada" / "bom.md", "Bom texto.")
    vazio = criar_markdown(tmp_path / "entrada" / "vazio.md", " \n\t ")
    outro = criar_markdown(tmp_path / "entrada" / "outro.md", "Outro texto.")
    fila = criar_fila(tmp_path, fabrica=fabrica, salvar=salvar)

    resultado = fila.processar([bom, vazio, outro])

    assert [item.status for item in resultado.resultados] == [
        StatusArquivo.CONVERTIDO,
        StatusArquivo.FALHOU,
        StatusArquivo.CONVERTIDO,
    ]
    assert resultado.total == 3
    assert len(resultado.concluidos) == 2
    assert resultado.pulados == ()
    assert len(resultado.falhas) == 1
    assert resultado.pendentes == ()
    assert resultado.sucesso is False
    assert resultado.codigo_saida == CODIGO_FALHAS
    assert resultado.resumo.concluidos == resultado.concluidos
    assert resultado.resumo.falhas == resultado.falhas

    assert resultado.relatorio_falhas is not None
    linhas = resultado.relatorio_falhas.read_text(encoding="utf-8").splitlines()
    assert len(linhas) == 1
    assert linhas[0].startswith("vazio.md — ")
    assert "não tem texto falado" in linhas[0]
    assert vazio.as_posix() not in linhas[0]
    assert not (tmp_path / "saida" / "vazio.mp3").exists()
    assert (tmp_path / "saida" / "bom.mp3").is_file()
    assert (tmp_path / "saida" / "outro.mp3").is_file()


def test_falha_de_sintese_nao_interrompe_e_mensagem_fica_em_uma_linha(
    tmp_path: Path,
    salvar: SalvarFalso,
) -> None:
    fabrica = FabricaSintetizadores(falhar_em="quebrar")
    quebra = criar_markdown(tmp_path / "entrada" / "quebra.md", "quebrar")
    funciona = criar_markdown(tmp_path / "entrada" / "funciona.md", "funciona")
    fila = criar_fila(tmp_path, fabrica=fabrica, salvar=salvar)

    resultado = fila.processar([quebra, funciona])

    assert [item.status for item in resultado.resultados] == [
        StatusArquivo.FALHOU,
        StatusArquivo.CONVERTIDO,
    ]
    assert resultado.codigo_saida == CODIGO_FALHAS
    assert len(fabrica.instancias) == 1
    assert len(fabrica.instancias[0].chamadas) == 2
    assert salvar.chamadas == [tmp_path / "saida" / "funciona.mp3"]

    assert resultado.relatorio_falhas is not None
    linhas = resultado.relatorio_falhas.read_text(encoding="utf-8").splitlines()
    assert len(linhas) == 1
    assert linhas[0].startswith("quebra.md — ")
    assert "falha simulada segunda linha" in linhas[0]
    assert "Erro inesperado (RuntimeError)" in linhas[0]


def test_falha_ao_gravar_mp3_nao_interrompe(
    tmp_path: Path,
    fabrica: FabricaSintetizadores,
) -> None:
    falha = criar_markdown(tmp_path / "entrada" / "falha.md", "Falha")
    bom = criar_markdown(tmp_path / "entrada" / "bom.md", "Bom")
    salvar = SalvarFalso(falhar_em="falha.mp3")
    fila = criar_fila(tmp_path, fabrica=fabrica, salvar=salvar)

    resultado = fila.processar([falha, bom])

    assert [item.status for item in resultado.resultados] == [
        StatusArquivo.FALHOU,
        StatusArquivo.CONVERTIDO,
    ]
    assert "Falha simulada ao gravar falha.mp3" in (
        resultado.resultados[0].mensagem or ""
    )
    assert resultado.codigo_saida == CODIGO_FALHAS
    assert (tmp_path / "saida" / "bom.mp3").is_file()
    assert resultado.relatorio_falhas is not None
    assert resultado.relatorio_falhas.read_text(encoding="utf-8").startswith(
        "falha.md — "
    )


def test_saida_e_plana_para_markdown_em_subdiretorio(
    tmp_path: Path,
    fabrica: FabricaSintetizadores,
    salvar: SalvarFalso,
) -> None:
    entrada = criar_markdown(
        tmp_path / "entrada" / "sub" / "pasta.md",
        "Texto em subpasta.",
    )
    fila = criar_fila(tmp_path, fabrica=fabrica, salvar=salvar)

    resultado = fila.processar([entrada])

    item = resultado.resultados[0]
    assert item.status is StatusArquivo.CONVERTIDO
    assert item.saida == tmp_path / "saida" / "pasta.mp3"
    assert (tmp_path / "saida" / "pasta.mp3").is_file()
    assert not (tmp_path / "saida" / "sub").exists()
    assert resultado.relatorio_falhas is None


def test_colisao_de_nome_base_pula_o_segundo_com_origens(
    tmp_path: Path,
    fabrica: FabricaSintetizadores,
    salvar: SalvarFalso,
) -> None:
    primeiro = criar_markdown(
        tmp_path / "entrada" / "a" / "texto.md",
        "Primeiro",
    )
    segundo = criar_markdown(
        tmp_path / "entrada" / "b" / "texto.md",
        "Segundo",
    )
    fila = criar_fila(tmp_path, fabrica=fabrica, salvar=salvar)

    resultado = fila.processar([primeiro, segundo])

    assert [item.status for item in resultado.resultados] == [
        StatusArquivo.CONVERTIDO,
        StatusArquivo.PULADO_DUPLICADO,
    ]
    duplicado = resultado.resultados[1]
    assert duplicado.mensagem == MENSAGEM_PULADO_DUPLICADO
    assert duplicado.pulado is True
    assert duplicado.pulado_duplicado is True
    assert resultado.pulados == (duplicado,)
    assert resultado.pulados_duplicados == (duplicado,)
    assert resultado.pulados_existentes == ()
    assert len(salvar.chamadas) == 1
    assert (tmp_path / "saida" / "texto.mp3").read_bytes() == b"MP3"
    assert resultado.relatorio_falhas is None

    assert len(resultado.duplicados) == 1
    conflito = resultado.duplicados[0]
    assert isinstance(conflito, ConflitoSaida)
    assert conflito.saida == tmp_path / "saida" / "texto.mp3"
    assert conflito.origem_anterior == primeiro.resolve()
    assert conflito.origem_duplicada == segundo.resolve()
    assert duplicado.conflito is conflito
    assert resultado.resumo.duplicados == (conflito,)
    assert resultado.resumo.pulados_duplicados == (duplicado,)


def test_colisao_apos_mp3_existente_tambem_e_duplicada(
    tmp_path: Path,
    fabrica: FabricaSintetizadores,
    salvar: SalvarFalso,
) -> None:
    primeiro = criar_markdown(tmp_path / "entrada" / "a" / "texto.md", "A")
    segundo = criar_markdown(tmp_path / "entrada" / "b" / "texto.md", "B")
    saida = tmp_path / "saida"
    saida.mkdir()
    mp3 = saida / "texto.mp3"
    mp3.write_bytes(b"ANTIGO")
    fila = criar_fila(tmp_path, fabrica=fabrica, salvar=salvar)

    resultado = fila.processar([primeiro, segundo])

    assert [item.status for item in resultado.resultados] == [
        StatusArquivo.PULADO_EXISTENTE,
        StatusArquivo.PULADO_DUPLICADO,
    ]
    conflito = resultado.duplicados[0]
    assert conflito.origem_anterior == primeiro.resolve()
    assert conflito.origem_duplicada == segundo.resolve()
    assert mp3.read_bytes() == b"ANTIGO"


def test_caminho_relativo_e_resolvido_contra_diretorio_de_entrada(
    tmp_path: Path,
    fabrica: FabricaSintetizadores,
    salvar: SalvarFalso,
) -> None:
    entrada = tmp_path / "entrada"
    criar_markdown(entrada / "texto.md", "Conteúdo")
    fila = criar_fila(
        tmp_path,
        fabrica=fabrica,
        salvar=salvar,
        diretorio_entrada=entrada,
    )

    resultado = fila.processar("texto.md")

    assert resultado.resultados[0].status is StatusArquivo.CONVERTIDO
    assert resultado.resultados[0].entrada == (entrada / "texto.md").resolve()


def test_reutiliza_sintetizador_por_idioma(
    tmp_path: Path,
    fabrica: FabricaSintetizadores,
    salvar: SalvarFalso,
) -> None:
    pt1 = criar_markdown(tmp_path / "entrada" / "pt1.md", "Primeiro")
    pt2 = criar_markdown(tmp_path / "entrada" / "pt2.md", "Segundo")
    en1 = criar_markdown(tmp_path / "entrada" / "en1.md", "First")
    en2 = criar_markdown(tmp_path / "entrada" / "en2.md", "Second")
    fila = criar_fila(tmp_path, fabrica=fabrica, salvar=salvar)

    fila.processar([pt1, pt2])
    assert fabrica.criacoes == ["pt-br"]
    assert len(fabrica.instancias[0].chamadas) == 2

    fila.processar([en1], idioma="en")
    assert fabrica.criacoes == ["pt-br", "en"]
    assert len(fabrica.instancias[1].chamadas) == 1

    fila.processar([en2], idioma="en")
    assert fabrica.criacoes == ["pt-br", "en"]
    assert len(fabrica.instancias[1].chamadas) == 2


def test_callback_recebe_cada_resultado(
    tmp_path: Path,
    fabrica: FabricaSintetizadores,
    salvar: SalvarFalso,
) -> None:
    bom = criar_markdown(tmp_path / "entrada" / "bom.md", "Bom")
    vazio = criar_markdown(tmp_path / "entrada" / "vazio.md", "")
    progressos: list[StatusArquivo] = []

    fila = criar_fila(
        tmp_path,
        fabrica=fabrica,
        salvar=salvar,
        ao_progresso=lambda resultado: progressos.append(resultado.status),
    )
    fila.processar([bom, vazio])

    assert progressos == [StatusArquivo.CONVERTIDO, StatusArquivo.FALHOU]


def test_fila_emite_inicio_e_progresso_por_trecho(
    tmp_path: Path,
    fabrica: FabricaSintetizadores,
    salvar: SalvarFalso,
) -> None:
    entrada = criar_markdown(
        tmp_path / "entrada" / "progresso.md",
        "Primeiro. Segundo.",
    )
    inicios: list[tuple[Path, int, int, int]] = []
    trechos: list[tuple[Path, int, int]] = []
    resultados: list[ResultadoArquivo] = []
    fila = criar_fila(
        tmp_path,
        fabrica=fabrica,
        salvar=salvar,
        ao_inicio_arquivo=lambda *args: inicios.append(args),
        ao_progresso_trecho=lambda *args: trechos.append(args),
        ao_progresso=resultados.append,
    )

    resultado = fila.processar([entrada])

    assert inicios == [(entrada.resolve(), 1, 1, 2)]
    assert trechos == [
        (entrada.resolve(), 1, 2),
        (entrada.resolve(), 2, 2),
    ]
    assert resultados == [resultado.resultados[0]]


def test_fila_emite_estagios_de_conversao(
    tmp_path: Path,
    fabrica: FabricaSintetizadores,
    salvar: SalvarFalso,
) -> None:
    primeiro = criar_markdown(tmp_path / "entrada" / "primeiro.md", "Um.")
    segundo = criar_markdown(tmp_path / "entrada" / "segundo.md", "Dois.")
    estagios: list[EstagioConversao] = []
    fila = criar_fila(
        tmp_path,
        fabrica=fabrica,
        salvar=salvar,
        ao_estagio=estagios.append,
    )

    resultado = fila.processar([primeiro, segundo])

    assert resultado.sucesso is True
    assert estagios == [
        EstagioConversao.LENDO,
        EstagioConversao.CARREGANDO_MODELO,
        EstagioConversao.SINTETIZANDO,
        EstagioConversao.GRAVANDO,
        EstagioConversao.LENDO,
        EstagioConversao.SINTETIZANDO,
        EstagioConversao.GRAVANDO,
    ]


def test_fila_vazia_nao_cria_relatorio(
    tmp_path: Path,
    fabrica: FabricaSintetizadores,
    salvar: SalvarFalso,
) -> None:
    fila = criar_fila(tmp_path, fabrica=fabrica, salvar=salvar)

    resultado = fila.processar([])

    assert resultado.total == 0
    assert resultado.resultados == ()
    assert resultado.sucesso is True
    assert resultado.codigo_saida == CODIGO_SUCESSO
    assert resultado.relatorio_falhas is None
    assert not (tmp_path / "saida" / NOME_ARQUIVO_FALHAS).exists()
    assert fabrica.criacoes == []
    assert salvar.chamadas == []


def test_falhas_txt_e_removido_quando_nao_ha_falhas(
    tmp_path: Path,
    fabrica: FabricaSintetizadores,
    salvar: SalvarFalso,
) -> None:
    entrada = criar_markdown(tmp_path / "entrada" / "bom.md", "Bom")
    saida = tmp_path / "saida"
    saida.mkdir()
    antigo = saida / NOME_ARQUIVO_FALHAS
    antigo.write_text("relatório antigo", encoding="utf-8")
    fila = criar_fila(tmp_path, fabrica=fabrica, salvar=salvar)

    resultado = fila.processar([entrada])

    assert resultado.relatorio_falhas is None
    assert not antigo.exists()


def test_arquivo_inexistente_e_extensao_invalida_viram_falhas(
    tmp_path: Path,
    fabrica: FabricaSintetizadores,
    salvar: SalvarFalso,
) -> None:
    nao_existe = tmp_path / "entrada" / "nao_existe.md"
    texto = criar_markdown(tmp_path / "entrada" / "texto.txt", "Não é Markdown")
    fila = criar_fila(tmp_path, fabrica=fabrica, salvar=salvar)

    resultado = fila.processar([nao_existe, texto])

    assert [item.status for item in resultado.resultados] == [
        StatusArquivo.FALHOU,
        StatusArquivo.FALHOU,
    ]
    assert "não encontrado" in (resultado.resultados[0].mensagem or "")
    assert "extensão .md" in (resultado.resultados[1].mensagem or "")
    assert resultado.codigo_saida == CODIGO_FALHAS
    assert resultado.relatorio_falhas is not None
    linhas = resultado.relatorio_falhas.read_text(encoding="utf-8").splitlines()
    assert len(linhas) == 2
    assert linhas[0].startswith("nao_existe.md — ")
    assert linhas[1].startswith("texto.txt — ")


def test_saida_existente_como_diretorio_vira_falha(
    tmp_path: Path,
    fabrica: FabricaSintetizadores,
    salvar: SalvarFalso,
) -> None:
    entrada = criar_markdown(tmp_path / "entrada" / "texto.md", "Conteúdo")
    conflito = tmp_path / "saida" / "texto.mp3"
    conflito.mkdir(parents=True)
    fila = criar_fila(tmp_path, fabrica=fabrica, salvar=salvar)

    resultado = fila.processar([entrada])

    item = resultado.resultados[0]
    assert item.status is StatusArquivo.FALHOU
    assert "não é um arquivo" in (item.mensagem or "")
    assert resultado.codigo_saida == CODIGO_FALHAS
    assert salvar.chamadas == []
    assert resultado.relatorio_falhas is not None


def test_arquivo_com_encoding_invalido_vira_falha(
    tmp_path: Path,
    fabrica: FabricaSintetizadores,
    salvar: SalvarFalso,
) -> None:
    entrada = tmp_path / "entrada" / "invalido.md"
    entrada.parent.mkdir(parents=True)
    entrada.write_bytes(b"\xff\xfe\x00")
    fila = criar_fila(tmp_path, fabrica=fabrica, salvar=salvar)

    resultado = fila.processar([entrada])

    item = resultado.resultados[0]
    assert item.status is StatusArquivo.FALHOU
    assert "UTF-8" in (item.mensagem or "")
    assert resultado.codigo_saida == CODIGO_FALHAS
    assert resultado.relatorio_falhas is not None
    assert resultado.relatorio_falhas.read_text(
        encoding="utf-8"
    ).startswith("invalido.md — ")


def test_processar_none_lista_markdown_da_entrada(
    tmp_path: Path,
    fabrica: FabricaSintetizadores,
    salvar: SalvarFalso,
) -> None:
    entrada = tmp_path / "entrada"
    criar_markdown(entrada / "b.md", "B")
    criar_markdown(entrada / "a.md", "A")
    criar_markdown(entrada / ".oculto.md", "Oculto")
    criar_markdown(entrada / "audios_gerados" / "ignorar.md", "Ignorar")
    criar_markdown(entrada / "sub" / "c.md", "C")
    fila = criar_fila(
        tmp_path,
        fabrica=fabrica,
        salvar=salvar,
        diretorio_entrada=entrada,
    )

    resultado = fila.processar()

    assert [item.entrada.name for item in resultado.resultados] == [
        "a.md",
        "b.md",
        "c.md",
    ]
    assert all(item.convertido for item in resultado.resultados)
    assert resultado.codigo_saida == CODIGO_SUCESSO
    assert resultado.relatorio_falhas is None


def test_interrupcao_devolve_resultado_parcial_e_remove_temporario(
    tmp_path: Path,
    fabrica: FabricaSintetizadores,
) -> None:
    primeiro = criar_markdown(tmp_path / "entrada" / "primeiro.md", "Primeiro")
    segundo = criar_markdown(tmp_path / "entrada" / "segundo.md", "Segundo")
    terceiro = criar_markdown(tmp_path / "entrada" / "terceiro.md", "Terceiro")
    salvar = SalvarFalso(interromper_em="segundo.mp3")
    fila = criar_fila(tmp_path, fabrica=fabrica, salvar=salvar)

    resultado = fila.processar([primeiro, segundo, terceiro])

    assert resultado.interrompido is True
    assert resultado.codigo_saida == CODIGO_INTERROMPIDO
    assert resultado.sucesso is False
    assert resultado.total == 3
    assert [item.entrada.name for item in resultado.concluidos] == [
        "primeiro.md"
    ]
    assert resultado.pulados == ()
    assert resultado.falhas == ()
    assert [item.entrada.name for item in resultado.pendentes] == [
        "segundo.md",
        "terceiro.md",
    ]
    assert all(
        item.status is StatusArquivo.PENDENTE
        and item.mensagem == MENSAGEM_PENDENTE
        for item in resultado.pendentes
    )
    assert resultado.resumo.concluidos == resultado.concluidos
    assert resultado.resumo.pendentes == resultado.pendentes
    assert resultado.relatorio_falhas is None

    saida = tmp_path / "saida"
    assert (saida / "primeiro.mp3").is_file()
    assert not (saida / "segundo.mp3").exists()
    assert not (saida / "segundo-andamento.mp3").exists()
    assert not (saida / ".segundo-andamento.mp3").exists()
    assert not (saida / "terceiro.mp3").exists()
    assert salvar.chamadas == [saida / "primeiro.mp3", saida / "segundo.mp3"]


def test_processar_fila_atalho(
    tmp_path: Path,
    fabrica: FabricaSintetizadores,
    salvar: SalvarFalso,
) -> None:
    entrada = criar_markdown(tmp_path / "entrada" / "atalho.md", "Atalho")
    resultado = processar_fila(
        entrada,
        diretorio_saida=tmp_path / "saida",
        diretorio_config=DIRETORIO_CONFIG,
        fabrica_sintetizador=fabrica,
        salvar_mp3=salvar,
    )

    assert resultado.total == 1
    assert resultado.resultados[0].status is StatusArquivo.CONVERTIDO
    assert resultado.codigo_saida == CODIGO_SUCESSO
    assert resultado.relatorio_falhas is None


def test_constantes_de_codigo_de_saida() -> None:
    assert CODIGO_SUCESSO == 0
    assert CODIGO_FALHAS == 1
    assert CODIGO_INTERROMPIDO == 130
