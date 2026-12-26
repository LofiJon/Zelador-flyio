"""Um GitHub falso (só o necessário) e um Claude Code falso, para testes sem rede."""

from __future__ import annotations

import io
import json
import os
import stat
import tarfile
import textwrap
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

LOG = """2026-12-26T10:00:00.0000000Z ##[group]Run python -m unittest
2026-12-26T10:00:01.0000000Z F
2026-12-26T10:00:01.1000000Z ======================================================================
2026-12-26T10:00:01.2000000Z FAIL: test_soma (test_calc.TestCalc.test_soma)
2026-12-26T10:00:01.3000000Z AssertionError: -1 != 5
2026-12-26T10:00:01.4000000Z ##[error]Process completed with exit code 1.
"""


def make_tarball(files: dict[str, str]) -> bytes:
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as tar:
        for name, content in files.items():
            data = content.encode()
            info = tarfile.TarInfo(f"o-r-abc123/{name}")
            info.size = len(data)
            tar.addfile(info, io.BytesIO(data))
    return buf.getvalue()


class FakeGitHub:
    def __init__(self):
        self.calls: list[tuple[str, str, dict | None]] = []
        self.files = {"calc.py": "def soma(a, b):\n    return a - b\n",
                      "test_calc.py": "import unittest\n"}
        fake = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def _json(self, code, obj):
                data = json.dumps(obj).encode()
                self.send_response(code)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def do_GET(self):  # noqa: N802
                fake.calls.append(("GET", self.path, dict(self.headers)))
                p = self.path
                if p.startswith("/repos/o/r/actions/runs/1/attempts/1/jobs"):
                    return self._json(200, {"jobs": [
                        {"id": 11, "name": "test", "conclusion": "failure", "html_url": "https://x/job/11",
                         "steps": [{"name": "Run tests", "conclusion": "failure"}]},
                        {"id": 12, "name": "lint", "conclusion": "success", "steps": []}]})
                if p == "/repos/o/r/actions/jobs/11/logs":
                    # redireciona para outro host (localhost em vez de 127.0.0.1)
                    self.send_response(302)
                    self.send_header("Location", f"http://localhost:{fake.port}/blob/log-11?sig=abc")
                    self.end_headers()
                    return
                if p.startswith("/blob/log-11"):
                    data = LOG.encode()
                    self.send_response(200)
                    self.send_header("Content-Length", str(len(data)))
                    self.end_headers()
                    self.wfile.write(data)
                    return
                if p == "/repos/o/r/tarball/abc123":
                    data = make_tarball(fake.files)
                    self.send_response(200)
                    self.send_header("Content-Length", str(len(data)))
                    self.end_headers()
                    self.wfile.write(data)
                    return
                if p == "/repos/o/r/git/commits/abc123":
                    return self._json(200, {"sha": "abc123", "tree": {"sha": "tree0"}})
                self._json(404, {"message": "Not Found"})

            def do_POST(self):  # noqa: N802
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                fake.calls.append(("POST", self.path, body))
                answers = {
                    "/repos/o/r/git/blobs": {"sha": "blob1"},
                    "/repos/o/r/git/trees": {"sha": "tree1"},
                    "/repos/o/r/git/commits": {"sha": "commit1"},
                    "/repos/o/r/git/refs": {"ref": body.get("ref")},
                    "/repos/o/r/pulls": {"html_url": "https://github.com/o/r/pull/7"},
                    "/repos/o/r/issues": {"html_url": "https://github.com/o/r/issues/8"},
                }
                self._json(201, answers.get(self.path, {}))

        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.port = self.httpd.server_address[1]
        self.base = f"http://127.0.0.1:{self.port}"
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()

    def close(self):
        self.httpd.shutdown()
        self.httpd.server_close()

    def posts(self, path: str) -> list[dict]:
        return [b for m, p, b in self.calls if m == "POST" and p == path]


def fake_claude(dir_: Path, confidence: float, edit: bool) -> Path:
    """Escreve um executável que imita `claude -p --output-format json --json-schema`."""
    script = dir_ / "claude"
    script.write_text(textwrap.dedent(f"""\
        #!/usr/bin/env python3
        import json, sys, pathlib
        args = sys.argv[1:]
        if args == ["--help"]:
            print("--json-schema <schema> --tools <tools...> --max-budget-usd <amount>")
            sys.exit(0)
        with open({str(dir_ / 'args.json')!r}, "w") as f:
            json.dump(args, f)
        if {edit!r}:
            pathlib.Path("calc.py").write_text("def soma(a, b):\\n    return a + b\\n")
        out = {{"resumo": "A função soma subtrai em vez de somar",
                "causa_raiz": "calc.py usa a - b",
                "explicacao": "O teste test_soma esperava 5 e recebeu -1.",
                "trecho_log": "AssertionError: -1 != 5",
                "tipo": "codigo", "confianca": {confidence}, "corrigiu": {edit!r},
                "descricao_correcao": "Troquei a - b por a + b."}}
        print(json.dumps({{"type": "result", "result": "ok", "total_cost_usd": 0.12,
                          "structured_output": out}}))
        """))
    script.chmod(script.stat().st_mode | stat.S_IEXEC)
    return script


def workflow_payload(conclusion="failure", branch="main", head_repo="o/r"):
    return {
        "action": "completed",
        "repository": {"full_name": "o/r"},
        "workflow_run": {
            "id": 1, "run_attempt": 1, "name": "CI", "head_branch": branch, "head_sha": "abc123",
            "html_url": "https://github.com/o/r/actions/runs/1", "conclusion": conclusion,
            "head_repository": {"full_name": head_repo}, "pull_requests": [{"number": 3}],
        },
    }


os.environ.setdefault("PYTHONDONTWRITEBYTECODE", "1")
