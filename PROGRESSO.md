# Progresso do projeto

Projeto de conversão de arquivos Markdown em MP3 com Kokoro TTS, executado em Docker e voltado a hosts Linux.

Última atualização: 11/12/2026.

## Checklist das etapas

- [x] **Etapa 0 — Planejamento** — concluída e aprovada.
- [x] **Etapa 1 — Infraestrutura Docker** — concluída e aprovada.
- [x] **Etapa 2 — Núcleo e configuração** — concluída e aprovada.
- [x] **Etapa 3 — Sanitizador (cleaner)** — concluída e aprovada.
- [x] **Etapa 4 — Normalizador (normalizer)** — concluída e aprovada.
- [x] **Etapa 5 — Chunking e síntese (tts)** — concluída e aprovada.
- [x] **Etapa 6 — Fila e tolerância a falhas (fila)** — concluída e aprovada.
- [x] **Etapa 7 — CLI e TUI** — concluída e aprovada.
- [x] **Etapa 8 — README e revisão final** — concluída; aguardando aprovação.

## Decisões já tomadas

- **A1 — CLI e `--yes`:** com `--files` (sem `--tui`), o modo CLI processa diretamente. Uma confirmação de pré-voo é opcional e só aparece quando houver TTY; `--yes` suprime essa confirmação. Sem TTY, o processamento segue direto.
- **B — Diretório de entrada:** o padrão é a pasta atual do host (`INPUT_DIR="$PWD"`). A navegação inclui subpastas. Diretórios ocultos e `audios_gerados` serão ignorados na varredura.
- **C — Código inline:** o conteúdo permanece como texto e apenas as crases são removidas. A limpeza final de símbolos continua valendo para esse conteúdo.
- **D1 — Arquivos legados:** `md_para_mp3.py` e `shell.nix` não serão removidos sem pedido explícito. O `script.md` também foi mantido e documentado na Etapa 8. Posteriormente, o `shell.nix` foi removido por pedido explícito.
- **E — Limpeza em duas fases:** primeiro ocorre a limpeza estrutural de Markdown/HTML/CSS, depois a normalização e, por fim, a limpeza de símbolos configuráveis. Essa ordem preserva `%`, moedas, ordinais e hífens de intervalo até a normalização.
- **Sanitizador (Etapa 3):** front matter, blocos de código, HTML/CSS, imagens, destinos de links, URLs soltas e marcação estrutural são removidos; código inline e texto falado são preservados. Tabelas são removidas por completo, incluindo cabeçalho, separador e linhas de dados.
- **Emojis:** são removidos por faixas Unicode, incluindo seletores de variação (`FE0F`) e juntadores (`200D`), sem afetar acentos, `ñ`, `¿`, `¡` nem a pontuação `. , ? ! : ;`.
- **Símbolos contextuais (Etapa 3):** hífen solto, `--`, sublinhado solto e apóstrofo isolado são removidos; hífen entre números ou palavras, sublinhado interno e contrações são preservados.
- **CSS solto:** CSS fora de `<style>` e de blocos de código não é tratado; a limitação está documentada no `README.md`.
- **Normalizador (Etapa 4):** expande abreviações do idioma, converte números, decimais, porcentagens, moedas e ordinais em palavras e transforma `-` e `–` entre números em intervalo (`22-31`, `22–31`). Entre palavras, `-`, `–` e `—` não viram intervalo; o travessão `—` permanece como pausa de fala. A limpeza final da Etapa 3 continua removendo hífen solto.
- **Números e moedas (Etapa 4):** separadores de milhar e decimal seguem o idioma; valores monetários usam singular/plural, centavos e conectivo do idioma. `1.000.000` vira `um milhão`. Números negativos não são interpretados como intervalo.
- **Abreviações (Etapa 4):** as ambíguas conhecidas (`No.`, `in.`, `p.`, `ch.`, `sec.`, `Est.`, `par.`, `cap.`, `art.`) só são expandidas quando seguidas de número; as demais são expandidas sem essa restrição. O ponto final é preservado quando a abreviação também encerra a frase (`etc.` → `et cetera.`).
- **Fallback (Etapa 4):** se a conversão de um trecho falhar, o trecho original é mantido e nenhuma exceção é propagada; os demais trechos continuam sendo normalizados.
- **Pausa de fala (Etapa 3/4):** testes no sanitizador confirmam que `—` e `–` isolados entre palavras permanecem no texto, representando pausa, e não intervalo.
- **Datas e horas (Etapa 4):** não há normalização especial. Datas como `22/05/2026` têm os números convertidos e mantêm as barras até a limpeza final; horas como `10:30` viram `dez:trinta` e mantêm os dois-pontos.
- **Chunking (Etapa 5):** o texto é dividido em parágrafos por linhas em branco e em sentenças por `.`, `!`, `?` ou `…`. Cada trecho tem no máximo 400 caracteres; sentenças longas são quebradas em espaços e palavras isoladas maiores que o limite são divididas. O limite de 400 foi escolhido porque o Kokoro trunca fonemas acima de 510 tokens e, para idiomas diferentes do inglês, já subdivide internamente em blocos de aproximadamente 400 caracteres. A quebra de sentença exige que a continuação comece com maiúscula, dígito ou sinal de abertura; assim, `et cetera.` seguido de minúscula não quebra a frase. A pausa de sentença é aplicada entre sentenças do mesmo parágrafo, a pausa de parágrafo entre parágrafos e o último trecho não recebe pausa.
- **Síntese Kokoro (Etapa 5):** o import do Kokoro é tardio; o pipeline é criado em CPU e armazenado na instância de `Sintetizador`, sendo reutilizado nas chamadas seguintes. A síntese aceita o `Result.audio` atual do Kokoro e o formato antigo de tupla, converte tensores para NumPy e valida voz e velocidade com as exceções próprias do projeto.
- **Áudio (Etapa 5):** as amostras são normalizadas para `float32` mono em 24 kHz; as pausas são inseridas como silêncio. A gravação cria um WAV temporário, converte com ffmpeg/libmp3lame em 128 kbps e substitui o MP3 final atomicamente com `os.replace`.
- **Imagem Docker:** o tamanho de aproximadamente 2,9 GB foi aceito.
- **Vozes padrão:** pt-BR usa `pf_dora`; inglês americano usa `af_heart`; espanhol usa `ef_dora`.
- **Idiomas suportados:** somente português do Brasil (`lang_code='p'`), inglês americano (`'a'`) e espanhol (`'e'`).
- **Cache do Hugging Face:** bind mount persistente em `./.cache/huggingface`, montado em `/cache/huggingface`.
- **Diretório de saída:** `./audios_gerados` no host, montado em `/app/output`, com os MP3 diretamente na raiz e sem espelhar subpastas.
- **Configuração:** `./config` é montado como somente leitura em `/app/config`, para editar símbolos e abreviações sem rebuildar a imagem.
- **Permissões:** o wrapper `run.sh` exporta `UID` e `GID`; o compose executa com o usuário do host.
- **Códigos de saída:** `0` sem falhas, `1` quando houver uma ou mais falhas e `130` em interrupção por `Ctrl+C`.
- **Pausas:** 300 ms entre parágrafos e 150 ms entre sentenças, configuráveis em `config/audio.json`, com a pausa entre parágrafos validada entre 300 e 500 ms.
- **Pausa entre sentenças:** validada entre 50 e 299 ms e sempre menor que a pausa entre parágrafos, para não haver inversão.
- **Formato de áudio:** MP3 mono, 24 kHz, 128 kbps, gerado a partir de WAV temporário e ffmpeg, com escrita atômica.
- **Pipeline Kokoro:** uma instância por idioma, criada uma única vez e reutilizada durante a fila.
- **Fila (Etapa 6):** os arquivos são processados em ordem; caminhos relativos são resolvidos contra o diretório de entrada. Um MP3 já existente é pulado antes de carregar configuração ou sintetizador. Falhas por arquivo são isoladas e não interrompem os demais. Nomes planos duplicados usam dois status distintos: o primeiro arquivo fornece o MP3 e os seguintes ficam como `pulado (nome de saída já existe)`; o MP3 existente recebe `pulado (já existe)`. O resultado de cada duplicado guarda um `ConflitoSaida` com o caminho completo da origem anterior e da origem duplicada.
- **Relatório de falhas (Etapa 6):** `falhas.txt` só existe quando há uma ou mais falhas. Sem falhas, um relatório antigo é removido. Cada falha ocupa uma linha no formato `nome.md — motivo curto`; o motivo tem no máximo 160 caracteres e quebras de linha são normalizadas para espaço. A escrita do relatório é atômica.
- **Cache da fila (Etapa 6):** configuração e sintetizador são mantidos em cache por idioma. A mesma instância de `Fila` pode processar chamadas com idiomas diferentes e reutiliza os objetos já criados.
- **Resumo da fila (Etapa 6):** `ResultadoFila` expõe os grupos `concluidos`, `pulados`, `falhas` e `pendentes`, além de `duplicados` e de `resumo` (`ResumoFila`). Os itens pulados carregam a mensagem de que o `.mp3` não foi alterado; os itens com falha carregam o motivo.
- **Interrupção (Etapa 6):** `Ctrl+C` é capturado pela fila. O arquivo atual é marcado como pendente, os seguintes também, e o temporário da gravação em andamento é removido. O MP3 final só aparece depois da gravação atômica completa, sem deixar arquivo parcial. O resultado parcial informa `interrompido=True` e `codigo_saida=130`; a fila não chama `sys.exit()`.
- **CLI e TUI (Etapa 7):** `app/cli.py` concentra o parser, a resolução de caminhos, a execução da fila, as barras e o resumo; `app/tui.py` usa `InquirerPy` para escolher idioma, voz, velocidade e arquivos; `app/__main__.py` habilita `python -m app`. Toda a interface e as mensagens são em português do Brasil.
- **Modos da Etapa 7:** sem argumentos e com TTY, abre a TUI; sem TTY, processa todos os Markdown no modo CLI. `--files` e `--cli` forçam o modo texto; `--tui` força a interface interativa. `--yes` suprime a confirmação de pré-voo e a confirmação final da TUI.
- **Opções da CLI:** `--files`, `--yes/-y`, `--idioma/--language`, `--voz/--voice`, `--velocidade/--speed`, `--cli`, `--tui` e `--version`.
- **`--files`:** cada caminho é obrigatoriamente relativo à raiz de entrada (`/app/input` no Docker, ou `INPUT_DIR`). Caminhos absolutos, com `..` ou que escapem da raiz são rejeitados.
- **Progresso da Etapa 7:** a fila emite início de arquivo e progresso por trecho; `Sintetizador.sintetizar_trechos` informa cada trecho concluído. A CLI/TUI mantém duas barras Rich: `Geral`, com o total de arquivos, e `Arquivo atual`, com o total de trechos do arquivo em síntese.
- **Ctrl+C durante o modelo (Etapa 7):** se a interrupção ocorrer durante o carregamento do Kokoro, a fila devolve o resultado parcial, a CLI/TUI exibe o resumo com os pendentes e o código é `130`, sem traceback.
- **Resumo da CLI/TUI:** mostra concluídos, pulados (com o aviso de que o MP3 não foi alterado), falhas com motivos, pendentes, relatório de falhas e as duas origens completas dos nomes duplicados.
- **Exceções:** todas as falhas internas usarão exceções próprias; `sys.exit()` não será usado dentro da fila.
- **Configuração externa:** símbolos em `config/simbolos_removidos.txt`, abreviações em `config/abreviacoes_<idioma>.txt` e pausas em `config/audio.json`.
- **Símbolos protegidos:** sublinhado, hífen e apóstrofo não entram na lista final de remoção, pois podem fazer parte de palavras, intervalos e contrações; o sanitizador os tratará com contexto.
- **Velocidade:** aceita valores numéricos de 0,5 a 2,0, inclusive com vírgula decimal na entrada.
- **Nomes de saída:** usam apenas o nome-base do Markdown e extensão `.mp3`, sem reproduzir subdiretórios.
- **Versões:** as dependências diretas estão fixadas em `requirements.txt`; o torch vem exclusivamente do índice CPU oficial do PyTorch.
- **Modelo spaCy:** `en_core_web_sm` é embutido na imagem para o G2P de inglês não baixar nada em tempo de execução.
- **README (Etapa 8):** documentação consolidada em português do Brasil, cobrindo visão geral, requisitos, build, TUI, CLI, opções, entrada/saída, duplicados, falhas, `Ctrl+C`, códigos de saída, configuração, pipeline, testes, limitações, solução de problemas e arquivos legados.
- **Revisão final (Etapa 8):** Docker, `run.sh`, montagens, permissões, mensagens e configuração foram conferidos. O README mantém a limitação de CSS solto fora de `<style>` e de blocos de código.
- **Script manual (Etapa 8):** `scripts/testar_sintese.py` foi revisado e mantido como diagnóstico opcional de um único arquivo com Kokoro e ffmpeg reais; sua ajuda também foi traduzida para português. O fluxo normal continua sendo a CLI/TUI.
- **Wrapper (Etapa 8):** `run.sh` agora executa explicitamente `python -m app "$@"`. Sem isso, opções como `--files` eram interpretadas pelo Compose como o comando do contêiner; o problema foi encontrado no smoke test real e corrigido.
- **Smoke real (Etapa 8):** um Markdown curto em pt-BR foi convertido via `run.sh --files teste.md --yes`; o resultado foi um MP3 mono de 4,6 s a 128 kbps. O arquivo de teste foi removido depois da verificação.

