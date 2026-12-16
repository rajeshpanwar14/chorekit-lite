"""chorekit uptime — check websites are up, fast and showing the right content."""
from __future__ import annotations

import csv
import datetime as dt
import json
from pathlib import Path

from .common import ChoreError, HttpResult, http_request, post_webhook, print_table, with_retries

STATE_FILE = ".chorekit-uptime-state.json"


def load_urls(urls: list[str], url_file: str | None) -> list[str]:
    out = list(urls)
    if url_file:
        for line in Path(url_file).read_text(encoding="utf-8").splitlines():
            line = line.split("#", 1)[0].strip()
            if line:
                out.append(line)
    if not out:
        raise ChoreError("Give at least one URL, or --file urls.txt")
    return out


def check(url: str, timeout: float, expect_text: str | None, max_ms: int | None, retries: int, sleep=None) -> tuple[HttpResult, str]:
    def once():
        return http_request(url, timeout=timeout)

    def ok(r: HttpResult):
        return evaluate(r, expect_text, max_ms) == "UP"

    kwargs = {"sleep": sleep} if sleep else {}
    r = with_retries(once, attempts=retries + 1, base_delay=1.0, is_ok=ok, **kwargs)
    return r, evaluate(r, expect_text, max_ms)


def evaluate(r: HttpResult, expect_text: str | None, max_ms: int | None) -> str:
    if r.status is None or not (200 <= r.status < 400):
        return "DOWN"
    if expect_text and expect_text.lower() not in r.body.decode("utf-8", "replace").lower():
        return "CONTENT"
    if max_ms and r.elapsed_ms > max_ms:
        return "SLOW"
    return "UP"


def register(sub):
    p = sub.add_parser("uptime", help="Check that websites are up (status, speed, expected text).",
                       description="Exit code is 0 when every URL is UP, 1 otherwise — handy for cron/CI.")
    p.add_argument("urls", nargs="*")
    p.add_argument("--file", help="Text file with one URL per line (# comments allowed)")
    p.add_argument("--timeout", type=float, default=10.0)
    p.add_argument("--retries", type=int, default=1, help="Retries with backoff before calling a site down (default 1)")
    p.add_argument("--expect-text", help="Text that must appear in the page")
    p.add_argument("--max-ms", type=int, help="Mark as SLOW if slower than this many milliseconds")
    p.add_argument("--log", help="Append results to this CSV file")
    p.add_argument("--webhook", help="Slack/Discord/generic webhook to alert when a site changes state")
    p.add_argument("--json", action="store_true", help="Print JSON instead of a table")
    p.set_defaults(func=run)


def run(args) -> int:
    urls = load_urls(args.urls, args.file)
    now = dt.datetime.now().isoformat(timespec="seconds")
    results = []
    for url in urls:
        r, state = check(url, args.timeout, args.expect_text, args.max_ms, max(0, args.retries))
        results.append({"time": now, "url": url, "state": state, "status": r.status or "", "ms": r.elapsed_ms, "error": r.error})

    if args.json:
        print(json.dumps(results, indent=2))
    else:
        print_table([[x["state"], x["status"], f"{x['ms']} ms", x["url"], x["error"]] for x in results],
                    ["state", "code", "time", "url", "error"])

    if args.log:
        log = Path(args.log)
        new = not log.exists()
        log.parent.mkdir(parents=True, exist_ok=True)
        with log.open("a", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, fieldnames=["time", "url", "state", "status", "ms", "error"])
            if new:
                w.writeheader()
            w.writerows(results)

    if args.webhook:
        # only alert on state changes, so a down site doesn't spam you every 5 minutes
        state_path = Path(args.log).parent / STATE_FILE if args.log else Path.home() / STATE_FILE
        try:
            previous = json.loads(state_path.read_text())
        except (OSError, ValueError):
            previous = {}
        changes = [x for x in results if previous.get(x["url"], "UP") != x["state"]]
        if changes:
            lines = [f"{x['state']}: {x['url']} ({x['status'] or x['error']}, {x['ms']} ms)" for x in changes]
            post_webhook(args.webhook, "ChoreKit Lite uptime alert\n" + "\n".join(lines))
        previous.update({x["url"]: x["state"] for x in results})
        state_path.write_text(json.dumps(previous, indent=2))

    return 0 if all(x["state"] == "UP" for x in results) else 1
