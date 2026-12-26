#!/usr/bin/env bash
# Liga o aviso no celular pelo ntfy. Uso: aviso.sh        (cria o tópico, se faltar, e mostra)
#                                         aviso.sh teste  (manda um aviso de teste)
set -euo pipefail
cd "$(dirname "$0")/.."
ENV_FILE="$HOME/.zelador.env"
current="$(grep '^ZELADOR_NOTIFY_URL=' "$ENV_FILE" | cut -d= -f2- || true)"
if [ -z "$current" ]; then
  topic="zelador-$(python3 -c 'import secrets; print(secrets.token_hex(8))')"
  current="https://ntfy.sh/$topic"
  if grep -q '^ZELADOR_NOTIFY_URL=' "$ENV_FILE"; then
    sed -i "s#^ZELADOR_NOTIFY_URL=.*#ZELADOR_NOTIFY_URL=$current#" "$ENV_FILE"
  else
    echo "ZELADOR_NOTIFY_URL=$current" >> "$ENV_FILE"
  fi
  "$(dirname "$0")/reiniciar.sh" >/dev/null || true
fi
if [ "${1:-}" = "teste" ]; then
  python3 -m zelador.notify "$current"
else
  echo "Tópico do ntfy (assine este nome no app):"
  echo "${current##*/}"
fi
