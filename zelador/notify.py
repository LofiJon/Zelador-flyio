"""Aviso curto quando o Zelador termina uma análise.

Por padrão só registra no log. Com ZELADOR_NOTIFY_URL apontando para um tópico
do ntfy (https://ntfy.sh/SEU-TOPICO, ou um servidor ntfy seu), manda uma
notificação push para o celular com o resumo e o link.
"""

from __future__ import annotations

import json
import logging
import urllib.parse
import urllib.request

log = logging.getLogger("zelador.notify")


def notify(url: str, title: str, message: str, link: str = "") -> bool:
    log.info("AVISO: %s | %s | %s", title, message, link)
    if not url:
        return False
    parts = urllib.parse.urlsplit(url)
    topic = parts.path.strip("/").split("/")[-1]
    base = f"{parts.scheme}://{parts.netloc}/"
    # Publicação em JSON: aceita acentos no título e na mensagem.
    body = {"topic": topic, "title": title, "message": message, "tags": ["broom"]}
    if link:
        body["click"] = link
        body["actions"] = [{"action": "view", "label": "Abrir", "url": link}]
    req = urllib.request.Request(
        base, data=json.dumps(body).encode("utf-8"), method="POST",
        headers={"Content-Type": "application/json", "User-Agent": "zelador-bot"})
    try:
        urllib.request.urlopen(req, timeout=15).close()
        return True
    except OSError as err:
        log.warning("não consegui mandar o aviso: %s", err)
        return False


if __name__ == "__main__":  # python3 -m zelador.notify URL  -> manda um aviso de teste
    import sys
    ok = notify(sys.argv[1], "🧹 Zelador: teste de aviso",
                "Se você está lendo isto no celular, o aviso está funcionando.",
                "https://github.com/LofiJon/Zelador-flyio")
    print("aviso enviado" if ok else "falhou ao enviar o aviso")
