"""Uso:
    python3 -m zelador serve            # sobe o receptor de webhooks
    python3 -m zelador status           # mostra as últimas runs tratadas
    python3 -m zelador run OWNER/REPO RUN_ID   # analisa uma run na mão, sem webhook
    python3 -m zelador check            # confere gateway, Claude Code e configuração
    python3 -m zelador hook OWNER/REPO URL     # cadastra o webhook no repositório (precisa do escopo admin:repo_hook)
"""

from __future__ import annotations

import json
import logging
import shutil
import subprocess
import sys

from .config import Config
from .github import GitHub
from .pipeline import Pipeline
from .server import Receiver, serve
from .state import State
from .webhook import triage


def main(argv: list[str]) -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")
    cmd = argv[1] if len(argv) > 1 else "serve"
    cfg = Config.from_env()
    state = State(cfg.data_dir)

    if cmd == "status":
        print(json.dumps(state.recent(), ensure_ascii=False, indent=2))
        return 0

    if cmd == "serve":
        # O receptor sobe mesmo sem o conector pronto, para o ping do GitHub funcionar.
        # O gateway é descoberto na primeira run com falha.
        try:
            cfg.resolve_github_base()
        except RuntimeError as err:
            logging.warning("%s O servidor sobe assim mesmo e tenta de novo na primeira falha.", err)
        gh = GitHub(cfg.github_base, cfg.github_token, resolver=cfg.resolve_github_base)
        httpd = serve(cfg, Receiver(cfg, state, Pipeline(cfg, state, gh).handle))
        try:
            httpd.serve_forever()
        except KeyboardInterrupt:
            pass
        return 0

    try:
        gh = GitHub(cfg.resolve_github_base(), cfg.github_token)
    except RuntimeError as err:
        print(err)
        return 1

    if cmd == "check":
        print("gateway GitHub:", cfg.github_base)
        me = gh.get_json("user")
        print("conta GitHub do conector:", me.get("login"))
        print("claude:", shutil.which(cfg.claude_bin) or "NÃO ENCONTRADO")
        if shutil.which(cfg.claude_bin):
            print(subprocess.run([cfg.claude_bin, "--version"], capture_output=True, text=True).stdout.strip())
        print("dry run:", cfg.dry_run, "| repos:", cfg.repos or "todos")
        return 0

    if cmd == "hook":
        repo, url = argv[2], argv[3].rstrip("/") + "/webhook"
        hook = gh.post_json(f"repos/{repo}/hooks", {
            "name": "web", "active": True, "events": ["workflow_run"],
            "config": {"url": url, "content_type": "json", "secret": cfg.webhook_secret, "insecure_ssl": "0"}})
        print("webhook criado:", hook.get("id"), "->", url)
        return 0

    pipeline = Pipeline(cfg, state, gh)

    if cmd == "run":
        repo, run_id = argv[2], int(argv[3])
        data = gh.get_json(f"repos/{repo}/actions/runs/{run_id}")
        run, reason = triage("workflow_run", {"action": "completed", "workflow_run": data,
                                              "repository": data.get("repository", {})})
        if run is None:
            print("nada a fazer:", reason)
            return 1
        print(json.dumps(pipeline.handle(run), ensure_ascii=False, indent=2))
        return 0

    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
