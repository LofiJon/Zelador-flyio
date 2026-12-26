#!/usr/bin/env bash
# Roda DENTRO do Sprite, uma vez, depois que o código estiver em ~/zelador.
# Cria o arquivo de configuração, gera o segredo do webhook e registra o serviço HTTP.
set -euo pipefail
APP_DIR="${APP_DIR:-$HOME/zelador}"
ENV_FILE="$HOME/.zelador.env"

if [ ! -f "$ENV_FILE" ]; then
  secret="$(python3 -c 'import secrets; print(secrets.token_hex(32))')"
  cat > "$ENV_FILE" <<CONF
ZELADOR_WEBHOOK_SECRET=$secret
ZELADOR_PORT=8080
ZELADOR_DRY_RUN=1
# Repositórios vigiados, separados por vírgula (vazio = todos que mandarem webhook assinado)
ZELADOR_REPOS=
# Opcional: tópico do ntfy para receber o aviso no celular, ex.: https://ntfy.sh/zelador-algo-aleatorio
ZELADOR_NOTIFY_URL=
CONF
  chmod 600 "$ENV_FILE"
  echo "Criei $ENV_FILE com um segredo novo."
fi

echo "== Conector GitHub =="
sprite-env connectors find github || true

echo "== Claude Code =="
command -v claude && claude --version || echo "claude não encontrado: instale com 'npm install -g @anthropic-ai/claude-code'"

echo "== Serviço =="
sprite-env services create zelador --cmd bash --args "$APP_DIR/scripts/run.sh" --dir "$APP_DIR" --http-port 8080 \
  || echo "(o serviço já existe? veja: sprite-env services list)"

sleep 2
curl -fsS localhost:8080/healthz && echo
echo
echo "Segredo do webhook (cole no GitHub):"
grep ZELADOR_WEBHOOK_SECRET "$ENV_FILE" | cut -d= -f2
