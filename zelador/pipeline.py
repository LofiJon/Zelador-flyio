"""O fluxo completo para uma run que falhou: logs, análise, PR ou issue, aviso."""

from __future__ import annotations

import logging
import shutil
import tempfile
from pathlib import Path

from . import analyze, fix, logs
from .config import Config
from .github import GitHub, GitHubError
from .notify import notify
from .state import State
from .webhook import FailedRun

log = logging.getLogger("zelador.pipeline")


class Pipeline:
    def __init__(self, cfg: Config, state: State, gh: GitHub):
        self.cfg, self.state, self.gh = cfg, state, gh
        (cfg.data_dir / "relatorios").mkdir(parents=True, exist_ok=True)

    def handle(self, run: FailedRun) -> dict:
        key = run.key
        log.info("tratando %s (%s)", key, run.html_url)
        self.state.update(key, "baixando logs", url=run.html_url)
        try:
            jobs = logs.failed_job_logs(self.gh, run.repo, run.run_id, run.run_attempt)
        except (GitHubError, RuntimeError) as err:
            self.state.update(key, "erro", erro=str(err))
            log.error("falha ao listar jobs de %s: %s", key, err)
            return {"status": "erro", "erro": str(err)}
        if not jobs:
            self.state.update(key, "sem jobs com falha")
            return {"status": "sem jobs com falha"}

        workdir = Path(tempfile.mkdtemp(prefix="zelador-"))
        try:
            return self._analyze_and_publish(run, jobs, workdir)
        finally:
            shutil.rmtree(workdir, ignore_errors=True)

    def _analyze_and_publish(self, run: FailedRun, jobs: list[logs.JobLog], workdir: Path) -> dict:
        key = run.key
        repo_dir = workdir / "repo"
        can_edit = True
        try:
            fix.download_snapshot(self.gh, run.repo, run.head_sha, repo_dir)
        except (GitHubError, RuntimeError, OSError) as err:
            log.warning("sem cópia do código de %s, só análise do log: %s", key, err)
            repo_dir.mkdir(parents=True, exist_ok=True)
            can_edit = False
        before = fix.fingerprint(repo_dir)

        self.state.update(key, "analisando", jobs=[j.name for j in jobs])
        result = analyze.run_claude(self.cfg, repo_dir, run, jobs, can_edit)
        changes = fix.diff(repo_dir, before) if can_edit else []

        mode = self._decide(run, result, changes)
        report = fix.report_markdown(run, result, changes, mode)
        report_path = self.cfg.data_dir / "relatorios" / f"{run.repo.replace('/', '__')}-{run.run_id}.md"
        report_path.write_text(report, encoding="utf-8")

        link = run.html_url
        if self.cfg.dry_run:
            status = f"relatório pronto (dry run, seria {mode})"
        else:
            try:
                link = (fix.publish_pr(self.gh, run, result, changes) if mode == "pr"
                        else fix.publish_issue(self.gh, run, result))
                status = "draft PR aberto" if mode == "pr" else "issue aberta"
            except GitHubError as err:
                log.error("falha ao publicar %s: %s", key, err)
                status, link = "erro ao publicar", run.html_url
                self.state.update(key, status, erro=str(err))

        self.state.update(key, status, modo=mode, link=link, relatorio=str(report_path),
                          confianca=result.confianca, custo_usd=result.custo_usd,
                          arquivos=[c.path for c in changes])
        notify(self.cfg.notify_url, f"Zelador: CI quebrou em {run.repo}",
               f"{result.resumo} ({status})", link)
        return {"status": status, "modo": mode, "link": link, "relatorio": str(report_path)}

    def _decide(self, run: FailedRun, a: analyze.Analysis, changes: list[fix.Change]) -> str:
        if (changes and a.corrigiu and a.confianca >= self.cfg.min_confidence
                and len(changes) <= self.cfg.max_changed_files
                and not run.from_fork and run.head_branch and not a.erro):
            return "pr"
        return "issue"
