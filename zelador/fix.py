"""Cópia do repositório, diff das edições e publicação (draft PR ou issue) pela API."""

from __future__ import annotations

import base64
import hashlib
import io
import os
import tarfile
from dataclasses import dataclass
from pathlib import Path

from .analyze import Analysis
from .github import GitHub
from .webhook import FailedRun

MAX_SNAPSHOT_BYTES = 200 * 1024 * 1024


@dataclass
class Change:
    path: str
    content: bytes | None  # None = arquivo apagado
    executable: bool = False


def download_snapshot(gh: GitHub, repo: str, sha: str, dest: Path) -> None:
    """Baixa o tarball do commit e extrai em dest, sem a pasta de topo."""
    raw = gh.get_bytes(f"repos/{repo}/tarball/{sha}")
    if len(raw) > MAX_SNAPSHOT_BYTES:
        raise RuntimeError("repositório grande demais para analisar")
    dest.mkdir(parents=True, exist_ok=True)
    with tarfile.open(fileobj=io.BytesIO(raw), mode="r:gz") as tar:
        members = []
        for m in tar.getmembers():
            parts = m.name.split("/", 1)
            if len(parts) < 2 or not parts[1]:
                continue
            m.name = parts[1]
            members.append(m)
        tar.extractall(dest, members=members, filter="data")


def fingerprint(root: Path) -> dict[str, tuple[str, bool]]:
    out = {}
    for path in root.rglob("*"):
        if path.is_file() and not path.is_symlink() and ".git" not in path.parts:
            rel = path.relative_to(root).as_posix()
            out[rel] = (hashlib.sha256(path.read_bytes()).hexdigest(), os.access(path, os.X_OK))
    return out


def diff(root: Path, before: dict[str, tuple[str, bool]]) -> list[Change]:
    after = fingerprint(root)
    changes = []
    for rel, (digest, exe) in after.items():
        if before.get(rel, (None,))[0] != digest:
            changes.append(Change(rel, (root / rel).read_bytes(), exe))
    for rel in before.keys() - after.keys():
        changes.append(Change(rel, None))
    return sorted(changes, key=lambda c: c.path)


def _fence(text: str) -> str:
    return "~~~~text\n" + text.replace("~~~~", "~ ~ ~ ~") + "\n~~~~"


def report_markdown(run: FailedRun, a: Analysis, changes: list[Change], mode: str) -> str:
    conf = f"{round(a.confianca * 100)}%"
    lines = [
        f"## 🧹 Zelador: {a.resumo}",
        "",
        f"O workflow **{run.workflow}** falhou na branch `{run.head_branch}` "
        f"(commit `{run.head_sha[:7]}`). [Ver a run]({run.html_url})",
        "",
        "### O que quebrou",
        a.explicacao.strip(),
        "",
        f"**Causa raiz:** {a.causa_raiz}",
        "",
        f"**Tipo:** {a.tipo} · **Confiança:** {conf}",
    ]
    if a.trecho_log.strip():
        lines += ["", "### Trecho do log que importa", _fence(a.trecho_log.strip())]
    if mode == "pr":
        lines += ["", "### O conserto", a.descricao_correcao or "(sem descrição)", "",
                  "Arquivos alterados:"] + [f"- `{c.path}`" for c in changes]
        lines += ["", "> Rascunho aberto pelo Zelador. Revise antes de marcar como pronto."]
    elif mode == "issue":
        lines += ["", "> O Zelador não teve confiança para propor código, então abriu esta issue com a análise."]
    if a.erro:
        lines += ["", f"_Erro interno do Zelador: {a.erro}_"]
    return "\n".join(lines)


def publish_pr(gh: GitHub, run: FailedRun, a: Analysis, changes: list[Change]) -> str:
    """Cria blobs, árvore, commit e branch zelador/run-<id>, e abre um draft PR."""
    base_commit = gh.get_json(f"repos/{run.repo}/git/commits/{run.head_sha}")
    tree = []
    for c in changes:
        if c.content is None:
            tree.append({"path": c.path, "mode": "100644", "type": "blob", "sha": None})
            continue
        blob = gh.post_json(f"repos/{run.repo}/git/blobs", {
            "content": base64.b64encode(c.content).decode(), "encoding": "base64"})
        tree.append({"path": c.path, "mode": "100755" if c.executable else "100644",
                     "type": "blob", "sha": blob["sha"]})
    new_tree = gh.post_json(f"repos/{run.repo}/git/trees",
                            {"base_tree": base_commit["tree"]["sha"], "tree": tree})
    commit = gh.post_json(f"repos/{run.repo}/git/commits", {
        "message": f"fix(ci): {a.resumo}\n\nProposto pelo Zelador para a run {run.html_url}",
        "tree": new_tree["sha"], "parents": [run.head_sha]})
    branch = f"zelador/run-{run.run_id}"
    gh.post_json(f"repos/{run.repo}/git/refs", {"ref": f"refs/heads/{branch}", "sha": commit["sha"]})
    pr = gh.post_json(f"repos/{run.repo}/pulls", {
        "title": f"🧹 Zelador: {a.resumo}"[:250],
        "head": branch, "base": run.head_branch, "draft": True,
        "body": report_markdown(run, a, changes, "pr")})
    return pr["html_url"]


def publish_issue(gh: GitHub, run: FailedRun, a: Analysis) -> str:
    issue = gh.post_json(f"repos/{run.repo}/issues", {
        "title": f"🧹 CI quebrou em {run.head_branch}: {a.resumo}"[:250],
        "body": report_markdown(run, a, [], "issue")})
    return issue["html_url"]
