"""Fila de conversão de arquivos Markdown em MP3.

A fila processa os arquivos em ordem, pula os MP3 que já existem e isola
falhas por arquivo: um erro em um Markdown não interrompe os demais. Nomes de
saída duplicados são detectados e o segundo arquivo é pulado sem sobrescrever o
MP3 do primeiro.

``falhas.txt`` só existe quando há falhas; quando não há, um relatório antigo é
removido. Uma instância de :class:`Sintetizador` é mantida em cache por idioma
e reutilizada durante a fila. A camada de CLI/TUI (Etapa 7) transforma o
resultado em código de saída e exibe o resumo.
"""

from __future__ import annotations

import os
import tempfile
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from enum import Enum
from pathlib import Path

from .audio import salvar_mp3 as salvar_mp3_padrao
from .caminhos import (
    caminho_saida_mp3,
    diretorio_entrada_padrao,
    diretorio_saida_padrao,
    e_arquivo_markdown,
    garantir_diretorio_saida,
    listar_markdown,
)
from .chunking import dividir_em_trechos
from .cleaner import limpar_markdown, limpar_simbolos
from .configuracao import Configuracao, carregar_configuracao
from .erros import (
    ErroAplicacao,
    ErroArquivoNaoEncontrado,
    ErroEncoding,
    ErroExtensaoInvalida,
    ErroGravacao,
    ErroLeitura,
    ErroSaida,
    ErroTextoVazio,
)
from .estagios import CallbackEstagio, EstagioConversao
from .idiomas import Idioma, obter_idioma
from .normalizer import normalizar
from .tts import Sintetizador

NOME_ARQUIVO_FALHAS = "falhas.txt"

CODIGO_SUCESSO = 0
CODIGO_FALHAS = 1
CODIGO_INTERROMPIDO = 130

MENSAGEM_PULADO_EXISTENTE = (
    "pulado (já existe): o .mp3 não foi alterado."
)
MENSAGEM_PULADO_DUPLICADO = (
    "pulado (nome de saída já existe): o .mp3 não foi alterado."
)
MENSAGEM_PENDENTE = "pendente: não processado por interrupção."

FabricaConfiguracao = Callable[..., Configuracao]
FabricaSintetizador = Callable[..., Sintetizador]
SalvarMP3 = Callable[[object, str | Path], Path]
InicioArquivo = Callable[[Path, int, int, int], None]
ProgressoTrechoArquivo = Callable[[Path, int, int], None]


class StatusArquivo(str, Enum):
    """Situação final de um arquivo dentro da fila."""

    CONVERTIDO = "convertido"
    PULADO_EXISTENTE = "pulado (já existe)"
    PULADO_DUPLICADO = "pulado (nome de saída já existe)"
    FALHOU = "falhou"
    PENDENTE = "pendente"

    # Compatibilidade com o nome usado na primeira versão da fila.
    IGNORADO = "pulado (já existe)"


@dataclass(frozen=True, slots=True)
class ConflitoSaida:
    """Dois arquivos de origem disputando o mesmo nome plano de saída."""

    saida: Path
    origem_anterior: Path
    origem_duplicada: Path


@dataclass(frozen=True, slots=True)
class ResultadoArquivo:
    """Resultado do processamento de um único Markdown."""

    entrada: Path
    saida: Path | None
    status: StatusArquivo
    mensagem: str | None = None
    conflito: ConflitoSaida | None = None

    @property
    def convertido(self) -> bool:
        return self.status is StatusArquivo.CONVERTIDO

    @property
    def pulado(self) -> bool:
        return self.status in {
            StatusArquivo.PULADO_EXISTENTE,
            StatusArquivo.PULADO_DUPLICADO,
        }

    @property
    def pulado_existente(self) -> bool:
        return self.status is StatusArquivo.PULADO_EXISTENTE

    @property
    def pulado_duplicado(self) -> bool:
        return self.status is StatusArquivo.PULADO_DUPLICADO

    # Nome mantido para compatibilidade com a versão anterior da fila.
    @property
    def ignorado(self) -> bool:
        return self.pulado_existente

    @property
    def falhou(self) -> bool:
        return self.status is StatusArquivo.FALHOU

    @property
    def pendente(self) -> bool:
        return self.status is StatusArquivo.PENDENTE


