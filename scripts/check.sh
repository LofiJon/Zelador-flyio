#!/usr/bin/env bash
# Confere conector GitHub, Claude Code e configuração do Zelador no Sprite.
cd "$(dirname "$0")/.."
set -a; . "$HOME/.zelador.env"; set +a
python3 -m zelador check
