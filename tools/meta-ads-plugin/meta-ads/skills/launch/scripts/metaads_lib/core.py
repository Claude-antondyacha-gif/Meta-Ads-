"""Core: token storage, the Graph API client, and small shared helpers.

Safety invariants (do not relax these without good reason):
- The token is read only from META_ADS_TOKEN env var or ~/.config/meta-ads/credentials.env (mode 600).
- Every HTTP request goes to graph.facebook.com / graph-video.facebook.com. The only override is a
  loopback address, for local tests.
- The token is never printed, logged or returned in any command output.
"""
from __future__ import annotations

import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any, Dict, Optional

from . import VERSION

GRAPH_VERSION = "v21.0"
EXIT_HUMAN = 2      # the user needs to do something (connect, confirm, fix a plan)
EXIT_ERROR = 3      # an unexpected/API error
EXIT_CONFIRM = 4     # a risky action was blocked pending explicit confirmation

_SECRETS: list[str] = []


def register_secret(value: Optional[str]) -> None:
    """Remember a value so later output can be scrubbed if it ever leaks into a message."""
    if value:
        _SECRETS.append(value)


def scrub(text: str) -> str:
    for s in _SECRETS:
        if s:
            text = text.replace(s, "***")
    return text


class Stop(Exception):
    def __init__(self, message: str, code: int = EXIT_ERROR):
        super().__init__(message)
        self.code = code


class Out:
    """Tiny printer that scrubs registered secrets before writing anything."""

    def line(self, text: str = "") -> None:
        print(scrub(text))

    def err(self, text: str) -> None:
        print(scrub(text), file=sys.stderr)

    def json(self, obj: Any) -> None:
        print(scrub(json.dumps(obj, indent=2, ensure_ascii=False)))


def home() -> Path:
    base = Path(os.environ.get("XDG_CONFIG_HOME", "") or (Path.home() / ".config"))
    p = base / "meta-ads"
    p.mkdir(parents=True, exist_ok=True)
    try:
        os.chmod(p, 0o700)
    except OSError:
        pass
    return p


def cred_path() -> Path:
    return home() / "credentials.env"


def config_path() -> Path:
    return home() / "config.json"


def state_path() -> Path:
    return home() / "state.json"


def audit_path() -> Path:
    return home() / "audit.log"


