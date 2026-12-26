Diretrizes de Publicação no GitHub

Este documento define as regras obrigatórias e as melhores práticas que a IA deve seguir ao preparar, estruturar e publicar este projeto no GitHub.

1. Segurança e Proteção de Dados (Prioridade Máxima)

Antes de qualquer commit ou push, verifique rigorosamente se há dados sensíveis expostos:

Nunca comite segredos: Chaves de API, tokens de acesso, senhas, credenciais de banco de dados ou certificados privados.

Arquivos de ambiente: Garanta que arquivos .env, .env.local ou equivalentes estejam listados no .gitignore.

Template de ambiente: Se o projeto utilizar variáveis de ambiente, crie ou atualize um arquivo .env.example contendo apenas as chaves (sem os valores reais) e um breve comentário explicativo.

2. Higienização do Repositório

.gitignore adequado: Certifique-se de que existe um .gitignore compatível com a linguagem/framework do projeto (ex.: ignorando node_modules/, dist/, build/, __pycache__/, .venv/, .DS_Store, arquivos de log e pastas de IDE como .vscode/ ou .idea/).

Remoção de lixo: Não inclua arquivos temporários, dumps de banco de dados locais ou código morto comentado.

3. Documentação Essencial

Todo repositório publicado deve conter, no mínimo, um README.md claro e bem formatado com:

Título e Descrição: O que o projeto faz e qual problema resolve.

Tecnologias Utilizadas: Principais linguagens, frameworks e bibliotecas.

Pré-requisitos: O que é necessário ter instalado para rodar o projeto.

Instalação e Uso: Passo a passo claro com comandos copiáveis para clonar, instalar dependências, configurar variáveis de ambiente e executar localmente.

Licença: Indicação da licença do projeto (ex.: MIT), acompanhada do arquivo LICENSE na raiz, caso aplicável.

4. Padrão de Branches e Commits

Branch principal: Utilize main como nome da branch padrão (evite master).

Conventional Commits: Escreva todas as mensagens de commit em português ou inglês (mantendo a consistência com o restante do projeto) seguindo o padrão:

feat: nova funcionalidade

fix: correção de bug

docs: alterações apenas na documentação

style: formatação, ponto e vírgula, espaços (sem alteração lógica)

refactor: refatoração de código

chore: atualização de dependências, tarefas de build ou configurações

Commits atômicos: Agrupe alterações relacionadas. Para a publicação inicial, utilize chore: initial project setup ou feat: initial release.

5. Qualidade e Validação Pré-Publicação

Antes de executar o push final:

Execute os testes automatizados (se existirem) e garanta que estão passando.

Execute o comando de build/compilação (se aplicável) para confirmar que não há erros de sintaxe ou dependências quebradas.

Verifique o git status e o git diff --staged para inspecionar exatamente o que será enviado.

6. Fluxo de Publicação Passo a Passo

Ao receber a instrução para publicar no GitHub, siga esta ordem:

Auditar segurança e validar o .gitignore.

Validar/atualizar o README.md e o .env.example (se aplicável).

Rodar verificação de lint/build/testes disponíveis.

Inicializar o repositório Git (git init -b main), caso ainda não exista.

Adicionar os arquivos (git add .) e revisar com git status.

Criar o commit seguindo o padrão Conventional Commits.

Configurar o repositório remoto (git remote add origin <URL>) ou criar via GitHub CLI (gh repo create).

Enviar os arquivos (git push -u origin main).

Confirmar e reportar: Informe ao usuário o link do repositório criado, o hash do commit e um resumo do que foi publicado.

7. Restrições Absolutas

Nunca execute git push --force na branch main sem autorização explícita do usuário.

Nunca altere configurações de visibilidade (público/privado) sem confirmar com o usuário — na dúvida, crie como privado.

Se encontrar qualquer credencial exposta durante a revisão, pare o processo imediatamente e alerte o usuário antes de continuar.
