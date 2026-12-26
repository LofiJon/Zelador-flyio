"""Aviso curto quando o Zelador termina uma análise.

Por padrão só registra no log. Com ZELADOR_NOTIFY_URL apontando para um tópico
do ntfy (https://ntfy.sh/SEU-TOPICO, ou um servidor ntfy seu), manda uma
notificação push para o celular com o resumo e o link.
"""

from __future__ import annotations

import logging
import urllib.request

log = logging.getLogger("zelador.notify")


def notify(url: str, title: str, message: str, link: str = "") -> None:
    log.info("AVISO: %s | %s | %s", title, message, link)
    if not url:
        return
    headers = {"Title": title.encode("utf-8").decode("latin-1", "replace"), "Tags": "broom"}
    if link:
        headers["Click"] = link
    req = urllib.request.Request(url, data=message.encode("utf-8"), method="POST", headers=headers)
    try:
        urllib.request.urlopen(req, timeout=15).close()
    except OSError as err:
        log.warning("não consegui mandar o aviso: %s", err)
