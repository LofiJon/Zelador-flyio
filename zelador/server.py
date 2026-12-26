"""Servidor HTTP que recebe os webhooks do GitHub no Sprite."""

from __future__ import annotations

import json
import logging
import queue
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Callable

from .config import Config
from .state import State
from .webhook import FailedRun, triage, verify_signature

log = logging.getLogger("zelador.server")
MAX_BODY = 25 * 1024 * 1024  # limite de payload de webhook do GitHub


class Receiver:
    """Valida, filtra e enfileira. O trabalho pesado roda numa thread à parte,
    porque o GitHub desiste do webhook se a resposta passar de 10 segundos."""

    def __init__(self, cfg: Config, state: State, handler: Callable[[FailedRun], object]):
        self.cfg, self.state, self.handler = cfg, state, handler
        self.jobs: "queue.Queue[FailedRun]" = queue.Queue()
        self._worker = threading.Thread(target=self._loop, name="zelador-worker", daemon=True)

    def start(self) -> None:
        self._worker.start()

    def _loop(self) -> None:
        while True:
            run = self.jobs.get()
            try:
                self.handler(run)
            except Exception:  # noqa: BLE001 — um erro não pode derrubar o worker
                log.exception("erro tratando %s", run.key)
                self.state.update(run.key, "erro inesperado")
            finally:
                self.jobs.task_done()

    def receive(self, headers, body: bytes) -> tuple[int, dict]:
        if not verify_signature(self.cfg.webhook_secret, body, headers.get("X-Hub-Signature-256")):
            return 401, {"erro": "assinatura inválida"}
        if self.state.seen_delivery(headers.get("X-GitHub-Delivery", "")):
            return 200, {"ok": True, "motivo": "entrega repetida"}
        try:
            payload = json.loads(body)
        except json.JSONDecodeError:
            return 400, {"erro": "JSON inválido"}
        run, reason = triage(headers.get("X-GitHub-Event", ""), payload)
        if run is None:
            return 200, {"ok": True, "motivo": reason}
        if not self.cfg.repo_allowed(run.repo):
            return 200, {"ok": True, "motivo": f"repositório {run.repo} fora da lista"}
        if run.head_branch.startswith("zelador/"):
            return 200, {"ok": True, "motivo": "branch do próprio Zelador"}
        if not self.state.claim(run.key):
            return 200, {"ok": True, "motivo": "run já tratada"}
        self.jobs.put(run)
        log.info("na fila: %s", run.key)
        return 202, {"ok": True, "na_fila": run.key}


def make_handler(receiver: Receiver):
    class Handler(BaseHTTPRequestHandler):
        server_version = "Zelador/0.1"

        def _send(self, status: int, payload: dict) -> None:
            data = json.dumps(payload, ensure_ascii=False).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):  # noqa: N802
            if self.path in ("/", "/healthz"):
                self._send(200, {"ok": True, "servico": "zelador"})
            else:
                self._send(404, {"erro": "não encontrado"})

        def do_POST(self):  # noqa: N802
            if self.path.rstrip("/") != "/webhook":
                self._send(404, {"erro": "não encontrado"})
                return
            length = int(self.headers.get("Content-Length") or 0)
            if length <= 0 or length > MAX_BODY:
                self._send(413 if length > MAX_BODY else 400, {"erro": "tamanho inválido"})
                return
            status, payload = receiver.receive(self.headers, self.rfile.read(length))
            self._send(status, payload)

        def log_message(self, fmt, *args):
            log.info("%s %s", self.address_string(), fmt % args)

    return Handler


def serve(cfg: Config, receiver: Receiver) -> ThreadingHTTPServer:
    receiver.start()
    httpd = ThreadingHTTPServer(("0.0.0.0", cfg.port), make_handler(receiver))
    log.info("Zelador ouvindo na porta %d (dry_run=%s)", cfg.port, cfg.dry_run)
    return httpd