@dataclass(frozen=True, slots=True)
class ResumoFila:
    """Grupos finais da fila para exibição na CLI/TUI."""

    concluidos: tuple[ResultadoArquivo, ...]
    pulados: tuple[ResultadoArquivo, ...]
    falhas: tuple[ResultadoArquivo, ...]
    pendentes: tuple[ResultadoArquivo, ...]

    @property
    def pulados_existentes(self) -> tuple[ResultadoArquivo, ...]:
        return tuple(item for item in self.pulados if item.pulado_existente)

    @property
    def pulados_duplicados(self) -> tuple[ResultadoArquivo, ...]:
        return tuple(item for item in self.pulados if item.pulado_duplicado)

    @property
    def duplicados(self) -> tuple[ConflitoSaida, ...]:
        return tuple(
            item.conflito
            for item in self.pulados
            if item.conflito is not None
        )


@dataclass(frozen=True, slots=True)
class ResultadoFila:
    """Resultado agregado de uma execução da fila."""

    resultados: tuple[ResultadoArquivo, ...]
    relatorio_falhas: Path | None
    interrompido: bool = False

    @property
    def total(self) -> int:
        return len(self.resultados)

    @property
    def concluidos(self) -> tuple[ResultadoArquivo, ...]:
        return tuple(item for item in self.resultados if item.convertido)

    @property
    def convertidos(self) -> tuple[ResultadoArquivo, ...]:
        return self.concluidos

    @property
    def pulados(self) -> tuple[ResultadoArquivo, ...]:
        return tuple(item for item in self.resultados if item.pulado)

    @property
    def pulados_existentes(self) -> tuple[ResultadoArquivo, ...]:
        return tuple(item for item in self.resultados if item.pulado_existente)

    @property
    def pulados_duplicados(self) -> tuple[ResultadoArquivo, ...]:
        return tuple(item for item in self.resultados if item.pulado_duplicado)

    @property
    def ignorados(self) -> tuple[ResultadoArquivo, ...]:
        return self.pulados_existentes

    @property
    def falhas(self) -> tuple[ResultadoArquivo, ...]:
        return tuple(item for item in self.resultados if item.falhou)

    @property
    def pendentes(self) -> tuple[ResultadoArquivo, ...]:
        return tuple(item for item in self.resultados if item.pendente)

    @property
    def duplicados(self) -> tuple[ConflitoSaida, ...]:
        return tuple(
            item.conflito
            for item in self.resultados
            if item.conflito is not None
        )

    @property
    def resumo(self) -> ResumoFila:
        return ResumoFila(
            concluidos=self.concluidos,
            pulados=self.pulados,
            falhas=self.falhas,
            pendentes=self.pendentes,
        )

    @property
    def sucesso(self) -> bool:
        return self.codigo_saida == CODIGO_SUCESSO

    @property
    def codigo_saida(self) -> int:
        if self.interrompido or self.pendentes:
            return CODIGO_INTERROMPIDO
        if self.falhas:
            return CODIGO_FALHAS
        return CODIGO_SUCESSO


def _ler_markdown(entrada: Path) -> str:
    try:
        return entrada.read_text(encoding="utf-8-sig")
    except UnicodeDecodeError as exc:
        raise ErroEncoding(
            f"O arquivo não está codificado em UTF-8: {entrada}."
        ) from exc
    except OSError as exc:
        raise ErroLeitura(
            f"Não foi possível ler o arquivo: {entrada} ({exc})."
        ) from exc


def _mensagem_erro(erro: Exception) -> str:
    if isinstance(erro, ErroAplicacao):
        mensagem = str(erro).strip()
        return mensagem or erro.__class__.__name__

    mensagem = str(erro).strip()
    if mensagem:
        return f"Erro inesperado ({erro.__class__.__name__}): {mensagem}"
    return f"Erro inesperado ({erro.__class__.__name__})."


def _motivo_curto(mensagem: str, limite: int = 160) -> str:
    texto = " ".join(mensagem.split())
    if not texto:
        return "falha"
    if len(texto) <= limite:
        return texto
    return f"{texto[: limite - 3].rstrip()}..."


