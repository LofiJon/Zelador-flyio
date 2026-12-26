#!/usr/bin/env bash
# Reinicia o Zelador no Sprite (o serviço tem restart=always) e confere se respondeu.
pkill -f "python3 -m zelador serve" || true
for _ in 1 2 3 4 5 6 7 8 9 10; do
  sleep 1
  if curl -fsS localhost:8080/healthz 2>/dev/null; then echo; exit 0; fi
done
echo "O Zelador não respondeu em localhost:8080. Veja: sprite-env services list"
exit 1
