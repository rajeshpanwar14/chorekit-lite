"""Shared helpers used by every ChoreKit command."""
from __future__ import annotations

import json
import os
import re
import ssl
import sys
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterable

USER_AGENT = "ChoreKit/1.0 (+https://github.com/)"


class ChoreError(Exception):
    """An expected, user-facing error. The CLI prints it without a traceback."""


def require(module: str, pip_name: str | None = None):
    """Import an optional dependency or raise a friendly error."""
    try:
        return __import__(module)
    except ImportError as exc:  # pragma: no cover - depends on environment
        raise ChoreError(
            f"This command needs the '{pip_name or module}' package. "
            f"Install it with:  pip install {pip_name or module}"
        ) from exc


def human_size(num: float) -> str:
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if abs(num) < 1024 or unit == "TB":
            return f"{num:.0f} {unit}" if unit == "B" else f"{num:.1f} {unit}"
        num /= 1024
    return f"{num:.1f} TB"


def unique_path(path: Path) -> Path:
    """Return `path`, or `path (1)`, `path (2)`... if it already exists."""
    if not path.exists():
        return path
    stem, suffix = path.stem, path.suffix
    i = 1
    while True:
        candidate = path.with_name(f"{stem} ({i}){suffix}")
        if not candidate.exists():
            return candidate
        i += 1


def expand_inputs(inputs: Iterable[str], patterns: tuple[str, ...] = ("*",), recursive: bool = False) -> list[Path]:
    """Turn a mix of files and folders into a sorted list of files."""
    files: list[Path] = []
    for raw in inputs:
        p = Path(raw).expanduser()
        if p.is_dir():
            for pattern in patterns:
                it = p.rglob(pattern) if recursive else p.glob(pattern)
                files.extend(f for f in it if f.is_file())
        elif p.is_file():
            files.append(p)
        else:
            raise ChoreError(f"Not found: {raw}")
    # de-duplicate while keeping order
    seen: set[Path] = set()
    out = []
    for f in sorted(files):
        r = f.resolve()
        if r not in seen:
            seen.add(r)
            out.append(f)
    return out


_ENV_RE = re.compile(r"\$\{([A-Za-z_][A-Za-z0-9_]*)\}")


def substitute_env(value):
    """Replace ${VAR} with environment values in strings, lists and dicts."""
    if isinstance(value, str):
        def repl(m):
            name = m.group(1)
            if name not in os.environ:
                raise ChoreError(f"Environment variable {name} is not set (used in config).")
            return os.environ[name]
        return _ENV_RE.sub(repl, value)
    if isinstance(value, list):
        return [substitute_env(v) for v in value]
    if isinstance(value, dict):
        return {k: substitute_env(v) for k, v in value.items()}
    return value


_SSL_CONTEXT = None


def ssl_context() -> ssl.SSLContext:
    """Verified TLS context. Uses certifi's CA bundle when available, because python.org builds
    on macOS ship without system certificates (CERTIFICATE_VERIFY_FAILED)."""
    global _SSL_CONTEXT
    if _SSL_CONTEXT is None:
        try:
            import certifi
            _SSL_CONTEXT = ssl.create_default_context(cafile=certifi.where())
        except ImportError:  # pragma: no cover
            _SSL_CONTEXT = ssl.create_default_context()
    return _SSL_CONTEXT


@dataclass
class HttpResult:
    url: str
    ok: bool
    status: int | None
    elapsed_ms: int
    body: bytes = b""
    error: str = ""
    headers: dict = field(default_factory=dict)


def http_request(url: str, method: str = "GET", headers: dict | None = None,
                 body: bytes | None = None, timeout: float = 10.0) -> HttpResult:
    """Single HTTP request using only the standard library. Never raises for HTTP/network errors."""
    if not re.match(r"^https?://", url):
        return HttpResult(url, False, None, 0, error="URL must start with http:// or https://")
    hdrs = {"User-Agent": USER_AGENT}
    hdrs.update(headers or {})
    req = urllib.request.Request(url, data=body, method=method.upper(), headers=hdrs)
    start = time.monotonic()
    try:
        with urllib.request.urlopen(req, timeout=timeout, context=ssl_context()) as resp:
            data = resp.read(5_000_000)
            ms = int((time.monotonic() - start) * 1000)
            return HttpResult(url, True, resp.status, ms, data, headers=dict(resp.headers))
    except urllib.error.HTTPError as exc:
        ms = int((time.monotonic() - start) * 1000)
        data = exc.read(1_000_000) if hasattr(exc, "read") else b""
        return HttpResult(url, False, exc.code, ms, data, error=f"HTTP {exc.code}", headers=dict(exc.headers or {}))
    except Exception as exc:  # URLError, timeout, SSL, connection reset...
        ms = int((time.monotonic() - start) * 1000)
        reason = getattr(exc, "reason", exc)
        return HttpResult(url, False, None, ms, error=str(reason) or exc.__class__.__name__)


def with_retries(fn, attempts: int = 1, base_delay: float = 1.0, is_ok=lambda r: r.ok, sleep=time.sleep):
    """Call fn() up to `attempts` times with exponential backoff until is_ok(result)."""
    attempts = max(1, attempts)
    result = None
    for i in range(attempts):
        result = fn()
        if is_ok(result):
            return result
        if i < attempts - 1:
            sleep(base_delay * (2 ** i))
    return result


def post_webhook(url: str, text: str, timeout: float = 10.0) -> HttpResult:
    """Post a plain alert to Slack/Discord/generic webhooks (sends both 'text' and 'content')."""
    payload = json.dumps({"text": text, "content": text}).encode()
    return http_request(url, "POST", {"Content-Type": "application/json"}, payload, timeout)


def eprint(*args):
    print(*args, file=sys.stderr)


def print_table(rows: list[list], headers: list[str]) -> None:
    cols = [headers] + [[str(c) for c in r] for r in rows]
    widths = [max(len(r[i]) for r in cols) for i in range(len(headers))]
    line = "  ".join(h.ljust(w) for h, w in zip(headers, widths))
    print(line)
    print("  ".join("-" * w for w in widths))
    for r in cols[1:]:
        print("  ".join(c.ljust(w) for c, w in zip(r, widths)))
