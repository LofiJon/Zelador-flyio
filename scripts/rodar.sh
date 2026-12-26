#!/usr/bin/env bash
# Analisa de novo uma run, na mão, mostrando tudo. Uso: rodar.sh RUN_ID [OWNER/REPO]
cd "$(dirname "$0")/.."
set -a; . "$HOME/.zelador.env"; set +a
python3 -m zelador run "${2:-LofiJon/Zelador-flyio}" "$1"
latest="$(ls -t "${ZELADOR_DATA_DIR:-$HOME/zelador-data}"/relatorios/*.md 2>/dev/null | head -1)"
[ -n "$latest" ] && { echo; echo "===== relatório ====="; cat "$latest"; }
