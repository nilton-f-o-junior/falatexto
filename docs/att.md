# Melhorias recomendadas para a TUI

## Recomendação principal

Evoluir a TUI atual mantendo **InquirerPy + Rich**, antes de considerar uma
migração para **Textual**. A maior parte do ganho vem de fluxo e feedback, não
de uma interface full-screen.

Só recomendaria Textual se a intenção for transformar o app em um dashboard com
árvore de arquivos, painel lateral e logs ao vivo — isso adiciona dependência,
reescrita dos testes e mais manutenção.

## Prioridades práticas

### Ganhos rápidos (baixo esforço, alto impacto)

1. **Loop de sessão em vez de execução única**
   - Ao final, oferecer “Converter outros arquivos?” / “Alterar configurações” /
     “Sair”. Hoje o usuário precisa reiniciar o container após cada lote.
   - Importante: hoje `executar_conversao` cria uma nova `Fila` a cada chamada,
     então voltar ao menu recarregaria o Kokoro. Para o ganho real de
     velocidade, reaproveitar a instância da `Fila`/`Sintetizador` durante a
     sessão (o cache por idioma já existe em `Fila`).

2. **Seleção de arquivos mais informativa**
   - Marcar por padrão só os que ainda não têm MP3 correspondente, não todos.
   - Mostrar ao lado de cada arquivo: “já convertido”, tamanho/estimativa de
     fala e aviso de colisão de nome de saída (dois `.md` em subpastas
     diferentes gerando o mesmo `.mp3`). Hoje isso só aparece como “pulado”
     durante a execução.
   - Adicionar opções “Todos / Nenhum / Pendentes” e filtro por caminho para
     pastas grandes.

3. **Voz e velocidade mais guiadas**
   - As 20 vozes de inglês aparecem como códigos crípticos (`af_heart`,
     `am_onyx`…). Vale rotular gênero/idioma ou oferecer uma prévia curta
     (“gerar amostra”) — mesmo que apenas salve um MP3 de demonstração.
   - Trocar texto livre de velocidade por presets (`0,75 / 1,0 / 1,25 / 1,5`)
     com opção “personalizado”, evitando erros de digitação.

4. **Cabeçalho e pré-voo mais claros**
   - Mostrar desde o início uma `Panel` com diretório de entrada, saída,
     quantidade de Markdown encontrados e último diretório usado.
   - Permitir **voltar/editar** qualquer escolha antes de confirmar a conversão.

### Progresso e feedback

5. **Estágio de carregamento do modelo**
   - Hoje, ao iniciar, a barra fica parada em 0 enquanto o Kokoro carrega.
   - Emitir um callback de estágio (`carregando modelo`, `lendo`,
     `sintetizando`, `gravando`) e exibir “Carregando modelo Kokoro…” deixa a
     espera compreensível.

6. **Progresso mais rico**
   - Adicionar `TimeRemainingColumn`/ETA, histórico/lista ao vivo dos arquivos
     já concluídos com status colorido.
   - Ao final, exibir um painel com os MP3 gerados e o caminho
     clicável/copiável. Manter o resumo no scrollback também é útil para
     copiar.

7. **Diretórios configuráveis pela TUI**
   - Hoje entrada/saída dependem de `INPUT_DIR`/`OUTPUT_DIR`.
   - Um seletor de diretório com autocomplete (já há `prompt-toolkit` como
     dependência) evita depender de variáveis de ambiente.

8. **Configurações avançadas**
   - Expor as pausas de `config/audio.json` (`pausa_paragrafo_ms`,
     `pausa_sentenca_ms`) em um submenu “Avançado”, já que o núcleo suporta
     isso.

### Qualidade e manutenção

9. **Separar controlador de prompts**
   - Hoje `tui.py` mistura fluxo e chamadas diretas ao `inquirer`, e os testes
     fazem monkeypatch do módulo e verificam a ordem das chamadas.
   - Extrair um estado/controlador da TUI facilita voltar etapas, manter sessão
     e testar regras sem terminal.

10. **Testes reais de terminal**
    - Os testes atuais só usam dublês (o próprio `PROGRESSO.md` registra que a
      TUI só foi validada assim).
    - Vale adicionar um smoke test em PTY (largura estreita, cancelamento,
      confirmação) para pegar problemas de renderização do InquirerPy/Rich.

11. **Ajuste de consistência**
    - `_executar_tui` chama `executar_conversao` sem `diretorio_config`,
      enquanto a CLI passa `diretorio_config_padrao()`. Alinhar isso evita
      divergência caso a configuração saia do padrão.

## Roteiro sugerido

- **Fase 1:** loop de sessão com reuso do sintetizador + seleção de arquivos
  com status/colisões + pré-voo editável.
- **Fase 2:** estágio de carregamento, ETA/histórico ao vivo, diretórios e
  configurações avançadas.
- **Fase 3:** testes em PTY e, só então, avaliar `Textual` se ainda houver
  demanda por uma interface full-screen.
