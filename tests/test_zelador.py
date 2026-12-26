import hashlib
import hmac
import json
import tempfile
import threading
import unittest
import urllib.request
from pathlib import Path

from tests.fakes import FakeGitHub, fake_claude, workflow_payload
from zelador import logs
from zelador.config import Config
from zelador.github import GitHub
from zelador.pipeline import Pipeline
from zelador.server import Receiver, serve
from zelador.state import State
from zelador.webhook import triage, verify_signature

SECRET = "segredo-de-teste"


def sign(body: bytes, secret: str = SECRET) -> str:
    return "sha256=" + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()


class TestWebhook(unittest.TestCase):
    def test_signature(self):
        body = b'{"a":1}'
        self.assertTrue(verify_signature(SECRET, body, sign(body)))
        self.assertFalse(verify_signature(SECRET, body, sign(body, "outro")))
        self.assertFalse(verify_signature(SECRET, body + b" ", sign(body)))
        self.assertFalse(verify_signature(SECRET, body, None))
        self.assertFalse(verify_signature("", body, sign(body, "")))

    def test_triage(self):
        run, _ = triage("workflow_run", workflow_payload())
        self.assertEqual(run.key, "o/r#1.1")
        self.assertFalse(run.from_fork)
        self.assertEqual(run.pr_numbers, (3,))
        self.assertIsNone(triage("workflow_run", workflow_payload("success"))[0])
        self.assertIsNone(triage("ping", {})[0])
        self.assertIsNone(triage("push", {})[0])
        self.assertTrue(triage("workflow_run", workflow_payload(head_repo="fork/r"))[0].from_fork)


class TestLogs(unittest.TestCase):
    def test_excerpt_keeps_errors_and_strips_timestamps(self):
        raw = "\n".join(f"2026-12-26T10:00:{i % 60:02d}.0000000Z linha {i}" for i in range(1000))
        raw += "\n2026-12-26T10:00:00.0000000Z ##[error]deu ruim\n"
        lines = logs.clean(raw)
        text, errors = logs.excerpt(lines, tail=20, context=2)
        self.assertIn("##[error]deu ruim", text)
        self.assertNotIn("2026-12-26T", text)
        self.assertNotIn("linha 10\n", text)
        self.assertEqual(errors, ["##[error]deu ruim"])


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.gh_fake = FakeGitHub()
        self.cfg = Config(webhook_secret=SECRET, port=0, data_dir=self.tmp / "data",
                          github_base=self.gh_fake.base, dry_run=False)
        self.state = State(self.cfg.data_dir)
        self.gh = GitHub(self.cfg.github_base)

    def tearDown(self):
        self.gh_fake.close()


class TestReceiver(Base):
    def setUp(self):
        super().setUp()
        self.handled = []
        self.receiver = Receiver(self.cfg, self.state, self.handled.append)
        self.httpd = serve(self.cfg, self.receiver)
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()
        self.url = f"http://127.0.0.1:{self.httpd.server_address[1]}/webhook"

    def tearDown(self):
        self.httpd.shutdown()
        self.httpd.server_close()
        super().tearDown()

    def post(self, event, payload, delivery="d1", secret=SECRET):
        body = json.dumps(payload).encode()
        req = urllib.request.Request(self.url, data=body, method="POST", headers={
            "X-GitHub-Event": event, "X-GitHub-Delivery": delivery,
            "X-Hub-Signature-256": sign(body, secret), "Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req) as r:
                return r.status, json.loads(r.read())
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read())

    def test_flow(self):
        self.assertEqual(self.post("workflow_run", workflow_payload(), secret="errado")[0], 401)
        self.assertEqual(self.post("ping", {"zen": "oi"}, delivery="p")[0], 200)
        status, body = self.post("workflow_run", workflow_payload(), delivery="d1")
        self.assertEqual((status, body["na_fila"]), (202, "o/r#1.1"))
        # mesmo delivery reenviado, e mesma run em outro delivery
        self.assertEqual(self.post("workflow_run", workflow_payload(), delivery="d1")[1]["motivo"], "entrega repetida")
        self.assertEqual(self.post("workflow_run", workflow_payload(), delivery="d2")[1]["motivo"], "run já tratada")
        self.assertEqual(self.post("workflow_run", workflow_payload(branch="zelador/run-9"), delivery="d3")[1]["motivo"],
                         "branch do próprio Zelador")
        self.receiver.jobs.join()
        self.assertEqual([r.key for r in self.handled], ["o/r#1.1"])

    def test_repo_allowlist(self):
        self.cfg.repos = ["outro/repo"]
        status, body = self.post("workflow_run", workflow_payload(), delivery="d9")
        self.assertEqual(status, 200)
        self.assertIn("fora da lista", body["motivo"])

    def test_healthz(self):
        with urllib.request.urlopen(self.url.replace("/webhook", "/healthz")) as r:
            self.assertEqual(r.status, 200)


class TestPipeline(Base):
    def run_pipeline(self, confidence, edit):
        self.cfg.claude_bin = str(fake_claude(self.tmp, confidence, edit))
        run, _ = triage("workflow_run", workflow_payload())
        return Pipeline(self.cfg, self.state, self.gh).handle(run)

    def test_opens_draft_pr_when_confident(self):
        out = self.run_pipeline(0.9, edit=True)
        self.assertEqual(out["status"], "draft PR aberto")
        self.assertEqual(out["link"], "https://github.com/o/r/pull/7")
        tree = self.gh_fake.posts("/repos/o/r/git/trees")[0]
        self.assertEqual([t["path"] for t in tree["tree"]], ["calc.py"])
        self.assertEqual(tree["base_tree"], "tree0")
        pr = self.gh_fake.posts("/repos/o/r/pulls")[0]
        self.assertTrue(pr["draft"])
        self.assertEqual((pr["head"], pr["base"]), ("zelador/run-1", "main"))
        self.assertIn("AssertionError: -1 != 5", pr["body"])
        # o log seguiu o redirect para outro host sem levar cabeçalhos do GitHub
        blob = [h for m, p, h in self.gh_fake.calls if p.startswith("/blob/")][0]
        self.assertNotIn("X-GitHub-Api-Version", blob)
        # o Claude recebeu só ferramentas de arquivo
        args = json.loads((self.tmp / "args.json").read_text())
        self.assertEqual(args[args.index("--tools") + 1], "Read,Grep,Glob,Edit,Write")
        self.assertIn("AssertionError: -1 != 5", args[1])

    def test_opens_issue_when_not_confident(self):
        out = self.run_pipeline(0.4, edit=True)
        self.assertEqual(out["status"], "issue aberta")
        self.assertEqual(self.gh_fake.posts("/repos/o/r/pulls"), [])
        self.assertIn("não teve confiança", self.gh_fake.posts("/repos/o/r/issues")[0]["body"])

    def test_dry_run_writes_nothing(self):
        self.cfg.dry_run = True
        out = self.run_pipeline(0.9, edit=True)
        self.assertIn("dry run", out["status"])
        self.assertEqual([c for c in self.gh_fake.calls if c[0] == "POST"], [])
        self.assertIn("O conserto", Path(out["relatorio"]).read_text())


if __name__ == "__main__":
    unittest.main()
