"""Verificação e triagem dos webhooks do GitHub. Sem efeitos colaterais."""

from __future__ import annotations

import hashlib
import hmac
from dataclasses import dataclass

FAILED_CONCLUSIONS = {"failure", "timed_out"}


def verify_signature(secret: str, body: bytes, header: str | None) -> bool:
    """Confere o X-Hub-Signature-256 (HMAC-SHA256 do corpo cru) em tempo constante."""
    if not secret or not header or not header.startswith("sha256="):
        return False
    expected = "sha256=" + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, header.strip())


@dataclass(frozen=True)
class FailedRun:
    """O que o Zelador precisa saber de uma run que falhou."""

    repo: str            # owner/repo onde o workflow rodou
    run_id: int
    run_attempt: int
    workflow: str
    head_branch: str
    head_sha: str
    html_url: str
    conclusion: str
    from_fork: bool      # true quando o código veio de um fork (não dá para empurrar branch)
    pr_numbers: tuple[int, ...]

    @property
    def key(self) -> str:
        return f"{self.repo}#{self.run_id}.{self.run_attempt}"


def triage(event: str, payload: dict) -> tuple[FailedRun | None, str]:
    """Decide se um evento merece trabalho. Retorna (run, motivo)."""
    if event == "ping":
        return None, "ping recebido"
    if event != "workflow_run":
        return None, f"evento {event!r} ignorado"
    if payload.get("action") != "completed":
        return None, f"ação {payload.get('action')!r} ignorada"
    run = payload.get("workflow_run") or {}
    conclusion = run.get("conclusion") or ""
    if conclusion not in FAILED_CONCLUSIONS:
        return None, f"conclusão {conclusion!r} não é falha"
    repo = (payload.get("repository") or {}).get("full_name", "")
    head_repo = (run.get("head_repository") or {}).get("full_name", repo)
    if not repo or not run.get("id"):
        return None, "payload sem repositório ou run"
    return FailedRun(
        repo=repo,
        run_id=int(run["id"]),
        run_attempt=int(run.get("run_attempt") or 1),
        workflow=run.get("name") or "",
        head_branch=run.get("head_branch") or "",
        head_sha=run.get("head_sha") or "",
        html_url=run.get("html_url") or "",
        conclusion=conclusion,
        from_fork=head_repo.lower() != repo.lower(),
        pr_numbers=tuple(int(p["number"]) for p in run.get("pull_requests") or [] if p.get("number")),
    ), "falha"
