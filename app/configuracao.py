"""Leitura das configurações externas e validação dos parâmetros de áudio."""

from __future__ import annotations

import json
import math
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Iterator, Mapping

from .erros import ErroConfiguracao, ErroVelocidade
from .idiomas import Idioma, idiomas_disponiveis, obter_idioma

VELOCIDADE_MINIMA = 0.5
VELOCIDADE_MAXIMA = 2.0

PAUSA_PARAGRAFO_MINIMA_MS = 300
PAUSA_PARAGRAFO_MAXIMA_MS = 500
PAUSA_SENTENCA_MINIMA_MS = 50
PAUSA_SENTENCA_MAXIMA_MS = 299

NOME_ARQUIVO_SIMBOLOS = "simbolos_removidos.txt"
NOME_ARQUIVO_AUDIO = "audio.json"


@dataclass(frozen=True, slots=True)
class Pausas:
    """Pausas configuráveis, em milissegundos."""

    pausa_paragrafo_ms: int = 300
    pausa_sentenca_ms: int = 150

    def __post_init__(self) -> None:
        if type(self.pausa_paragrafo_ms) is not int:
            raise ErroConfiguracao(
                "A pausa entre parágrafos deve ser um número inteiro de "
                "milissegundos."
            )

        if type(self.pausa_sentenca_ms) is not int:
            raise ErroConfiguracao(
                "A pausa entre sentenças deve ser um número inteiro de "
                "milissegundos."
            )

        if not (
            PAUSA_PARAGRAFO_MINIMA_MS
            <= self.pausa_paragrafo_ms
            <= PAUSA_PARAGRAFO_MAXIMA_MS
        ):
            raise ErroConfiguracao(
                "A pausa entre parágrafos deve estar entre "
                f"{PAUSA_PARAGRAFO_MINIMA_MS} e "
                f"{PAUSA_PARAGRAFO_MAXIMA_MS} ms."
            )

        if not (
            PAUSA_SENTENCA_MINIMA_MS
            <= self.pausa_sentenca_ms
            <= PAUSA_SENTENCA_MAXIMA_MS
        ):
            raise ErroConfiguracao(
                "A pausa entre sentenças deve estar entre "
                f"{PAUSA_SENTENCA_MINIMA_MS} e "
                f"{PAUSA_SENTENCA_MAXIMA_MS} ms."
            )

        if self.pausa_sentenca_ms >= self.pausa_paragrafo_ms:
            raise ErroConfiguracao(
                "A pausa entre sentenças deve ser menor que a pausa entre "
                "parágrafos."
            )


@dataclass(frozen=True, slots=True)
class Configuracao:
    """Configuração agregada necessária ao pipeline de texto."""

    idioma: Idioma
    simbolos: tuple[str, ...]
    abreviacoes: Mapping[str, str]
    pausas: Pausas


def diretorio_config_padrao() -> Path:
    """Diretório de configuração padrão, respeitando ``CONFIG_DIR``."""

    valor = os.environ.get("CONFIG_DIR")
    if valor:
        return Path(valor).expanduser()
    return Path(__file__).resolve().parent.parent / "config"


def caminho_simbolos(diretorio: str | Path | None = None) -> Path:
    """Caminho do arquivo de símbolos removidos."""

    base = Path(diretorio).expanduser() if diretorio is not None else diretorio_config_padrao()
    return base / NOME_ARQUIVO_SIMBOLOS


def caminho_abreviacoes(
    idioma: str | Idioma, diretorio: str | Path | None = None
) -> Path:
    """Caminho do arquivo de abreviações do idioma informado."""

    idioma = obter_idioma(idioma)
    base = Path(diretorio).expanduser() if diretorio is not None else diretorio_config_padrao()
    return base / f"abreviacoes_{idioma.chave}.txt"


def caminho_audio(diretorio: str | Path | None = None) -> Path:
    """Caminho do arquivo JSON com as pausas de áudio."""

    base = Path(diretorio).expanduser() if diretorio is not None else diretorio_config_padrao()
    return base / NOME_ARQUIVO_AUDIO