def _write_private(path: Path, content: str) -> None:
    tmp = path.with_suffix(path.suffix + ".tmp")
    fd = os.open(str(tmp), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    try:
        os.write(fd, content.encode("utf-8"))
    finally:
        os.close(fd)
    os.chmod(tmp, 0o600)
    tmp.replace(path)
    os.chmod(path, 0o600)


def save_token(token: str) -> Path:
    p = cred_path()
    _write_private(p, f"META_ADS_TOKEN={token}\n")
    return p


def token_source() -> Dict[str, Any]:
    """Where the token comes from: env META_ADS_TOKEN wins over the credentials file."""
    env = os.environ.get("META_ADS_TOKEN", "").strip()
    if env:
        register_secret(env)
        return {"token": env, "source": "environment variable META_ADS_TOKEN", "file_mode": None}
    p = cred_path()
    if not p.exists():
        return {"token": "", "source": None, "file_mode": None}
    data: Dict[str, str] = {}
    for line in p.read_text(encoding="utf-8").splitlines():
        if "=" in line and not line.strip().startswith("#"):
            k, v = line.split("=", 1)
            data[k.strip()] = v.strip()
    tok = data.get("META_ADS_TOKEN", "")
    if tok:
        register_secret(tok)
    mode = oct(p.stat().st_mode & 0o777)
    return {"token": tok, "source": str(p), "file_mode": mode}


def get_token() -> str:
    return token_source()["token"]


def looks_like_token(raw: str) -> bool:
    raw = raw.strip()
    return bool(raw) and (raw.startswith("EAA") or len(raw) > 40) and " " not in raw and "\n" not in raw


def load_config() -> Dict[str, Any]:
    p = config_path()
    if not p.exists():
        return {}
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return {}


def save_config(cfg: Dict[str, Any]) -> None:
    _write_private(config_path(), json.dumps(cfg, indent=2))


def load_state() -> Dict[str, Any]:
    p = state_path()
    if not p.exists():
        return {}
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return {}


def save_state(state: Dict[str, Any]) -> None:
    _write_private(state_path(), json.dumps(state, indent=2))
    try:
        os.chmod(state_path(), 0o600)
    except OSError:
        pass


def audit(event: str, detail: Dict[str, Any]) -> None:
    line = json.dumps({"ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "event": event, **detail},
                       ensure_ascii=False)
    try:
        fd = os.open(str(audit_path()), os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
        try:
            os.write(fd, (scrub(line) + "\n").encode("utf-8"))
        finally:
            os.close(fd)
    except OSError:
        pass


def graph_version() -> str:
    v = os.environ.get("META_ADS_GRAPH_VERSION", "").strip()
    return v if re.fullmatch(r"v\d{2}\.0", v) else GRAPH_VERSION


def graph_bases() -> Dict[str, str]:
    """Normal: graph.facebook.com. Tests only: META_ADS_GRAPH_URL pointing to a loopback address."""
    v = graph_version()
    override = os.environ.get("META_ADS_GRAPH_URL", "").strip().rstrip("/")
    if override:
        host = urllib.parse.urlparse(override).hostname or ""
        if host not in ("127.0.0.1", "localhost", "::1"):
            raise Stop("META_ADS_GRAPH_URL may only point to a loopback test server. Unset it.", EXIT_ERROR)
        return {"graph": f"{override}/{v}", "video": f"{override}/{v}"}
    return {"graph": f"https://graph.facebook.com/{v}", "video": f"https://graph-video.facebook.com/{v}"}


USER_AGENT = f"meta-ads-toolkit/{VERSION}"


class GraphError(Stop):
    def __init__(self, message: str, status: int = 0, fb_code: Optional[int] = None,
                 fb_subcode: Optional[int] = None):
        super().__init__(message, EXIT_ERROR)
        self.status = status
        self.fb_code = fb_code
        self.fb_subcode = fb_subcode


class RateLimited(GraphError):
    pass


def money(cents_or_major: str) -> str:
    try:
        return f"{float(cents_or_major):,.2f}"
    except ValueError:
        return cents_or_major


def to_minor(amount: float, currency_divisor: int = 100) -> int:
    return int(round(amount * currency_divisor))


def from_minor(amount_minor: Any, currency_divisor: int = 100) -> float:
    return float(amount_minor) / currency_divisor


class Graph:
    """Thin, paced HTTP client for the Meta Marketing API. Only talks to Meta."""

    def __init__(self, token: str, pace: float = 1.0, retries: int = 2, backoff: float = 5.0, out: Optional[Out] = None):
        if not token:
            raise Stop("No Meta token. Connect first: metaads.py connect --from-clipboard "
                       "(see the setup skill).", EXIT_HUMAN)
        register_secret(token)
        self.token = token
        self.pace = max(0.0, pace)
        self.retries = max(0, retries)
        self.backoff = max(0.0, backoff)
        self.out = out or Out()
        self.bases = graph_bases()
        self._last = 0.0

    def _url(self, path: str, video: bool = False) -> str:
        if path.startswith("http://") or path.startswith("https://"):
            raise Stop("Refusing an absolute URL for a Graph API call.", EXIT_ERROR)
        base = self.bases["video" if video else "graph"]
        return f"{base}/{path.lstrip('/')}"

    def _pace(self) -> None:
        wait = self.pace - (time.time() - self._last)
        if wait > 0:
            time.sleep(wait)
        self._last = time.time()

    def _send(self, method: str, url: str, data: Optional[bytes], headers: Dict[str, str]) -> Dict[str, Any]:
        req = urllib.request.Request(url, data=data, method=method, headers=headers)
        attempt = 0
        while True:
            self._pace()
            try:
                with urllib.request.urlopen(req, timeout=30) as r:
                    return json.loads(r.read().decode("utf-8") or "{}")
            except urllib.error.HTTPError as e:
                body = e.read().decode("utf-8", errors="replace")
                try:
                    payload = json.loads(body).get("error", {})
                except json.JSONDecodeError:
                    payload = {}
                code = payload.get("code")
                sub = payload.get("error_subcode")
                msg = payload.get("message") or body[:300]
                if code == 4 or code == 17 or code == 32:  # app/user rate limited
                    if attempt < self.retries:
                        attempt += 1
                        time.sleep(self.backoff * attempt)
                        continue
                    raise RateLimited(f"Meta rate limit: {msg}", e.code, code, sub)
                raise GraphError(f"Meta API error ({e.code}): {msg}", e.code, code, sub)
            except (urllib.error.URLError, TimeoutError, ConnectionError, OSError) as e:
                if attempt < self.retries:
                    attempt += 1
                    time.sleep(self.backoff * attempt)
                    continue
                raise GraphError(f"Network error reaching Meta: {e}")

    def get(self, path: str, **params: Any) -> Dict[str, Any]:
        params = {k: v for k, v in params.items() if v is not None}
        params["access_token"] = self.token
        url = self._url(path) + "?" + urllib.parse.urlencode(params)
        return self._send("GET", url, None, {"User-Agent": USER_AGENT})

    def post(self, path: str, data: Dict[str, Any]) -> Dict[str, Any]:
        data = dict(data)
        data["access_token"] = self.token
        body = urllib.parse.urlencode(data).encode("utf-8")
        return self._send("POST", self._url(path), body, {"User-Agent": USER_AGENT,
                           "Content-Type": "application/x-www-form-urlencoded"})

    def paginate(self, path: str, limit: int = 200, **params: Any):
        params = dict(params)
        params["limit"] = min(limit, 500)
        page = self.get(path, **params)
        while True:
            for item in page.get("data", []):
                yield item
            next_url = page.get("paging", {}).get("next")
            if not next_url:
                return
            host = urllib.parse.urlparse(next_url).hostname or ""
            if host not in ("graph.facebook.com", "graph-video.facebook.com",
                            urllib.parse.urlparse(self.bases["graph"]).hostname):
                raise Stop("Meta returned a pagination link outside graph.facebook.com. Refusing to follow it.",
                           EXIT_ERROR)
            page = self._send("GET", next_url, None, {"User-Agent": USER_AGENT})
