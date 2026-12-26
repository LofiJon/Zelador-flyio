#!/usr/bin/env bash
# Teste rápido: o Claude Code responde quando chamado pelo Zelador?
cd "$(dirname "$0")/.."
set -a; . "$HOME/.zelador.env"; set +a
claude -p "Responda só: ok" --output-format json; echo "código de saída: $?"
