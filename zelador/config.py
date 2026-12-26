"""Configuração do Zelador, lida de variáveis de ambiente."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
from dataclasses import dataclass, field
from pathlib import Path


def _bool(value: str | None, default: bool) -> bool:
    if value is None or value == "":
        return default
    return value.strip().lower() in {"1", "true", "yes", "sim", "on"}


def _list(value: str | None) -> list[str]:
    if not value:
        return []
    return [v.strip() for v in value.split(",") if v.strip()]


@dataclass
class Config:
    webhook_secret: str
    port: int = 8080
    data_dir: Path = Path.home() / "zelador-data"
    # URL base do gateway do conector GitHub da Fly. Vazio = descobrir com sprite-env.
    github_base: str = ""
    # Só para desenvolvimento fora do Sprite. No Sprite fica vazio: o gateway põe a chave.
    github_token: str = ""
    # owner/repo aceitos. Vazio = qualquer repo que mande um webhook assinado.
    repos: list[str] = field(default_factory=list)
    # Quando verdadeiro, não escreve nada no GitHub (sem branch, PR, issue).
    dry_run: bool = True
    claude_bin: str = "claude"
    claude_model: str = "sonnet"
    claude_effort: str = "medium"
    claude_budget_usd: str = "1.50"
    # Confiança mínima (0 a 1) para abrir draft PR em vez de issue.
    min_confidence: float = 0.7
    max_changed_files: int = 8
    notify_url: str = ""

    @classmethod
    def from_env(cls) -> "Config":
        secret = os.environ.get("ZELADOR_WEBHOOK_SECRET", "")
        if not secret:
            raise SystemExit("Defina ZELADOR_WEBHOOK_SECRET (o mesmo segredo do webhook no GitHub).")
        return cls(
            webhook_secret=secret,
            port=int(os.environ.get("ZELADOR_PORT", "8080")),
            data_dir=Path(os.environ.get("ZELADOR_DATA_DIR", str(Path.home() / "zelador-data"))),
            github_base=os.environ.get("ZELADOR_GITHUB_BASE", "").rstrip("/"),
            github_token=os.environ.get("ZELADOR_GITHUB_TOKEN", ""),
            repos=[r.lower() for r in _list(os.environ.get("ZELADOR_REPOS"))],
            dry_run=_bool(os.environ.get("ZELADOR_DRY_RUN"), True),
            claude_bin=os.environ.get("ZELADOR_CLAUDE_BIN", "claude"),
            claude_model=os.environ.get("ZELADOR_CLAUDE_MODEL", "sonnet"),
            claude_effort=os.environ.get("ZELADOR_CLAUDE_EFFORT", "medium"),
            claude_budget_usd=os.environ.get("ZELADOR_CLAUDE_BUDGET_USD", "1.50"),
            min_confidence=float(os.environ.get("ZELADOR_MIN_CONFIDENCE", "0.7")),
            max_changed_files=int(os.environ.get("ZELADOR_MAX_CHANGED_FILES", "8")),
            notify_url=os.environ.get("ZELADOR_NOTIFY_URL", ""),
        )

    def resolve_github_base(self) -> str:
        """Acha a URL do gateway do conector GitHub da Fly.

        Ordem: ZELADOR_GITHUB_BASE, depois `sprite-env connectors find github`,
        e, só com ZELADOR_GITHUB_TOKEN (desenvolvimento local), api.github.com.
        """
        if self.github_base:
            return self.github_base
        if shutil.which("sprite-env"):
            out = subprocess.run(
                ["sprite-env", "connectors", "find", "github"],
                capture_output=True, text=True, timeout=30,
            )
            try:
                info = json.loads(out.stdout)
            except json.JSONDecodeError:
                info = {}
            if info.get("match") == "connected":
                self.github_base = info["connector"]["gateway_base_url"].rstrip("/")
                return self.github_base
            raise RuntimeError(
                "O conector GitHub não está liberado para este Sprite "
                f"(match={info.get('match')!r}). Veja o README, passo 2."
            )
        if self.github_token:
            self.github_base = "https://api.github.com"
            return self.github_base
        raise RuntimeError("Sem gateway do GitHub: rode dentro de um Sprite ou defina ZELADOR_GITHUB_BASE.")

    def repo_allowed(self, full_name: str) -> bool:
        return not self.repos or full_name.lower() in self.repos