## Arquivos já criados

Arquivos-fonte do projeto:

- `Dockerfile`
- `docker-compose.yml`
- `.dockerignore`
- `.gitignore`
- `requirements.txt`
- `run.sh`
- `pytest.ini`
- `README.md`
- `PROGRESSO.md`
- `app/__init__.py`
- `app/erros.py`
- `app/idiomas.py`
- `app/configuracao.py`
- `app/caminhos.py`
- `app/cleaner.py`
- `app/normalizer.py`
- `app/chunking.py`
- `app/audio.py`
- `app/tts.py`
- `app/fila.py`
- `app/progresso.py`
- `app/cli.py`
- `app/tui.py`
- `app/__main__.py`
- `scripts/__init__.py`
- `scripts/testar_sintese.py`
- `config/simbolos_removidos.txt`
- `config/abreviacoes_pt-br.txt`
- `config/abreviacoes_en.txt`
- `config/abreviacoes_es.txt`
- `config/audio.json`
- `tests/test_erros.py`
- `tests/test_idiomas.py`
- `tests/test_configuracao.py`
- `tests/test_caminhos.py`
- `tests/test_cleaner.py`
- `tests/test_normalizer.py`
- `tests/test_chunking.py`
- `tests/test_audio.py`
- `tests/test_tts.py`
- `tests/test_fila.py`
- `tests/test_progresso.py`
- `tests/test_cli.py`
- `tests/test_tui.py`

