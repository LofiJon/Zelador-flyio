"""Baixa os logs dos jobs que falharam e corta o pedaço que importa."""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from .github import GitHub, GitHubError

_TS = re.compile(r"^\ufeff?\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(\.\d+)?Z ")
_ANSI = re.compile(r"\x1b\[[0-9;]*[A-Za-z]")
_ERROR_HINTS = re.compile(
    r"##\[error\]|\berror\b|\bfail(ed|ure)?\b|panic:|traceback|exception|assert|"
    r"exit code [1-9]|ERR!|cannot find|not found|undefined",
    re.IGNORECASE,
)


@dataclass
class JobLog:
    job_id: int
    name: str
    failed_steps: list[str]
    html_url: str
    excerpt: str
    error_lines: list[str] = field(default_factory=list)


def clean(raw: str) -> list[str]:
    return [_ANSI.sub("", _TS.sub("", line)) for line in raw.splitlines()]


def excerpt(lines: list[str], tail: int = 250, context: int = 15, max_chars: int = 40_000) -> tuple[str, list[str]]:
    """Fica com as linhas de erro (com contexto) mais o fim do log, sem repetir."""
    keep: set[int] = set(range(max(0, len(lines) - tail), len(lines)))
    errors = [i for i, line in enumerate(lines) if "##[error]" in line]
    if not errors:
        errors = [i for i, line in enumerate(lines) if _ERROR_HINTS.search(line)][-10:]
    for i in errors:
        keep.update(range(max(0, i - context), min(len(lines), i + context + 1)))
    out: list[str] = []
    last = -2
    for i in sorted(keep):
        if i != last + 1:
            out.append("[... linhas omitidas ...]")
        out.append(f"{i + 1:>6}: {lines[i]}")
        last = i
    text = "\n".join(out)
    if len(text) > max_chars:
        text = "[... início cortado ...]\n" + text[-max_chars:]
    return text, [lines[i].strip() for i in errors]


def failed_job_logs(gh: GitHub, repo: str, run_id: int, attempt: int = 1, max_jobs: int = 3) -> list[JobLog]:
    """Lista os jobs com falha da run e baixa o log de cada um."""
    jobs = gh.get_json(f"repos/{repo}/actions/runs/{run_id}/attempts/{attempt}/jobs?per_page=100")
    result: list[JobLog] = []
    for job in jobs.get("jobs", []):
        if job.get("conclusion") not in ("failure", "timed_out"):
            continue
        steps = [s["name"] for s in job.get("steps") or [] if s.get("conclusion") in ("failure", "timed_out")]
        try:
            raw = gh.get_bytes(f"repos/{repo}/actions/jobs/{job['id']}/logs").decode("utf-8", "replace")
        except GitHubError as err:
            raw = f"(não consegui baixar o log: {err})"
        text, errors = excerpt(clean(raw))
        result.append(JobLog(job["id"], job.get("name", ""), steps, job.get("html_url", ""), text, errors))
        if len(result) >= max_jobs:
            break
    return result