def validar_velocidade(valor: object) -> float:
    """Valida e converte a velocidade de fala.

    O intervalo aceito é inclusivo: 0,5 a 2,0. Vírgula decimal é aceita
    para facilitar o uso na interface em português.
    """

    if isinstance(valor, bool):
        raise ErroVelocidade("A velocidade de fala deve ser um número.")

    if isinstance(valor, str):
        texto = valor.strip().replace(",", ".")
        if not texto:
            raise ErroVelocidade("A velocidade de fala não pode ficar vazia.")
        valor = texto

    try:
        velocidade = float(valor)
    except (TypeError, ValueError, OverflowError) as exc:
        raise ErroVelocidade(
            f"Velocidade de fala inválida: {valor!r}. "
            f"Use um número entre {VELOCIDADE_MINIMA:.1f} e "
            f"{VELOCIDADE_MAXIMA:.1f}."
        ) from exc

    if not math.isfinite(velocidade):
        raise ErroVelocidade("A velocidade de fala deve ser um número finito.")

    if not VELOCIDADE_MINIMA <= velocidade <= VELOCIDADE_MAXIMA:
        raise ErroVelocidade(
            f"A velocidade de fala deve estar entre {VELOCIDADE_MINIMA:.1f} "
            f"e {VELOCIDADE_MAXIMA:.1f}. Recebido: {velocidade:g}."
        )

    return velocidade


def _resolver_arquivo(caminho: str | Path, nome_padrao: str) -> Path:
    """Aceita tanto o arquivo quanto o diretório que o contém."""

    resultado = Path(caminho).expanduser()
    if resultado.is_dir():
        resultado = resultado / nome_padrao
    return resultado


def _ler_texto(caminho: Path, descricao: str) -> str:
    try:
        return caminho.read_text(encoding="utf-8-sig")
    except FileNotFoundError as exc:
        raise ErroConfiguracao(
            f"{descricao} não encontrado: {caminho}."
        ) from exc
    except IsADirectoryError as exc:
        raise ErroConfiguracao(
            f"{descricao} deveria ser um arquivo, mas é um diretório: {caminho}."
        ) from exc
    except UnicodeDecodeError as exc:
        raise ErroConfiguracao(
            f"{descricao} não está codificado em UTF-8: {caminho}."
        ) from exc
    except OSError as exc:
        raise ErroConfiguracao(
            f"Não foi possível ler {descricao.lower()}: {caminho} ({exc})."
        ) from exc


def _linhas_uteis(texto: str) -> Iterator[tuple[int, str]]:
    """Itera sobre linhas não vazias e não comentadas, com número de linha."""

    for numero, linha in enumerate(texto.splitlines(), start=1):
        limpa = linha.strip()
        if not limpa or limpa.startswith("#"):
            continue
        yield numero, limpa


def _desescapar_simbolo(texto: str) -> str:
    """Permite representar ``#`` e ``\\`` literais em um arquivo comentado."""

    resultado: list[str] = []
    indice = 0
    while indice < len(texto):
        caractere = texto[indice]
        if caractere == "\\" and indice + 1 < len(texto):
            proximo = texto[indice + 1]
            if proximo in {"#", "\\"}:
                resultado.append(proximo)
                indice += 2
                continue
        resultado.append(caractere)
        indice += 1
    return "".join(resultado)


def carregar_simbolos(caminho: str | Path | None = None) -> tuple[str, ...]:
    """Carrega a lista de símbolos removidos.

    O arquivo aceita uma entrada por linha. Linhas iniciadas por ``#`` são
    comentários; para representar o próprio ``#``, use ``\\#``. A tupla
    retornada é ordenada do símbolo mais longo para o mais curto, o que
    permite substituições sem quebrar sequências como ``&nbsp;``.
    """

    arquivo = (
        _resolver_arquivo(caminho, NOME_ARQUIVO_SIMBOLOS)
        if caminho is not None
        else caminho_simbolos()
    )
    texto = _ler_texto(arquivo, "Arquivo de símbolos")

    simbolos: list[str] = []
    vistos: set[str] = set()
    for numero, linha in _linhas_uteis(texto):
        simbolo = _desescapar_simbolo(linha)
        if not simbolo:
            raise ErroConfiguracao(
                f"Símbolo vazio em {arquivo}, linha {numero}."
            )
        if simbolo not in vistos:
            vistos.add(simbolo)
            simbolos.append(simbolo)

    if not simbolos:
        raise ErroConfiguracao(
            f"O arquivo de símbolos está vazio: {arquivo}."
        )

    ordem = {simbolo: indice for indice, simbolo in enumerate(simbolos)}
    return tuple(
        sorted(simbolos, key=lambda simbolo: (-len(simbolo), ordem[simbolo]))
    )


