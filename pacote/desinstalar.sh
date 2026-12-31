#!/usr/bin/env bash
# Fallout 2 PT-BR: desinstalador para Linux e macOS. Uso: bash desinstalar.sh [--jogo "<pasta do jogo>"]
exec bash "$(cd "$(dirname "$0")" && pwd)/instalar.sh" --desinstalar "$@"
