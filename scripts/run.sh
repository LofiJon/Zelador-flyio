#!/usr/bin/env bash
# Sobe o Zelador dentro do Sprite. Chamado pelo serviço registrado no Sprite.
set -euo pipefail
cd "$(dirname "$0")/.."

ENV_FILE="${ZELADOR_ENV_FILE:-$HOME/.zelador.env}"
if [ -f "$ENV_FILE" ]; then
  set -a; . "$ENV_FILE"; set +a
fi

# Se houver um conector Claude (ou de chave da Anthropic) liberado para este Sprite,
# o Claude Code fala com a API pelo gateway da Fly e nenhuma chave fica no Sprite.
if command -v sprite-env >/dev/null && [ -z "${ANTHROPIC_BASE_URL:-}" ]; then
  base="$(sprite-env connectors find claude 2>/dev/null | python3 -c 'import json,sys
try:
    d=json.load(sys.stdin)
    print(d["connector"]["gateway_base_url"] if d.get("match")=="connected" else "")
except Exception:
    print("")')"
  if [ -n "$base" ]; then
    export ANTHROPIC_BASE_URL="$base"
    export ANTHROPIC_API_KEY="${ANTHROPIC_API_KEY:-gateway}"
  fi
fi

exec python3 -m zelador serve
