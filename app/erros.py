"""Hierarquia de exceções próprias da aplicação.

Nenhum módulo de núcleo deve encerrar o processo com ``sys.exit()``. As
camadas superiores (CLI/TUI e fila) capturam estas exceções e decidem como
registrar a falha e qual código de saída usar.
"""

from __future__ import annotations


class ErroAplicacao(Exception):
    """Base para todas as falhas previstas da aplicação."""


# Compatibilidade com um nome curto e genérico usado em relatórios.
ErroApp = ErroAplicacao


class ErroConfiguracao(ErroAplicacao):
    """Arquivo de configuração ausente, inválido ou incompleto."""


class ErroIdioma(ErroAplicacao):
    """Idioma não reconhecido ou não suportado."""


class ErroVoz(ErroAplicacao):
    """Voz inexistente ou incompatível com o idioma escolhido."""


class ErroVelocidade(ErroAplicacao):
    """Velocidade de fala fora do intervalo permitido."""


class ErroCaminho(ErroAplicacao):
    """Caminho inválido, inacessível ou fora da área permitida."""


class ErroCaminhoInvalido(ErroCaminho):
    """Caminho relativo malformado ou que escapa do diretório de entrada."""


class ErroArquivoNaoEncontrado(ErroCaminho):
    """Arquivo de entrada solicitado não existe."""


class ErroExtensaoInvalida(ErroCaminho):
    """Arquivo de entrada não possui a extensão Markdown esperada."""


class ErroSaida(ErroCaminho):
    """Falha ao preparar ou gravar no diretório de saída."""


class ErroEntrada(ErroAplicacao):
    """Falha ao ler ou interpretar um arquivo de entrada."""


class ErroLeitura(ErroEntrada):
    """Falha genérica de leitura de um arquivo."""


class ErroEncoding(ErroLeitura):
    """Arquivo de texto não está codificado em UTF-8."""


class ErroTextoVazio(ErroAplicacao):
    """O texto ficou vazio depois da limpeza e da normalização."""


class ErroSintese(ErroAplicacao):
    """Falha durante a síntese de voz."""


class ErroAudio(ErroAplicacao):
    """Falha no processamento do áudio."""


class ErroNenhumAudio(ErroAudio):
    """A síntese não produziu nenhuma amostra de áudio."""


class ErroConversao(ErroAudio):
    """Falha ao converter o áudio intermediário para MP3."""


class ErroGravacao(ErroAudio):
    """Falha ao gravar o arquivo final de forma atômica."""