def carregar_abreviacoes(
    idioma: str | Idioma,
    caminho: str | Path | None = None,
) -> dict[str, str]:
    """Carrega as abreviações do idioma no formato ``chave=forma falada``.

    As chaves são armazenadas em ``casefold`` para permitir comparação sem
    diferenciar maiúsculas de minúsculas. Duplicatas ou linhas malformadas
    geram :class:`ErroConfiguracao` com o número da linha.
    """

    idioma = obter_idioma(idioma)
    if caminho is not None:
        arquivo = _resolver_arquivo(
            caminho, f"abreviacoes_{idioma.chave}.txt"
        )
    else:
        arquivo = caminho_abreviacoes(idioma)
    texto = _ler_texto(
        arquivo, f"Arquivo de abreviações de {idioma.rotulo}"
    )

    abreviacoes: dict[str, str] = {}
    origem: dict[str, int] = {}

    for numero, linha in _linhas_uteis(texto):
        if "=" not in linha:
            raise ErroConfiguracao(
                f"Linha {numero} inválida em {arquivo}: "
                "esperado o formato chave=forma falada."
            )

        chave, valor = linha.split("=", maxsplit=1)
        chave = chave.strip()
        valor = valor.strip()

        if not chave:
            raise ErroConfiguracao(
                f"Abreviação vazia em {arquivo}, linha {numero}."
            )
        if not valor:
            raise ErroConfiguracao(
                f"Forma falada vazia para {chave!r} em {arquivo}, "
                f"linha {numero}."
            )

        chave_normalizada = chave.casefold()
        if chave_normalizada in abreviacoes:
            raise ErroConfiguracao(
                f"Abreviação duplicada {chave!r} em {arquivo}, linha "
                f"{numero} (já definida na linha {origem[chave_normalizada]})."
            )

        abreviacoes[chave_normalizada] = valor
        origem[chave_normalizada] = numero

    if not abreviacoes:
        raise ErroConfiguracao(
            f"O arquivo de abreviações está vazio: {arquivo}."
        )

    return abreviacoes


def carregar_pausas(caminho: str | Path | None = None) -> Pausas:
    """Carrega e valida as pausas de ``audio.json``."""

    arquivo = (
        _resolver_arquivo(caminho, NOME_ARQUIVO_AUDIO)
        if caminho is not None
        else caminho_audio()
    )
    texto = _ler_texto(arquivo, "Arquivo de áudio")

    try:
        dados = json.loads(texto)
    except json.JSONDecodeError as exc:
        raise ErroConfiguracao(
            f"JSON inválido em {arquivo}, linha {exc.lineno}, "
            f"coluna {exc.colno}: {exc.msg}."
        ) from exc

    if not isinstance(dados, dict):
        raise ErroConfiguracao(
            f"O arquivo de áudio deve conter um objeto JSON: {arquivo}."
        )

    esperadas = {"pausa_paragrafo_ms", "pausa_sentenca_ms"}
    desconhecidas = set(dados) - esperadas
    if desconhecidas:
        nomes = ", ".join(sorted(desconhecidas))
        raise ErroConfiguracao(
            f"Chave(s) desconhecida(s) em {arquivo}: {nomes}."
        )

    faltantes = esperadas - set(dados)
    if faltantes:
        nomes = ", ".join(sorted(faltantes))
        raise ErroConfiguracao(
            f"Chave(s) obrigatória(s) ausente(s) em {arquivo}: {nomes}."
        )

    return Pausas(
        pausa_paragrafo_ms=dados["pausa_paragrafo_ms"],
        pausa_sentenca_ms=dados["pausa_sentenca_ms"],
    )


def carregar_configuracao(
    idioma: str | Idioma,
    diretorio: str | Path | None = None,
) -> Configuracao:
    """Carrega toda a configuração externa para um idioma."""

    idioma = obter_idioma(idioma)
    base = (
        Path(diretorio).expanduser()
        if diretorio is not None
        else diretorio_config_padrao()
    )

    return Configuracao(
        idioma=idioma,
        simbolos=carregar_simbolos(caminho_simbolos(base)),
        abreviacoes=carregar_abreviacoes(idioma, caminho_abreviacoes(idioma, base)),
        pausas=carregar_pausas(caminho_audio(base)),
    )


def idiomas_configuraveis() -> tuple[Idioma, ...]:
    """Idiomas que possuem arquivo de abreviações no diretório padrão."""

    return idiomas_disponiveis()
