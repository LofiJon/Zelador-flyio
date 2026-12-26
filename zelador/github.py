"""Cliente mínimo da API do GitHub, falando pelo gateway do conector da Fly.

Dentro do Sprite não existe token: o gateway da Fly identifica o Sprite e anexa
a credencial guardada no conector. Por isso nenhuma chamada leva Authorization,
a não ser em desenvolvimento local com ZELADOR_GITHUB_TOKEN.
"""

from __future__ import annotations

import json
import urllib.error
import urllib.parse
import urllib.request


class GitHubError(RuntimeError):
    def __init__(self, status: int, url: str, body: str):
        super().__init__(f"GitHub respondeu {status} em {url}: {body[:300]}")
        self.status = status


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):  # noqa: D401
        return None


_opener = urllib.request.build_opener(_NoRedirect)


class GitHub:
    def __init__(self, base_url: str = "", token: str = "", timeout: int = 60, resolver=None):
        self._base = base_url.rstrip("/")
        self._resolver = resolver  # chamado na primeira requisição se a base ainda não existir
        self.token = token
        self.timeout = timeout

    @property
    def base(self) -> str:
        if not self._base and self._resolver:
            self._base = self._resolver().rstrip("/")
        return self._base

    def _headers(self, accept: str) -> dict:
        h = {
            "Accept": accept,
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "zelador-bot",
        }
        if self.token:
            h["Authorization"] = f"Bearer {self.token}"
        return h

    def request(self, method: str, path: str, body: dict | None = None,
                accept: str = "application/vnd.github+json", max_redirects: int = 3) -> bytes:
        url = path if path.startswith("http") else f"{self.base}/{path.lstrip('/')}"
        data = json.dumps(body).encode() if body is not None else None
        headers = self._headers(accept)
        if data is not None:
            headers["Content-Type"] = "application/json"
        for _ in range(max_redirects + 1):
            req = urllib.request.Request(url, data=data, method=method, headers=headers)
            try:
                with _opener.open(req, timeout=self.timeout) as resp:
                    return resp.read()
            except urllib.error.HTTPError as err:
                if err.code in (301, 302, 303, 307, 308) and err.headers.get("Location"):
                    # Logs e tarballs redirecionam para uma URL assinada e temporária.
                    # Segue sem cabeçalhos de autenticação quando muda de host.
                    new = urllib.parse.urljoin(url, err.headers["Location"])
                    if urllib.parse.urlsplit(new).netloc != urllib.parse.urlsplit(url).netloc:
                        headers = {"User-Agent": "zelador-bot"}
                    if err.code == 303:
                        method, data = "GET", None
                    url = new
                    continue
                raise GitHubError(err.code, url, err.read().decode(errors="replace")) from None
        raise GitHubError(310, url, "redirecionamentos demais")

    def get_json(self, path: str):
        return json.loads(self.request("GET", path) or b"null")

    def post_json(self, path: str, body: dict):
        return json.loads(self.request("POST", path, body) or b"null")

    def patch_json(self, path: str, body: dict):
        return json.loads(self.request("PATCH", path, body) or b"null")

    def get_bytes(self, path: str) -> bytes:
        return self.request("GET", path, accept="*/*")