Diretórios gerados ou preparados em tempo de execução:

- `audios_gerados/` — saída dos MP3 e do `falhas.txt` quando houver falhas.
- `.cache/huggingface/` — cache persistente do Hugging Face.
- `config/` — configuração externa pronta para edição sem rebuild.

Arquivos legados preservados:

- `md_para_mp3.py`
- `script.md`

## Testes

- Comando: `docker compose run --rm app pytest`.
- Resultado da Etapa 2: **174 testes aprovados**.
- Resultado da Etapa 3: **247 testes aprovados**.
- Testes adicionais de pausa de fala para `—` e `–`: **2 testes aprovados**.
- Resultado da Etapa 4: **336 testes aprovados**.
- Confirmações finais antes da Etapa 5: **11 testes aprovados** (fallback por trecho, `Capítulo 22`, `-5`, `1.000.000`, `etc.` no fim de frase e comportamento atual de datas/horas).
- Resultado da Etapa 5: **405 testes aprovados**.
- Testes novos da Etapa 5: **69 testes aprovados** (chunking, áudio e síntese com dublês).
- Resultado da Etapa 6: **426 testes aprovados**.
- Testes novos da Etapa 6: **21 testes aprovados** (20 da fila com sintetizador e gravação falsos, cache por idioma, falhas, saída plana, duplicados com origens, interrupção por `Ctrl+C` e códigos de saída; 1 da gravação de áudio interrompida com remoção do temporário).
- Resultado da Etapa 7: **455 testes aprovados**.
- Testes novos da Etapa 7: **29 testes aprovados** (14 da CLI e do resumo, 8 da TUI, 5 das barras de progresso, 1 do callback por trecho na síntese e 1 do progresso por arquivo na fila).
- Resultado da Etapa 8: **455 testes aprovados** (a etapa foi de documentação e revisão, sem alterar a suíte).
- Smoke test real da Etapa 8: **1 MP3 gerado** a partir de um Markdown curto em pt-BR, com 4,6 s de duração e 128 kbps; o arquivo de teste foi removido após a verificação.
- O arquivo `config/simbolos_removidos.txt` tem teste de regressão garantindo que linhas de título sejam sempre comentários iniciados por `#`.
- Os testes automatizados não carregam o modelo Kokoro nem chamam ffmpeg real; a síntese usa um pipeline falso e a conversão usa um executor injetado. A fila usa fábricas e funções de gravação falsas.

## Pendências conhecidas

- O cache do Hugging Face contém o `config.json` e os pesos do Kokoro; o smoke test real de um arquivo curto concluiu a síntese e a gravação com ffmpeg.
- A validação real ampla ainda está pendente: textos longos, múltiplos idiomas e vozes, caracteres especiais e falhas reais de síntese/gravação não foram exercitados.
- A CLI foi exercitada com dublês e com um smoke test real curto; a TUI ainda foi validada apenas com dublês.
- `scripts/testar_sintese.py` foi mantido como diagnóstico manual opcional; o fluxo normal é a CLI/TUI, e o README documenta o comando de teste real via CLI.
- Avisos externos do PyTorch, do Hugging Face e do G2P podem aparecer em inglês no `stderr`; eles não impedem a conversão.
- Os arquivos legados `md_para_mp3.py` e `script.md` continuam no projeto, documentados como legado e excluídos da imagem Docker. O `shell.nix` foi removido por pedido explícito.

## Próximo passo

**Aguardando a aprovação da Etapa 8.** Nenhuma etapa posterior deve ser iniciada antes dessa confirmação.
