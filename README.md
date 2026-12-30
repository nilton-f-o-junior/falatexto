<h1 align="center">FalaTexto</h1>

> Conversor de arquivos Markdown em MP3 com Kokoro TTS — limpa, normaliza, sintetiza e entrega áudio em segundos, com interface interativa (TUI) e linha de comando (CLI).

<p align="center">
  <a>
    <img src="https://img.shields.io/badge/Docker-Compose v2-2496ed" alt="Docker">
  </a>
  <a>
    <img src="https://img.shields.io/badge/Testes-501 aprovados-10b981" alt="Testes">
  </a>
  <a href="https://opensource.org/licenses/MIT">
    <img src="https://img.shields.io/badge/Licença-MIT-yellow.svg" alt="Licença">
  </a>
</p>

## 📖 Sobre o Projeto

O **FalaTexto** transforma documentos Markdown em áudios MP3 com voz natural usando o [Kokoro TTS](https://github.com/hexgrad/kokoro) em CPU. Roda em Docker, é voltado a hosts Linux e tem toda a interface, mensagens e relatórios em português do Brasil. Com ele você pode:

- 🎧 Converter arquivos `.md` em MP3 de forma simples e automatizada;
- 🧹 Remover a estrutura do Markdown, HTML e CSS antes da fala;
- 🔢 Normalizar abreviações, números, moedas, porcentagens e ordinais para palavras;
- 🗣️ Escolher idioma, voz e velocidade: português, inglês ou espanhol;
- 📚 Processar vários arquivos em sequência, sem sobrescrever MP3 existentes;
- 🖥️ Usar uma interface interativa no terminal ou uma CLI pronta para scripts.

A saída é sempre um MP3 mono, 24 kHz, 128 kbps, gravado de forma atômica.

## 🎯 Características

- **Interface Dupla**: TUI amigável para uso manual e CLI completa para automação;
- **Limpeza Inteligente**: remove front matter, blocos de código, HTML, títulos, listas, tabelas, links, imagens e emojis;
- **Normalização por Idioma**: expande abreviações configuráveis e converte números, decimais, moedas, porcentagens e intervalos;
- **Segmentação Segura**: divide textos longos em trechos de até 400 caracteres respeitando parágrafos e sentenças;
- **Pausas Configuráveis**: controle separado para pausas entre sentenças e entre parágrafos;
- **Tolerância a Falhas**: uma falha não interrompe os demais arquivos e gera um relatório `falhas.txt`;
- **Proteção de Dados**: nunca sobrescreve MP3 existentes e avisa quando nomes de saída colidem;
- **Interrupção Limpa**: `Ctrl+C` cancela sem deixar arquivo parcial e sem traceback;
- **Totalmente Docker**: nada de Python, Kokoro, espeak-ng ou ffmpeg instalados no host.

## 💡 Por que?

Produzir áudio a partir de textos longos costuma exigir várias ferramentas e ajustes manuais: limpar o documento, tratar números e abreviações, dividir o texto em partes aceitáveis pelo modelo, concatenar os trechos e converter o resultado para MP3.

Se este projeto te ajudar, considere deixar uma ⭐ no repositório para acompanhar as novidades!

## 🚀 Como Usar

### Pré-requisitos

- Linux;
- Docker Engine com Docker Compose v2 (`docker compose version`);
- Conexão com a internet na primeira execução para baixar o modelo Kokoro;
- Terminal interativo apenas para usar a TUI.

O fluxo oficial é 100% Docker. Não é necessário instalar Python, Kokoro, `espeak-ng` ou `ffmpeg` no host, nem usar `nix-shell` ou `.venv`. O processamento é feito em CPU.

### Instalação

No diretório do projeto:

```bash
docker compose build app
```

Isso constrói a imagem `md-para-mp3:local`. Se alterar o código da aplicação, execute o build novamente. Mudanças apenas em `config/` não exigem rebuild, pois o diretório é montado no contêiner.

Para conferir a instalação:

```bash
./run.sh --help
./run.sh --version
```

O wrapper `./run.sh` é o jeito recomendado de execução: verifica Docker e Compose, exporta `UID`/`GID` do usuário atual, usa a pasta atual como entrada padrão, cria as pastas necessárias e executa `python -m app` com os argumentos repassados.

### Variáveis de ambiente

O repositório inclui o arquivo [`.env.example`](.env.example) com as variáveis usadas pelo Docker Compose:

| Variável | Descrição |
| --- | --- |
| `INPUT_DIR` | Diretório do host montado como entrada em `/app/input`. O padrão do `run.sh` é o diretório atual (`$PWD`); no Compose direto, é `.`. |
| `UID` e `GID` | Usuário e grupo do host usados para gravar os arquivos gerados. O `run.sh` detecta e exporta esses valores automaticamente; no Compose direto, o padrão é `1000`. |

Para fixar os valores ao chamar o Compose diretamente, copie o exemplo e edite:

```bash
cp .env.example .env
docker compose run --rm app python -m app --cli --yes
```

Na execução direta do Python fora do Docker, também são respeitadas as variáveis `OUTPUT_DIR`, `CONFIG_DIR` e `ESTADO_DIR`, além de `INPUT_DIR`.

### Interface interativa (TUI)

Com um terminal interativo, execute o wrapper a partir da pasta que contém os Markdown:

```bash
cd "$HOME/meus-textos"
/caminho/do/projeto/run.sh
```

Ou, a partir do diretório do projeto:

```bash
INPUT_DIR="$HOME/meus-textos" ./run.sh
```

Ao iniciar, a TUI exibe um painel com o diretório de entrada, o diretório de saída, a quantidade de Markdown encontrados e o último diretório usado em conversões anteriores. Ela pergunta idioma, voz, velocidade e quais arquivos converter. As vozes aparecem com gênero e código (por exemplo, `Feminina — af_heart`), e a velocidade oferece os presets `0,75`, `1,0`, `1,25`, `1,5` e `2,0`, além da opção `Personalizado`. Na seleção de arquivos, é possível escolher Pendentes, Todos ou Nenhum, filtrar por caminho (com autocomplete dos caminhos relativos usando `Tab`), voltar para a escolha de configurações ou retornar do filtro/lista ao modo de seleção, além de ver o tamanho e a estimativa de fala de cada Markdown; os pendentes vêm marcados por padrão. Antes de confirmar, o pré-voo permite iniciar a conversão, editar idioma, voz, velocidade ou arquivos, ou cancelar. Ao final de cada conversão, ela oferece converter outros arquivos, alterar as configurações ou sair, mantendo o modelo carregado durante a sessão. A entrada padrão é a pasta atual do host; a saída é sempre `/caminho/do/projeto/audios_gerados/`.

### Linha de comando (CLI)

Processar todos os Markdown da pasta de entrada, sem confirmação:

```bash
cd "$HOME/meus-textos"
/caminho/do/projeto/run.sh --cli --yes
```

Processar arquivos específicos (caminhos relativos à pasta de entrada):

```bash
/caminho/do/projeto/run.sh --files introducao.md --yes
/caminho/do/projeto/run.sh --files capitulo-1.md capitulo-2.md --yes
/caminho/do/projeto/run.sh --files partes/introducao.md --idioma en --voz af_heart --yes
```

Usar outra pasta como entrada:

```bash
INPUT_DIR="$HOME/meus-textos" /caminho/do/projeto/run.sh --cli --yes
```

Também é possível chamar o Compose diretamente:

```bash
INPUT_DIR="$HOME/meus-textos" docker compose run --rm app python -m app --cli --yes
```

Nesse caso, sem `INPUT_DIR`, o Compose usa o diretório do projeto como entrada. Prefira o `run.sh` para evitar arquivos de saída pertencentes a `root`.

## ⚙️ Opções da CLI

```text
uso: python -m app [opções]
```

| Opção | Descrição |
| --- | --- |
| `-h`, `--help` | Mostra a ajuda e sai. |
| `--files ARQUIVO [ARQUIVO ...]` | Arquivo(s) `.md` relativo(s) à raiz de entrada. Pode ser repetido. |
| `--yes`, `-y` | Não pede confirmação antes de iniciar. |
| `--idioma IDIOMA`, `--language IDIOMA` | Idioma da fala: `pt-br`, `en` ou `es`. Padrão: `pt-br`. |
| `--voz VOZ`, `--voice VOZ` | Voz do Kokoro. Se omitida, usa a voz padrão do idioma. |
| `--velocidade VALOR`, `--speed VALOR` | Velocidade entre `0,5` e `2,0`. Padrão: `1,0`. |
| `--cli` | Executa no modo texto. |
| `--tui` | Abre a interface interativa. |
| `--version` | Mostra a versão e sai. |

A velocidade aceita vírgula ou ponto decimal, com intervalo inclusivo. Exemplos:

```bash
# Português do Brasil com a voz padrão
/caminho/do/projeto/run.sh --files texto.md --idioma pt-br --yes

# Inglês americano, voz feminina e velocidade 1,1
/caminho/do/projeto/run.sh --files texto.md --idioma en --voz af_heart --velocidade 1,1 --yes

# Espanhol
/caminho/do/projeto/run.sh --files texto.md --idioma es --voz ef_dora --yes

# Várias ocorrências de --files
/caminho/do/projeto/run.sh --files a.md --files b.md --yes
```

### Modos de execução

| Situação | Modo |
| --- | --- |
| Sem argumentos, com terminal interativo | TUI |
| Sem argumentos, sem terminal interativo | CLI, processando todos os `.md` |
| Com `--files` | CLI, processando os arquivos indicados (salvo com `--tui`) |
| Com `--cli` | CLI, processando todos os `.md` |
| Com `--tui` | TUI, mesmo que existam outros argumentos, inclusive `--files` |
| Com `--yes` ou `-y` | Não pede confirmação antes de iniciar |

`--cli` e `--tui` são mutuamente exclusivos. Na CLI, a confirmação só aparece quando há terminal interativo e `--yes` não foi informado. Na TUI, `--yes` suprime apenas a confirmação final.

## 🗣️ Idiomas, vozes e códigos Kokoro

| Idioma | Código aceito | Código Kokoro | Voz padrão | Vozes disponíveis |
| --- | --- | --- | --- | --- |
| Português (Brasil) | `pt-br` | `p` | `pf_dora` | `pf_dora`, `pm_alex`, `pm_santa` |
| Inglês (Estados Unidos) | `en` | `a` | `af_heart` | `af_heart`, `af_bella`, `am_onyx` |
| Espanhol | `es` | `e` | `ef_dora` | `ef_dora`, `em_alex`, `em_santa` |

A CLI também aceita apelidos como `pt`, `pt_br`, `português`, `en-us`, `inglês`, `espanhol` e os códigos `p`, `a` e `e`. A voz precisa pertencer ao idioma escolhido; uma voz de outro idioma ou fora da lista reduzida de inglês gera erro. Na TUI, cada voz é exibida com seu gênero e código (`Feminina — af_heart`, `Masculina — am_onyx`).

## 📁 Entrada e Saída

### Entrada

O wrapper usa por padrão a pasta atual do host, montada como somente leitura em `/app/input`:

```text
pasta-de-entrada/          (host, /app/input no contêiner)
├── capitulo-01.md
├── capitulo-02.md
└── partes/
    └── introducao.md
```

Regras de listagem:

- Apenas arquivos `.md`, sem diferenciar maiúsculas de minúsculas;
- Busca recursiva;
- Arquivos e diretórios ocultos, `audios_gerados/` e links simbólicos de diretórios são ignorados;
- Ordem estável e sem diferenciar maiúsculas de minúsculas;
- Os arquivos devem estar em UTF-8 (BOM opcional).

Com `--files`, caminhos absolutos, segmentos `..` e qualquer caminho que fuja da raiz são rejeitados.

### Saída

A saída fica em `audios_gerados/`, montada em `/app/output`:

```text
audios_gerados/
├── capitulo-01.mp3
├── capitulo-02.mp3
├── introducao.mp3
└── falhas.txt          # somente quando houver falhas
```

Os nomes são planos: `partes/introducao.md` gera `audios_gerados/introducao.mp3`. O MP3 é gravado primeiro em um arquivo temporário e substituído de forma atômica.

### Regras para arquivos existentes, duplicados e falhas

- **MP3 existente**: é pulado com `pulado (já existe): o .mp3 não foi alterado.` Para regenerar, apague o arquivo e converta novamente;
- **Nomes de saída duplicados**: o primeiro é convertido e os demais são pulados com `pulado (nome de saída já existe)`. O resumo mostra as duas origens completas;
- **Falhas**: não interrompem os demais arquivos. Se houver pelo menos uma, é criado `audios_gerados/falhas.txt`, uma linha por falha no formato `nome.md — motivo curto` (até 160 caracteres). Sem falhas, um relatório antigo é removido;
- **Interrupção**: `Ctrl+C` em qualquer etapa remove o temporário, não deixa MP3 parcial, marca o arquivo atual e os seguintes como pendentes, exibe o resumo parcial e retorna `130` sem traceback.

## 🔧 Configuração

A configuração externa fica em `config/`, montada como somente leitura em `/app/config`. Edite no host e execute novamente; não é necessário rebuildar a imagem.

### `config/audio.json`

Define as pausas em milissegundos:

```json
{
  "pausa_paragrafo_ms": 300,
  "pausa_sentenca_ms": 150
}
```

- Ambos os valores são obrigatórios, inteiros e únicos;
- `pausa_paragrafo_ms` entre 300 e 500;
- `pausa_sentenca_ms` entre 50 e 299;
- A pausa entre sentenças deve ser menor que a de parágrafos;
- Chaves desconhecidas ou ausentes geram erro.

### `config/simbolos_removidos.txt`

Lista os símbolos removidos na limpeza final, uma entrada por linha:

```text
# Linhas iniciadas por # são comentários.
*
&nbsp;
```

Use `\#` para remover o caractere `#` e `\\` para remover uma barra invertida literal. Entradas mais longas são aplicadas primeiro, preservando sequências como `&nbsp;`. Hífen, apóstrofo e sublinhado não são removidos por padrão.

### `config/abreviacoes_<idioma>.txt`

Cada idioma tem seu próprio arquivo:

- `config/abreviacoes_pt-br.txt`
- `config/abreviacoes_en.txt`
- `config/abreviacoes_es.txt`

Formato:

```text
Dr.=Doutor
pág.=página
```

As chaves não diferenciam maiúsculas de minúsculas e devem ser únicas. Linhas iniciadas por `#` são comentários. Chave ou forma falada vazia gera erro com o número da linha. O arquivo do idioma escolhido precisa existir e não pode estar vazio.

## 🧠 Como o pipeline funciona

1. **Seleção**: a CLI/TUI lista os `.md` ou resolve os caminhos de `--files`;
2. **Leitura**: o Markdown é lido em UTF-8 (com BOM opcional);
3. **Limpeza estrutural** (`app/cleaner.py`): remove front matter, blocos de código, HTML estrutural, títulos, listas, tabelas, links, imagens, emojis e outras marcas de Markdown, preservando código inline;
4. **Normalização** (`app/normalizer.py`): expande abreviações e converte ordinais, moedas, porcentagens, intervalos, números e decimais para palavras;
5. **Limpeza final de símbolos** (`app/cleaner.py`): aplica `config/simbolos_removidos.txt`;
6. **Segmentação** (`app/chunking.py`): divide o texto em trechos de até 400 caracteres e associa a pausa posterior de cada trecho;
7. **Síntese** (`app/tts.py`): usa Kokoro em CPU, reutilizando uma instância do pipeline por idioma durante a fila;
8. **Áudio** (`app/audio.py`): concatena os trechos com silêncio, grava um WAV temporário, converte para MP3 mono/24 kHz/128 kbps com ffmpeg e substitui o destino atomicamente;
9. **Fila** (`app/fila.py`): processa os arquivos em ordem, isola falhas, pula MP3 existentes, detecta duplicados, grava `falhas.txt` e trata `Ctrl+C`;
10. **Interface** (`app/cli.py`, `app/tui.py`): mostra planejamento, progresso e resumo, e devolve o código de saída.

Durante a conversão são exibidas duas barras: **Geral** (arquivos concluídos em relação ao total) e **Arquivo atual** (trechos sintetizados do arquivo em processamento). A barra do arquivo atual também mostra o estágio em andamento (`Lendo Markdown…`, `Carregando modelo Kokoro…`, `Sintetizando…` e `Gravando MP3…`), deixando visível a espera na primeira carga do modelo.

## 🚦 Códigos de saída

| Código | Significado |
| --- | --- |
| `0` | Conversão concluída sem falhas; também pode indicar que não havia arquivos. |
| `1` | Houve uma ou mais falhas, ou ocorreu um erro de aplicação. |
| `2` | Erro de uso da CLI, como opção inválida ou argumento ausente. |
| `130` | Operação interrompida por `Ctrl+C`. |

Responder “não” a uma confirmação retorna `0`; `Ctrl+C` retorna `130`.

## 📁 Estrutura do Projeto

```text
.
├── app/
│   ├── __init__.py        # versão da aplicação
│   ├── __main__.py        # python -m app
│   ├── cli.py             # parser, execução, sessão, progresso e resumo
│   ├── tui.py             # interface interativa com InquirerPy
│   ├── fila.py            # fila, duplicados, falhas e Ctrl+C
│   ├── progresso.py       # barras Rich e estágios
│   ├── estagios.py        # estágios emitidos durante a conversão
│   ├── tts.py             # Kokoro e síntese por trechos
│   ├── audio.py           # WAV temporário, ffmpeg e gravação atômica
│   ├── cleaner.py         # limpeza de Markdown/HTML/CSS
│   ├── normalizer.py      # abreviações, números e símbolos falados
│   ├── chunking.py        # segmentação e pausas
│   ├── configuracao.py    # leitura e validação da configuração
│   ├── caminhos.py        # entrada, saída e nomes planos
│   ├── estado.py          # último diretório usado pela TUI
│   ├── idiomas.py         # idiomas, códigos Kokoro e vozes
│   └── erros.py           # exceções próprias
├── config/
│   ├── audio.json
│   ├── simbolos_removidos.txt
│   ├── abreviacoes_pt-br.txt
│   ├── abreviacoes_en.txt
│   └── abreviacoes_es.txt
├── docs/                  # documentação auxiliar e regras de publicação
├── tests/                 # suíte pytest
├── scripts/
│   ├── __init__.py
│   └── testar_sintese.py  # diagnóstico manual opcional
├── .dockerignore
├── .env.example           # modelo de variáveis do Docker Compose
├── .gitignore
├── Dockerfile
├── docker-compose.yml
├── LICENSE
├── requirements.txt
├── run.sh
├── pytest.ini
├── README.md
└── PROGRESSO.md
```

Diretórios gerados em tempo de execução: `audios_gerados/` (MP3 e `falhas.txt`), `.cache/huggingface/` (cache do modelo) e `.cache/falatexto/` (último diretório usado pela TUI, montado em `/app/estado` via `ESTADO_DIR`). O diretório `config/` é versionado e montado como somente leitura no contêiner para edição no host.

## 🧪 Testes

A suíte automatizada é executada dentro da imagem Docker:

```bash
docker compose run --rm app pytest
```

Para uma saída mais curta:

```bash
docker compose run --rm app pytest -q
```

Estado atual: **501 testes aprovados**.

Os testes não carregam o modelo Kokoro nem chamam ffmpeg real: usam um pipeline falso e um executor injetado, cobrindo seleção de arquivos, fila, duplicados, falhas, progresso, estágios, CLI, TUI e códigos de saída sem depender de rede ou áudio real.

### Teste manual com Kokoro e ffmpeg reais

Para validar o caminho completo em uma pasta de teste:

```bash
mkdir -p /tmp/entrada-teste
printf '# Teste\n\nEsta é uma frase curta para validar a síntese.\n' \
  > /tmp/entrada-teste/teste.md

INPUT_DIR=/tmp/entrada-teste ./run.sh --files teste.md --yes
```

O primeiro teste real pode demorar porque o modelo Kokoro é baixado para `.cache/huggingface/`. O MP3 deve aparecer em `audios_gerados/teste.mp3`.

Também existe o utilitário manual `scripts/testar_sintese.py`:

```bash
INPUT_DIR=/tmp/entrada-teste \
  docker compose run --rm app python -m scripts.testar_sintese teste.md
```

Para o fluxo normal, prefira a CLI: ela inclui fila, progresso, tratamento de duplicados, relatório de falhas e resumo.

## 🩺 Solução de Problemas

- **“Docker não foi encontrado” ou “Docker Compose não está disponível”**: instale Docker Engine e Compose v2 e confira com `docker --version` e `docker compose version`;
- **A TUI não abre**: ela exige `stdin`/`stdout` interativos. Em terminal sem TTY, use `./run.sh --cli --yes`;
- **“Nenhum arquivo Markdown encontrado”**: confira a pasta de entrada com `INPUT_DIR="$PWD" ./run.sh --cli --yes`. Arquivos ocultos, `audios_gerados/` e links simbólicos de diretórios não entram na listagem;
- **“Arquivo de entrada não encontrado”**: `--files` é relativo à raiz de entrada; não use caminhos absolutos nem `../`;
- **O MP3 não foi gerado**: verifique `audios_gerados/falhas.txt`, se o Markdown tem texto falado após a limpeza, se está em UTF-8, se há espaço em disco e se o modelo Kokoro foi baixado;
- **O MP3 foi pulado**: já existe um arquivo com o mesmo nome em `audios_gerados/`. Apague-o e execute novamente. Se o motivo for `pulado (nome de saída já existe)`, há outro Markdown com o mesmo nome-base; veja as origens no resumo;
- **Os arquivos de saída pertencem a `root`**: use `./run.sh`, que exporta `UID` e `GID`. Se executou o Compose diretamente, confira as permissões de `audios_gerados/` e do cache;
- **A primeira execução demora ou acessa a internet**: é esperado; o Kokoro baixa o modelo para `.cache/huggingface/`, reutilizado nas próximas execuções;
- **Avisos do PyTorch/Kokoro em inglês**: vêm de bibliotecas externas e não impedem a conversão; as mensagens da aplicação continuam em português.

## ⚠️ Limitações

- CSS solto fora de `<style>` e de blocos de código não é tratado pelo sanitizador e pode permanecer no texto falado;
- Apenas `.md` é aceito; PDF, HTML, DOCX e imagens não são convertidos;
- Os arquivos precisam estar em UTF-8;
- A saída é plana: dois arquivos com o mesmo nome-base não geram dois MP3;
- MP3 existentes não são sobrescritos; é necessário apagá-los para regenerar;
- `--files` aceita somente caminhos relativos à raiz de entrada;
- O processamento é em CPU e pode ser lento em textos longos e na primeira execução;
- A qualidade da pronúncia depende do Kokoro, do G2P de cada idioma e das abreviações configuradas.

## 🛠️ Tecnologias Utilizadas

- Python 3 com **Kokoro TTS** e **PyTorch (CPU)**
- **Rich** e **InquirerPy** para TUI e progresso
- **NumPy**, **SoundFile** e **ffmpeg** para áudio
- **num2words** e **Misaki/spaCy** para normalização e G2P
- **Docker** e **Docker Compose**
- **pytest** para testes automatizados

## 📝 Licença

Este projeto está sob a licença MIT (veja [`LICENSE`](LICENSE)). Você pode usar, modificar e distribuir livremente, inclusive para uso comercial e privado.

## 🌟 Agradecimentos

Obrigado por usar o **FalaTexto**! Se este recurso te ajudou, considere dar uma ⭐ no repositório para acompanhar as novas funcionalidades e melhorias.

---

<p align="center">
  "A beleza que vive no ato de compartilhar algo com o outro." - Monja Coen
</p>