def _escrever_relatorio(
    caminho: Path,
    resultados: tuple[ResultadoArquivo, ...],
) -> Path | None:
    falhas = [resultado for resultado in resultados if resultado.falhou]

    if not falhas:
        try:
            caminho.unlink(missing_ok=True)
        except OSError as exc:
            raise ErroGravacao(
                f"Não foi possível remover o relatório de falhas antigo: "
                f"{caminho} ({exc})."
            ) from exc
        return None

    linhas: list[str] = []
    for resultado in falhas:
        nome = " ".join(resultado.entrada.name.split())
        motivo = _motivo_curto(resultado.mensagem or "falha")
        linhas.append(f"{nome} — {motivo}")

    texto = "".join(f"{linha}\n" for linha in linhas)
    temp: Path | None = None

    try:
        descritor, nome_temp = tempfile.mkstemp(
            prefix=".falhas-",
            suffix=".tmp",
            dir=caminho.parent,
        )
        temp = Path(nome_temp)
        with os.fdopen(descritor, "w", encoding="utf-8") as arquivo:
            arquivo.write(texto)

        os.replace(temp, caminho)
    except OSError as exc:
        raise ErroGravacao(
            f"Não foi possível gravar o relatório de falhas: "
            f"{caminho} ({exc})."
        ) from exc
    finally:
        if temp is not None:
            try:
                temp.unlink(missing_ok=True)
            except OSError:
                pass

    return caminho


