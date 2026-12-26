#!/usr/bin/env bash
# Gera um segredo novo para o webhook, reinicia o Zelador e imprime o segredo.
set -euo pipefail
ENV_FILE="$HOME/.zelador.env"
secret="$(python3 -c 'import secrets; print(secrets.token_hex(32))')"
sed -i "s/^ZELADOR_WEBHOOK_SECRET=.*/ZELADOR_WEBHOOK_SECRET=$secret/" "$ENV_FILE"
"$(dirname "$0")/reiniciar.sh" >/dev/null || true
echo "Segredo novo (cole no webhook do GitHub, em Edit > Secret):"
echo "$secret"
