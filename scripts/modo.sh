#!/usr/bin/env bash
# Liga ou desliga a escrita no GitHub. Uso: modo.sh real | modo.sh seguro
set -euo pipefail
ENV_FILE="$HOME/.zelador.env"
case "${1:-}" in
  real)   value=0 ;;
  seguro) value=1 ;;
  *) echo "Uso: modo.sh real|seguro"; exit 2 ;;
esac
if grep -q '^ZELADOR_DRY_RUN=' "$ENV_FILE"; then
  sed -i "s/^ZELADOR_DRY_RUN=.*/ZELADOR_DRY_RUN=$value/" "$ENV_FILE"
else
  echo "ZELADOR_DRY_RUN=$value" >> "$ENV_FILE"
fi
"$(dirname "$0")/reiniciar.sh" >/dev/null || true
if [ "$value" = 0 ]; then
  echo "Modo real: o Zelador agora abre draft PRs e issues no GitHub."
else
  echo "Modo seguro: o Zelador só grava relatórios, sem escrever no GitHub."
fi