class Fila:
    """Processa uma sequência de arquivos com tolerância a falhas."""

    def __init__(
        self,
        *,
        idioma: str | Idioma | Configuracao = "pt-br",
        voz: str | None = None,
        velocidade: float | int | str = 1.0,
        diretorio_entrada: str | Path | None = None,
        diretorio_saida: str | Path | None = None,
        diretorio_config: str | Path | None = None,
        fabrica_configuracao: FabricaConfiguracao = carregar_configuracao,
        fabrica_sintetizador: FabricaSintetizador = Sintetizador,
        salvar_mp3: SalvarMP3 = salvar_mp3_padrao,
        ao_progresso: Callable[[ResultadoArquivo], None] | None = None,
        ao_inicio_arquivo: InicioArquivo | None = None,
        ao_progresso_trecho: ProgressoTrechoArquivo | None = None,
        ao_estagio: CallbackEstagio | None = None,
    ) -> None:
        configuracao_inicial: Configuracao | None = None
        if isinstance(idioma, Configuracao):
            configuracao_inicial = idioma
            idioma = idioma.idioma

        self.idioma: Idioma = obter_idioma(idioma)
        self.voz = voz
        self.velocidade = velocidade
        self.diretorio_entrada = (
            Path(diretorio_entrada).expanduser().resolve()
            if diretorio_entrada is not None
            else diretorio_entrada_padrao().expanduser().resolve()
        )
        self.diretorio_saida = (
            Path(diretorio_saida).expanduser()
            if diretorio_saida is not None
            else diretorio_saida_padrao()
        )
        self.diretorio_config = diretorio_config
        self._configuracao_inicial = configuracao_inicial
        self._fabrica_configuracao = fabrica_configuracao
        self._fabrica_sintetizador = fabrica_sintetizador
        self._salvar_mp3 = salvar_mp3
        self._ao_progresso = ao_progresso
        self._ao_inicio_arquivo = ao_inicio_arquivo
        self._ao_progresso_trecho = ao_progresso_trecho
        self._ao_estagio = ao_estagio
        self._configuracoes: dict[str, Configuracao] = {}
        self._sintetizadores: dict[str, Sintetizador] = {}

    def _notificar_estagio(self, estagio: EstagioConversao) -> None:
        if self._ao_estagio is not None:
            self._ao_estagio(estagio)

    def _obter_configuracao(self, idioma: Idioma) -> Configuracao:
        chave = idioma.chave
        configuracao = self._configuracoes.get(chave)
        if configuracao is not None:
            return configuracao

        if (
            self._configuracao_inicial is not None
            and self._configuracao_inicial.idioma.chave == chave
        ):
            configuracao = self._configuracao_inicial
        else:
            configuracao = self._fabrica_configuracao(
                idioma,
                self.diretorio_config,
            )

        self._configuracoes[chave] = configuracao
        return configuracao

    def _obter_sintetizador(self, configuracao: Configuracao) -> Sintetizador:
        chave = configuracao.idioma.chave
        sintetizador = self._sintetizadores.get(chave)
        if sintetizador is not None:
            return sintetizador

        if self._ao_estagio is None:
            sintetizador = self._fabrica_sintetizador(
                configuracao,
                voz=self.voz,
                velocidade=self.velocidade,
            )
        else:
            sintetizador = self._fabrica_sintetizador(
                configuracao,
                voz=self.voz,
                velocidade=self.velocidade,
                ao_estagio=self._ao_estagio,
            )
        self._sintetizadores[chave] = sintetizador
        return sintetizador

    def _converter(
        self,
        entrada: Path,
        saida: Path,
        idioma: Idioma,
        *,
        indice: int,
        total_arquivos: int,
    ) -> None:
        self._notificar_estagio(EstagioConversao.LENDO)
        configuracao = self._obter_configuracao(idioma)

        texto = limpar_markdown(_ler_markdown(entrada))
        texto = normalizar(texto, configuracao)
        texto = limpar_simbolos(texto, configuracao.simbolos)
        if not texto:
            raise ErroTextoVazio(
                "O arquivo não tem texto falado depois da limpeza e "
                "normalização."
            )

        sintetizador = self._obter_sintetizador(configuracao)
        trechos = dividir_em_trechos(texto, configuracao.pausas)

        if self._ao_inicio_arquivo is not None:
            self._ao_inicio_arquivo(
                entrada,
                indice,
                total_arquivos,
                len(trechos),
            )

        carregar_modelo = getattr(sintetizador, "carregar_modelo", None)
        if callable(carregar_modelo):
            carregar_modelo()

        self._notificar_estagio(EstagioConversao.SINTETIZANDO)
        if self._ao_progresso_trecho is None:
            audio = sintetizador.sintetizar_trechos(trechos)
        else:
            def progresso(atual: int, total: int) -> None:
                self._ao_progresso_trecho(entrada, atual, total)

            audio = sintetizador.sintetizar_trechos(
                trechos,
                ao_progresso=progresso,
            )

        self._notificar_estagio(EstagioConversao.GRAVANDO)
        self._salvar_mp3(audio, saida)

    def _saida_segura(
        self,
        entrada: Path,
        diretorio_saida: Path,
    ) -> Path | None:
        try:
            return caminho_saida_mp3(entrada, diretorio_saida)
        except ErroAplicacao:
            return None

    def _resultado_pendente(
        self,
        entrada: Path,
        diretorio_saida: Path,
    ) -> ResultadoArquivo:
        return ResultadoArquivo(
            entrada,
            self._saida_segura(entrada, diretorio_saida),
            StatusArquivo.PENDENTE,
            MENSAGEM_PENDENTE,
        )

    def _limpar_temporarios(self, saida: Path | None) -> None:
        """Remove um MP3 temporário deixado por uma gravação interrompida."""

        if saida is None:
            return

        prefixo = f".{saida.stem}-"
        try:
            for temporario in saida.parent.iterdir():
                if (
                    not temporario.name.startswith(prefixo)
                    or temporario.suffix != ".mp3"
                ):
                    continue
                try:
                    temporario.unlink(missing_ok=True)
                except OSError:
                    pass
        except OSError:
            pass

    def _processar_arquivo(
        self,
        entrada: Path,
        diretorio_saida: Path,
        idioma: Idioma,
        origens_por_saida: dict[Path, Path],
        *,
        indice: int,
        total_arquivos: int,
    ) -> ResultadoArquivo:
        saida: Path | None = None

        try:
            if not entrada.is_file():
                raise ErroArquivoNaoEncontrado(
                    f"Arquivo de entrada não encontrado: {entrada}."
                )

            if not e_arquivo_markdown(entrada):
                raise ErroExtensaoInvalida(
                    f"O arquivo de entrada deve ter a extensão .md: {entrada}."
                )

            saida = caminho_saida_mp3(entrada, diretorio_saida)
            origem_anterior = origens_por_saida.get(saida)
            if origem_anterior is not None:
                return ResultadoArquivo(
                    entrada,
                    saida,
                    StatusArquivo.PULADO_DUPLICADO,
                    MENSAGEM_PULADO_DUPLICADO,
                    ConflitoSaida(saida, origem_anterior, entrada),
                )

            if saida.exists():
                if not saida.is_file():
                    raise ErroSaida(
                        f"O caminho de saída já existe e não é um arquivo: "
                        f"{saida}."
                    )
                return ResultadoArquivo(
                    entrada,
                    saida,
                    StatusArquivo.PULADO_EXISTENTE,
                    MENSAGEM_PULADO_EXISTENTE,
                )

            self._converter(
                entrada,
                saida,
                idioma,
                indice=indice,
                total_arquivos=total_arquivos,
            )
            return ResultadoArquivo(
                entrada,
                saida,
                StatusArquivo.CONVERTIDO,
            )
        except Exception as exc:
            self._limpar_temporarios(saida)
            return ResultadoArquivo(
                entrada,
                saida,
                StatusArquivo.FALHOU,
                _mensagem_erro(exc),
            )

    def _resolver_entrada(self, caminho: Path) -> Path:
        caminho = caminho.expanduser()
        if not caminho.is_absolute():
            caminho = self.diretorio_entrada / caminho
        return caminho.resolve()

    def processar(
        self,
        arquivos: Iterable[str | Path] | str | Path | None = None,
        *,
        idioma: str | Idioma | None = None,
    ) -> ResultadoFila:
        """Processa os arquivos e devolve o resultado agregado.

        ``arquivos`` pode ser uma sequência de caminhos ou ``None`` para listar
        os Markdown do diretório de entrada. Caminhos relativos são resolvidos
        contra o diretório de entrada. O idioma pode ser trocado por chamada; o
        sintetizador e a configuração de cada idioma são mantidos em cache para
        as chamadas seguintes.

        Em uma interrupção por ``Ctrl+C``, o arquivo atual e os seguintes ficam
        como pendentes, o temporário da gravação em andamento é removido e o
        resultado parcial é devolvido com ``interrompido=True`` e código 130.
        """

        idioma_obj = obter_idioma(idioma if idioma is not None else self.idioma)
        diretorio_saida = garantir_diretorio_saida(self.diretorio_saida)

        if arquivos is None:
            lista = [
                self._resolver_entrada(Path(caminho))
                for caminho in listar_markdown(self.diretorio_entrada)
            ]
        elif isinstance(arquivos, (str, Path)):
            lista = [self._resolver_entrada(Path(arquivos))]
        else:
            lista = [
                self._resolver_entrada(Path(arquivo)) for arquivo in arquivos
            ]

        resultados: list[ResultadoArquivo] = []
        origens_por_saida: dict[Path, Path] = {}
        interrompido = False
        indice = 0

        try:
            for indice, entrada in enumerate(lista):
                resultado = self._processar_arquivo(
                    entrada,
                    diretorio_saida,
                    idioma_obj,
                    origens_por_saida,
                    indice=indice + 1,
                    total_arquivos=len(lista),
                )
                resultados.append(resultado)

                if resultado.saida is not None and (
                    resultado.convertido or resultado.pulado_existente
                ):
                    origens_por_saida.setdefault(
                        resultado.saida,
                        resultado.entrada,
                    )

                if self._ao_progresso is not None:
                    self._ao_progresso(resultado)
        except KeyboardInterrupt:
            interrompido = True
            processados = len(resultados)

            if processados <= indice:
                atual = lista[indice]
                self._limpar_temporarios(
                    self._saida_segura(atual, diretorio_saida)
                )
                resultados.append(
                    self._resultado_pendente(atual, diretorio_saida)
                )
                inicio_pendentes = indice + 1
            else:
                # A interrupção ocorreu depois de o arquivo atual ser
                # concluído, por exemplo dentro do callback de progresso.
                inicio_pendentes = indice + 1

            for entrada in lista[inicio_pendentes:]:
                resultados.append(
                    self._resultado_pendente(entrada, diretorio_saida)
                )

        relatorio = _escrever_relatorio(
            diretorio_saida / NOME_ARQUIVO_FALHAS,
            tuple(resultados),
        )
        return ResultadoFila(
            tuple(resultados),
            relatorio,
            interrompido=interrompido,
        )


def processar_fila(
    arquivos: Iterable[str | Path] | str | Path | None = None,
    **configuracoes: object,
) -> ResultadoFila:
    """Atalho para criar uma :class:`Fila` e processar os arquivos."""

    fila = Fila(**configuracoes)  # type: ignore[arg-type]
    return fila.processar(arquivos)
