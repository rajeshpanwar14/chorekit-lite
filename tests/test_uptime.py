"""Uptime tests against a local server (no internet needed)."""
import json

from chorekit_lite.common import HttpResult, with_retries


def test_uptime_up_and_down(server, cli, tmp_path):
    _, base = server
    log = tmp_path / "log.csv"
    code, out, _ = cli("uptime", f"{base}/ok", f"{base}/down", "--retries", "0", "--log", log)
    assert code == 1
    assert "UP" in out and "DOWN" in out
    assert log.read_text().count("\n") == 3  # header + 2 rows


def test_uptime_expect_text_and_file(server, cli, tmp_path):
    _, base = server
    urls = tmp_path / "urls.txt"
    urls.write_text(f"# my sites\n{base}/ok\n\n")
    code, out, _ = cli("uptime", "--file", urls, "--expect-text", "welcome", "--retries", "0")
    assert code == 0
    code, out, _ = cli("uptime", "--file", urls, "--expect-text", "SOLD OUT", "--retries", "0")
    assert code == 1 and "CONTENT" in out


def test_uptime_bad_url_and_refused(cli):
    code, out, _ = cli("uptime", "ftp://x", "http://127.0.0.1:9", "--retries", "0", "--timeout", "2", "--json")
    data = json.loads(out)
    assert code == 1 and all(d["state"] == "DOWN" for d in data)


def test_uptime_webhook_only_on_change(server, cli, tmp_path):
    srv, base = server
    log = tmp_path / "log.csv"
    args = ("uptime", f"{base}/down", "--retries", "0", "--log", log, "--webhook", f"{base}/hook")
    cli(*args)
    cli(*args)  # still down: no second alert
    assert len(srv.posts) == 1
    assert "DOWN" in json.loads(srv.posts[0])["text"]


def test_retries_backoff():
    calls, sleeps = [], []
    results = iter([HttpResult("u", False, 500, 1), HttpResult("u", False, 500, 1), HttpResult("u", True, 200, 1)])
    r = with_retries(lambda: (calls.append(1), next(results))[1], attempts=3, base_delay=0.5, sleep=sleeps.append)
    assert r.ok and len(calls) == 3 and sleeps == [0.5, 1.0]