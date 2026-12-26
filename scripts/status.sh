#!/usr/bin/env bash
# Mostra as últimas runs tratadas e o relatório mais recente.
cd "$(dirname "$0")/.."
set -a; . "$HOME/.zelador.env"; set +a
python3 -m zelador status
latest="$(ls -t "${ZELADOR_DATA_DIR:-$HOME/zelador-data}"/relatorios/*.md 2>/dev/null | head -1)"
if [ -n "$latest" ]; then
  echo; echo "===== $latest ====="; cat "$latest"
fi
