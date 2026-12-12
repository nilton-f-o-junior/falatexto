# md-para-mp3

Conversor de arquivos Markdown em MP3 com [Kokoro TTS](https://github.com/hexgrad/kokoro),
executado em Docker e voltado a hosts Linux. A interface, as mensagens e os
relatórios são em português do Brasil.

O projeto lê uma pasta de Markdown, limpa a estrutura do documento, normaliza
abreviações e números, divide o texto em trechos, sintetiza a fala com Kokoro e
grava um MP3 por arquivo. Há uma interface interativa (TUI) e uma interface de
linha de comando (CLI).

## Índice

- [O que o projeto faz](#o-que-o-projeto-faz)
- [Requisitos](#requisitos)
- [Primeiro uso](#primeiro-uso)
- [Uso rápido](#uso-rápido)
- [Modos de execução](#modos-de-execução)
- [Opções da CLI](#opções-da-cli)
- [Interface interativa (TUI)](#interface-interativa-tui)
- [Entrada e saída](#entrada-e-saída)
- [Arquivos existentes, duplicados e falhas](#arquivos-existentes-duplicados-e-falhas)
- [Progresso e interrupção](#progresso-e-interrupção)
- [Códigos de saída](#códigos-de-saída)
- [Configuração](#configuração)
- [Como o pipeline funciona](#como-o-pipeline-funciona)
- [Testes](#testes)
- [Limitações](#limitações)
- [Solução de problemas](#solução-de-problemas)
- [Arquivos legados](#arquivos-legados)
- [Estrutura do projeto](#estrutura-do-projeto)

## O que o projeto faz

- Converte arquivos `.md` em MP3 usando Kokoro em CPU.
- Remove a sintaxe de Markdown, HTML e CSS estrutural do texto falado.
- Preserva o conteúdo de código inline quando ele faz parte da leitura.
- Expande abreviações configuradas por idioma.
- Converte números, ordinais, porcentagens, valores monetários e intervalos
  numéricos para palavras.
- Divide textos longos em trechos de até 400 caracteres, respeitando sentenças
  e parágrafos.
- Insere pausas configuráveis entre sentenças e parágrafos.
- Gera MP3 mono, 24 kHz, 128 kbps, com escrita atômica do arquivo final.
- Processa vários arquivos em sequência, isolando falhas por arquivo.
- Não sobrescreve MP3 existentes.
- Detecta nomes de saída duplicados e informa as duas origens no resumo.
- Gera `falhas.txt` somente quando há falhas.
- Exibe progresso geral e progresso do arquivo atual.
- Trata `Ctrl+C` sem deixar MP3 parcial e sem mostrar traceback.
- Oferece TUI em português ou CLI adequada para scripts e terminais sem
  interação.

## Requisitos

- Linux.
- Docker Engine com o plugin Docker Compose v2 (`docker compose version`).
- Conexão com a internet na primeira execução, para baixar o modelo Kokoro.
- Espaço em disco para a imagem Docker e para o cache do modelo.
- Terminal interativo apenas se você quiser usar a TUI.

Não é necessário instalar Python, Kokoro, espeak-ng ou ffmpeg no host: a imagem
Docker já inclui essas dependências. O fluxo oficial é Docker; não é necessário
usar `nix-shell` nem criar uma `.venv` local.

O processamento é feito em CPU. Não há uso de GPU neste projeto.

## Primeiro uso

No diretório do projeto:

```bash
docker compose build app
```

Isso constrói a imagem `md-para-mp3:local`. Se você alterar o código da
aplicação, execute o build novamente. Alterações feitas apenas em `config/`
não exigem rebuild, porque esse diretório é montado no contêiner.

Para conferir a instalação:

```bash
./run.sh --help
./run.sh --version
```

O `run.sh` é o wrapper recomendado. Ele:

- verifica se `docker` e `docker compose` existem;
- exporta o `UID` e o `GID` do usuário atual, evitando arquivos de saída
  pertencentes a `root`;
- usa a pasta atual do host como entrada padrão;
- cria `audios_gerados/`, `.cache/huggingface/` e `config/` quando necessário;
- executa o contêiner com `--rm` e chama `python -m app` com os argumentos
  repassados.

Para outros comandos, como `pytest`, use `docker compose run` diretamente.

Nos exemplos deste README, `./run.sh` indica o wrapper no diretório do projeto.
Para converter outra pasta, use `INPUT_DIR=...` ou chame o wrapper pelo caminho
completo a partir da pasta de textos.

## Uso rápido

### TUI

Com um terminal interativo, execute o wrapper a partir da pasta que contém os
Markdown:

```bash
cd "$HOME/meus-textos"
/caminho/do/projeto/run.sh
```

Ou, a partir do diretório do projeto, informe a pasta de entrada:

```bash
INPUT_DIR="$HOME/meus-textos" ./run.sh
```

A TUI pergunta idioma, voz, velocidade e quais arquivos converter. A entrada
padrão é a pasta atual do host; a saída é sempre
`/caminho/do/projeto/audios_gerados/`.

Se você executar `./run.sh` na raiz do projeto sem `INPUT_DIR`, os próprios
`README.md`, `PROGRESSO.md` e `script.md` também entram na listagem de entrada.

### CLI

Processar todos os Markdown da pasta de entrada, sem confirmação:

```bash
cd "$HOME/meus-textos"
/caminho/do/projeto/run.sh --cli --yes
```

Processar arquivos específicos:

```bash
cd "$HOME/meus-textos"
/caminho/do/projeto/run.sh --files introducao.md --yes
/caminho/do/projeto/run.sh --files capitulo-1.md capitulo-2.md --yes
/caminho/do/projeto/run.sh --files partes/introducao.md --idioma en --voz af_heart --yes
```

Os caminhos de `--files` são relativos ao diretório de entrada, não ao diretório
do projeto. No exemplo acima, `partes/introducao.md` precisa existir dentro da
pasta de entrada.

Usar outra pasta como entrada:

```bash
INPUT_DIR="$HOME/meus-textos" /caminho/do/projeto/run.sh --cli --yes
```

Também é possível executar o compose diretamente:

```bash
INPUT_DIR="$HOME/meus-textos" docker compose run --rm app python -m app --cli --yes
```

Nesse caso, sem `INPUT_DIR`, o compose usa o diretório do projeto como entrada.
O wrapper `run.sh` é preferível porque também acerta as permissões do host.

## Modos de execução

| Situação | Modo |
| --- | --- |
| Sem argumentos, com terminal interativo | TUI |
| Sem argumentos, sem terminal interativo | CLI, processando todos os `.md` |
| Com `--files` | CLI, processando os arquivos indicados (salvo com `--tui`) |
| Com `--cli` | CLI, processando todos os `.md` |
| Com `--tui` | TUI, mesmo que existam outros argumentos, inclusive `--files` |
| Com `--yes` ou `-y` | Não pede confirmação antes de iniciar |

`--files` sozinho usa o modo texto. `--cli` força o modo texto. `--tui` força a
interface interativa, inclusive quando `--files` foi informado. `--cli` e
`--tui` são mutuamente exclusivos.

A confirmação de pré-voo da CLI só aparece quando há terminal interativo e
`--yes` não foi informado. Sem TTY, a conversão começa diretamente. Na TUI,
`--yes` suprime apenas a confirmação final; as perguntas de idioma, voz,
velocidade e arquivos continuam sendo feitas para os valores que não vieram
por argumento.

## Opções da CLI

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

Exemplos, executados a partir da pasta de entrada:

```bash
cd "$HOME/meus-textos"

# Português do Brasil com a voz padrão
/caminho/do/projeto/run.sh --files texto.md --idioma pt-br --yes

# Inglês americano, voz feminina e velocidade 1,1
/caminho/do/projeto/run.sh --files texto.md --idioma en --voz af_heart --velocidade 1,1 --yes

# Espanhol
/caminho/do/projeto/run.sh --files texto.md --idioma es --voz ef_dora --yes

# Várias ocorrências de --files
/caminho/do/projeto/run.sh --files a.md --files b.md --yes
```

A velocidade aceita vírgula ou ponto decimal. O intervalo é inclusivo:
`0,5` e `2,0` são válidos.

### Idiomas, vozes e códigos Kokoro

| Idioma | Código aceito | Código Kokoro | Voz padrão | Vozes disponíveis |
| --- | --- | --- | --- | --- |
| Português (Brasil) | `pt-br` | `p` | `pf_dora` | `pf_dora`, `pm_alex`, `pm_santa` |
| Inglês (Estados Unidos) | `en` | `a` | `af_heart` | `af_heart`, `af_alloy`, `af_aoede`, `af_bella`, `af_jessica`, `af_kore`, `af_nicole`, `af_nova`, `af_river`, `af_sarah`, `af_sky`, `am_adam`, `am_echo`, `am_eric`, `am_fenrir`, `am_liam`, `am_michael`, `am_onyx`, `am_puck`, `am_santa` |
| Espanhol | `es` | `e` | `ef_dora` | `ef_dora`, `em_alex`, `em_santa` |

A CLI também aceita alguns apelidos, como `pt`, `pt_br`, `português`, `en-us`,
`inglês`, `espanhol` e os códigos `p`, `a` e `e`. A voz precisa pertencer ao
idioma escolhido; uma voz de outro idioma gera erro.

## Interface interativa (TUI)

A TUI abre quando você executa sem argumentos em um terminal interativo, ou
quando usa `--tui`.

Fluxo:

1. Escolha do idioma.
2. Escolha da voz disponível para o idioma.
3. Definição da velocidade.
4. Seleção dos arquivos Markdown, com todos marcados por padrão.
5. Exibição do planejamento.
6. Confirmação para iniciar, exceto com `--yes`.

Os valores fornecidos por argumento não são perguntados novamente. Se você
informar `--idioma en`, a voz padrão será `af_heart`; se também informar
`--voz`, ela será preservada ao trocar o idioma na interface.

Use as setas e `Enter` para navegar. `Ctrl+C` cancela a operação e retorna o
código `130`. Se a TUI for solicitada sem terminal interativo, a aplicação
mostra um erro e orienta usar `--cli`.

## Entrada e saída

### Entrada

O wrapper `run.sh` usa por padrão a pasta atual do host e a monta como somente
leitura em `/app/input`:

```text
pasta-de-entrada/          (host, /app/input no contêiner)
├── capitulo-01.md
├── capitulo-02.md
└── partes/
    └── introducao.md
```

Regras de listagem:

- Apenas arquivos com extensão `.md`, sem diferenciar maiúsculas de minúsculas.
- A busca é recursiva.
- Arquivos e diretórios ocultos são ignorados.
- O diretório `audios_gerados/` é ignorado.
- Links simbólicos de diretórios não são seguidos.
- A ordem é estável e não diferencia maiúsculas de minúsculas.

`--files` aceita caminhos relativos à raiz de entrada. Caminhos absolutos,
segmentos `..` e caminhos que escapem da raiz são rejeitados. O arquivo precisa
existir, ser um arquivo regular e ter extensão `.md`.

Os Markdown devem estar em UTF-8. Um BOM UTF-8 é aceito; arquivos em outra
codificação geram falha naquele arquivo.

### Saída

A saída fica em `audios_gerados/`, ao lado do projeto, montada em `/app/output`:

```text
audios_gerados/
├── capitulo-01.mp3
├── capitulo-02.mp3
├── introducao.mp3
└── falhas.txt          # somente quando houver falhas
```

Os nomes são planos: subdiretórios não são reproduzidos na saída.
`partes/introducao.md` gera `audios_gerados/introducao.mp3`.

O MP3 é gravado primeiro em um arquivo temporário e substituído de forma
atômica. Um MP3 final só aparece depois que a conversão e a gravação terminam
com sucesso.

### Como regenerar um MP3

Um MP3 existente não é sobrescrito. Para regenerar, apague o arquivo desejado
e execute a conversão novamente:

```bash
rm audios_gerados/texto.mp3
INPUT_DIR="$HOME/meus-textos" ./run.sh --files texto.md --yes
```

## Arquivos existentes, duplicados e falhas

### MP3 já existente

Se `texto.mp3` já existe, o arquivo é pulado com a mensagem:

```text
pulado (já existe): o .mp3 não foi alterado.
```

O MP3 existente permanece exatamente como estava.

### Nomes de saída duplicados

Como a saída é plana, dois Markdown com o mesmo nome-base disputam o mesmo MP3:

```text
docs/a/texto.md
docs/b/texto.md
```

O primeiro é convertido para `texto.mp3`. O segundo é pulado com a mensagem:

```text
pulado (nome de saída já existe): o .mp3 não foi alterado.
```

O resumo mostra as duas origens completas, tanto a origem anterior quanto a
origem duplicada. Se o MP3 já existia antes da execução, o primeiro arquivo
recebe `pulado (já existe)` e os demais com o mesmo nome recebem
`pulado (nome de saída já existe)`.

### Falhas

Uma falha em um arquivo não interrompe os demais. Ao final, o resumo mostra
cada falha com o motivo. Se houver pelo menos uma falha, é criado:

```text
audios_gerados/falhas.txt
```

Formato:

```text
nome.md — motivo curto
```

Cada falha ocupa uma linha. O motivo tem no máximo 160 caracteres e quebras de
linha são convertidas em espaço. O relatório é escrito de forma atômica.

Quando não há falhas, um `falhas.txt` antigo é removido. O código de saída será
`1` se alguma falha tiver ocorrido.

As falhas mais comuns são:

- arquivo inexistente ou caminho inválido em `--files`;
- extensão diferente de `.md`;
- arquivo que não está em UTF-8;
- texto vazio depois da limpeza;
- problema ao carregar o modelo Kokoro;
- falha na síntese ou na conversão com ffmpeg;
- impossibilidade de gravar o MP3.

## Progresso e interrupção

Durante a conversão a CLI/TUI mostra duas barras:

- **Geral**: arquivos concluídos em relação ao total selecionado;
- **Arquivo atual**: trechos sintetizados do arquivo em processamento.

`Ctrl+C` é tratado em qualquer etapa, inclusive durante o carregamento do
modelo Kokoro. A aplicação:

- remove o MP3 temporário da gravação em andamento;
- não deixa MP3 final parcial;
- marca o arquivo atual e os seguintes como pendentes;
- exibe o resumo parcial;
- retorna o código `130`, sem traceback.

## Códigos de saída

| Código | Significado |
| --- | --- |
| `0` | Conversão concluída sem falhas; também pode indicar que não havia arquivos. |
| `1` | Houve uma ou mais falhas, ou ocorreu um erro de aplicação. |
| `2` | Erro de uso da CLI, como opção inválida ou argumento ausente. |
| `130` | Operação interrompida por `Ctrl+C`. |

Responder “não” a uma confirmação retorna `0`; `Ctrl+C` retorna `130`.

## Configuração

A configuração externa fica em `config/` e é montada como somente leitura em
`/app/config`. Edite os arquivos no host e execute novamente; não é necessário
rebuildar a imagem.

### `config/audio.json`

Define as pausas em milissegundos:

```json
{
  "pausa_paragrafo_ms": 300,
  "pausa_sentenca_ms": 150
}
```

Regras:

- Os dois valores são obrigatórios e devem ser inteiros.
- `pausa_paragrafo_ms` deve estar entre 300 e 500.
- `pausa_sentenca_ms` deve estar entre 50 e 299.
- A pausa entre sentenças deve ser menor que a pausa entre parágrafos.
- Chaves desconhecidas ou ausentes geram erro de configuração.

A pausa entre parágrafos é inserida entre trechos de parágrafos diferentes; a
pausa entre sentenças, entre sentenças do mesmo parágrafo. O último trecho não
recebe pausa adicional.

### `config/simbolos_removidos.txt`

Lista os símbolos e sequências removidos na limpeza final. O formato é uma
entrada por linha:

```text
# Linhas iniciadas por # são comentários.
*
&nbsp;
```

Regras:

- Linhas em branco e linhas iniciadas por `#` são comentários.
- Para remover o próprio caractere `#`, use `\#`.
- Para remover uma barra invertida literal, use `\\`.
- A ordem do arquivo não importa: entradas mais longas são aplicadas primeiro,
  evitando quebrar sequências como `&nbsp;`.
- Hífen, apóstrofo e sublinhado não são removidos por padrão, pois podem fazer
  parte de palavras, contrações e nomes.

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

Regras:

- Uma entrada por linha, no formato `chave=forma falada`.
- Linhas iniciadas por `#` são comentários.
- As chaves não diferenciam maiúsculas de minúsculas.
- Cada chave deve ser única no arquivo.
- Chave ou forma falada vazia gera erro com o número da linha.
- O arquivo do idioma escolhido precisa existir e não pode estar vazio.

As abreviações são expandidas antes da remoção final de símbolos e antes da
segmentação em trechos.

## Como o pipeline funciona

1. **Seleção**: a CLI/TUI lista os `.md` ou resolve os caminhos de `--files`.
2. **Leitura**: o Markdown é lido em UTF-8 (com BOM opcional).
3. **Limpeza estrutural** (`app/cleaner.py`): remove front matter, blocos de
   código, HTML estrutural, títulos, listas, tabelas, links, imagens, emojis e
   outras marcas de Markdown, preservando o texto falado.
4. **Normalização** (`app/normalizer.py`): expande abreviações e converte
   ordinais, moedas, porcentagens, intervalos, números e decimais para palavras.
5. **Limpeza final de símbolos** (`app/cleaner.py`): aplica a lista de
   `config/simbolos_removidos.txt`.
6. **Segmentação** (`app/chunking.py`): divide o texto em trechos de até 400
   caracteres e associa a pausa posterior de cada trecho.
7. **Síntese** (`app/tts.py`): usa Kokoro em CPU, com uma instância do pipeline
   reutilizada por idioma durante a fila.
8. **Áudio** (`app/audio.py`): concatena os trechos com silêncio, grava um WAV
   temporário, converte para MP3 mono/24 kHz/128 kbps com ffmpeg e substitui o
   destino de forma atômica.
9. **Fila** (`app/fila.py`): processa os arquivos em ordem, isola falhas, pula
   MP3 existentes, detecta duplicados, grava `falhas.txt` e trata `Ctrl+C`.
10. **Interface** (`app/cli.py`, `app/tui.py`): mostra planejamento, progresso e
    resumo, e devolve o código de saída.

## Testes

A suíte automatizada é executada dentro da imagem Docker:

```bash
docker compose run --rm app pytest
```

Para uma saída mais curta:

```bash
docker compose run --rm app pytest -q
```

Estado atual: **455 testes aprovados**.

Os testes não carregam o modelo Kokoro nem chamam ffmpeg real. A síntese usa um
pipeline falso e a gravação usa um executor injetado. Isso permite testar a
seleção de arquivos, a fila, os duplicados, as falhas, o progresso, a CLI, a TUI
e os códigos de saída sem depender de rede ou de áudio real.

O caminho real já foi exercitado em um smoke test curto: um Markdown em pt-BR
gerou um MP3 mono de 4,6 s a 128 kbps. Isso valida a integração básica, mas não
substitui uma bateria ampla com textos longos, outros idiomas e falhas reais.

### Teste manual com Kokoro e ffmpeg reais

Para validar o caminho completo em uma pasta de teste:

```bash
mkdir -p /tmp/entrada-teste
printf '# Teste\n\nEsta é uma frase curta para validar a síntese.\n' \
  > /tmp/entrada-teste/teste.md

INPUT_DIR=/tmp/entrada-teste ./run.sh --files teste.md --yes
```

O primeiro teste real pode demorar, porque o modelo Kokoro é baixado para
`.cache/huggingface/`. O MP3 deve aparecer em `audios_gerados/teste.mp3`.

Também existe o utilitário manual `scripts/testar_sintese.py`, mantido para
diagnóstico de um único arquivo:

```bash
INPUT_DIR=/tmp/entrada-teste \
  docker compose run --rm app python -m scripts.testar_sintese teste.md
```

Ele usa `/app/input` e `/app/output` e também carrega o Kokoro real. Para o fluxo
normal, prefira a CLI: ela inclui fila, progresso, tratamento de duplicados,
relatório de falhas e resumo.

## Limitações

- CSS solto fora de `<style>` e fora de blocos de código não é tratado pelo
  sanitizador. Esse conteúdo pode permanecer no texto falado; evite esse tipo
  de entrada.
- Apenas arquivos `.md` são aceitos. PDF, HTML, DOCX e imagens não são
  convertidos.
- Os arquivos precisam estar em UTF-8.
- A saída é plana. Dois arquivos com o mesmo nome-base não geram dois MP3; o
  segundo é pulado e o resumo informa as origens.
- MP3 existentes não são sobrescritos; é necessário apagá-los para regenerar.
- Arquivos e diretórios ocultos não são listados automaticamente.
- `--files` aceita somente caminhos relativos à raiz de entrada.
- O processamento é em CPU e pode ser lento em textos longos e na primeira
  execução, enquanto o modelo é carregado.
- A qualidade da pronúncia depende do Kokoro, do G2P de cada idioma e das
  abreviações configuradas.
- A suíte automatizada usa dublês; a conversão real com Kokoro e ffmpeg deve ser
  validada no ambiente de destino com o teste manual acima.

## Solução de problemas

### “Docker não foi encontrado” ou “Docker Compose não está disponível”

Instale o Docker Engine e o plugin Compose v2. Confira com:

```bash
docker --version
docker compose version
```

### A TUI não abre

A TUI exige `stdin` e `stdout` interativos. Em terminal sem TTY, use:

```bash
./run.sh --cli --yes
```

Se você pediu `--tui` explicitamente sem TTY, a aplicação retorna erro com essa
orientação.

### “Nenhum arquivo Markdown encontrado”

Confira a pasta de entrada:

```bash
INPUT_DIR="$PWD" ./run.sh --cli --yes
```

Lembre que arquivos ocultos, o diretório `audios_gerados/` e links simbólicos
não entram na listagem automática.

### “Arquivo de entrada não encontrado” ou caminho absoluto rejeitado

`--files` é relativo à raiz de entrada. Se a entrada é `$HOME/meus-textos`, use:

```bash
INPUT_DIR="$HOME/meus-textos" ./run.sh --files sub/texto.md --yes
```

Não use `/home/...` nem `../` em `--files`.

### O MP3 não foi gerado

Verifique:

- se há `audios_gerados/falhas.txt` e qual é o motivo registrado;
- se o Markdown tem texto falado depois da limpeza;
- se o arquivo está em UTF-8;
- se há espaço livre em disco;
- se o modelo Kokoro foi baixado corretamente.

### O MP3 foi pulado

Provavelmente já existe um arquivo com o mesmo nome em `audios_gerados/`.
Apague o MP3 e execute novamente. Se o motivo for
`pulado (nome de saída já existe)`, há outro Markdown com o mesmo nome-base;
veja as origens no resumo.

### Os arquivos de saída pertencem a `root`

Use `./run.sh`, que exporta `UID` e `GID`. Se você executou o compose
diretamente, confira as permissões de `audios_gerados/` e do cache.

### A primeira execução demora ou tenta acessar a internet

É esperado: o Kokoro precisa baixar o modelo. O cache fica em
`.cache/huggingface/` e é reutilizado nas próximas execuções. Não apague esse
diretório se quiser evitar o download novamente.

### Avisos do PyTorch/Kokoro em inglês

Alguns avisos vêm de bibliotecas externas (por exemplo, do G2P de inglês) e
podem aparecer no `stderr`. Eles não impedem a conversão. As mensagens da
aplicação e os resumos continuam em português.

## Arquivos legados

Os arquivos abaixo são preservados, mas não fazem parte do fluxo oficial em
Docker:

- `md_para_mp3.py`: script standalone antigo, com instalação manual de
  dependências. Use `python -m app` via Docker para o fluxo atual.
- `shell.nix`: ambiente Nix antigo. O fluxo oficial não usa `nix-shell`.
- `script.md`: anotação pessoal de comando antigo, mantida como referência.

Eles são excluídos da imagem Docker por `.dockerignore`.

## Estrutura do projeto

```text
.
├── app/
│   ├── __main__.py        # python -m app
│   ├── cli.py             # parser, execução, progresso e resumo
│   ├── tui.py             # interface interativa com InquirerPy
│   ├── fila.py            # fila, duplicados, falhas e Ctrl+C
│   ├── progresso.py       # barras Rich
│   ├── tts.py             # Kokoro e síntese por trechos
│   ├── audio.py           # WAV temporário, ffmpeg e gravação atômica
│   ├── cleaner.py         # limpeza de Markdown/HTML/CSS
│   ├── normalizer.py      # abreviações, números e símbolos falados
│   ├── chunking.py        # segmentação e pausas
│   ├── configuracao.py    # leitura e validação da configuração
│   ├── caminhos.py        # entrada, saída e nomes planos
│   ├── idiomas.py         # idiomas, códigos Kokoro e vozes
│   └── erros.py           # exceções próprias
├── config/
│   ├── audio.json
│   ├── simbolos_removidos.txt
│   ├── abreviacoes_pt-br.txt
│   ├── abreviacoes_en.txt
│   └── abreviacoes_es.txt
├── tests/                 # suíte pytest
├── scripts/
│   └── testar_sintese.py  # diagnóstico manual opcional
├── Dockerfile
├── docker-compose.yml
├── requirements.txt
├── run.sh
├── pytest.ini
├── README.md
└── PROGRESSO.md
```

Diretórios gerados em tempo de execução:

- `audios_gerados/`: MP3 e, quando necessário, `falhas.txt`.
- `.cache/huggingface/`: cache persistente do modelo.
- `config/`: configuração editável no host.
