#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"

if ! command -v docker >/dev/null 2>&1; then
    echo "Erro: o Docker não foi encontrado no PATH." >&2
    exit 1
fi

if ! docker compose version >/dev/null 2>&1; then
    echo "Erro: o plugin Docker Compose não está disponível." >&2
    exit 1
fi

# O UID é uma variável somente leitura do bash, mas pode ser exportada.
# O GID não existe por padrão e precisa ser obtido do sistema.
export UID
GID="$(id -g)"
export GID

# O diretório de entrada padrão é o diretório atual do host.
INPUT_DIR="${INPUT_DIR:-$PWD}"
if [[ ! -d "$INPUT_DIR" ]]; then
    echo "Erro: diretório de entrada não encontrado: $INPUT_DIR" >&2
    exit 1
fi
INPUT_DIR="$(realpath "$INPUT_DIR")"
export INPUT_DIR

# Cria os diretórios do host antes do Docker para que pertençam ao usuário atual.
mkdir -p \
    "$SCRIPT_DIR/audios_gerados" \
    "$SCRIPT_DIR/.cache/falatexto" \
    "$SCRIPT_DIR/.cache/huggingface" \
    "$SCRIPT_DIR/config"

exec docker compose \
    -f "$SCRIPT_DIR/docker-compose.yml" \
    run --rm app python -m app "$@"
