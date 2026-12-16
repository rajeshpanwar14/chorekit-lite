# ChoreKit Lite

[![tests](https://github.com/rajeshpanwar14/chorekit-lite/actions/workflows/tests.yml/badge.svg)](https://github.com/rajeshpanwar14/chorekit-lite/actions/workflows/tests.yml)
![python](https://img.shields.io/badge/python-3.9%2B-blue) ![license](https://img.shields.io/badge/license-MIT-green)

Two small, tested command-line tools for everyday chores:

- **`organize`** sorts a messy folder into `Images/`, `Documents/`, `Spreadsheets/`… or by date. It is **dry-run by default**, and every applied run writes an **undo log**.
- **`uptime`** checks that websites are up, fast and showing the right text. It logs to CSV, alerts Slack/Discord **only when a site changes state**, and exits with code 1 when something is down, which is handy for cron and CI.

The only dependency is `certifi`. It runs on Python 3.9+ on macOS, Linux and Windows.

## Install
```bash
pip install git+https://github.com/rajeshpanwar14/chorekit-lite
```

## Organize a folder, safely
```text
$ chorekit-lite organize ~/Downloads
  IMG_2041.jpg  ->  Images/IMG_2041.jpg
  Screenshot 2026-03-02.png  ->  Images/Screenshot 2026-03-02.png
  budget.xlsx  ->  Spreadsheets/budget.xlsx
  installer.dmg  ->  Installers/installer.dmg
  script.py  ->  Code/script.py
  song.mp3  ->  Audio/song.mp3
  tax-receipt.pdf  ->  Documents/tax-receipt.pdf

Dry run: 7 file(s) would move. Re-run with --apply to do it.

$ chorekit-lite organize ~/Downloads --apply
...
Moved 7 file(s). Undo with:
  chorekit-lite organize --undo "Downloads/.chorekit-undo-20261217-002227.json"

$ chorekit-lite organize --undo "Downloads/.chorekit-undo-20261217-002227.json"
Restored 7 file(s).
```
Options:
- `--by type|ext|date` (date gives `2026/2026-03/`)
- `--dest DIR`
- `--recursive`
- `--include-hidden`

Name collisions become `file (1).pdf`; nothing is ever overwritten.

## Check that sites are up
```text
$ chorekit-lite uptime https://example.com https://www.python.org --max-ms 3000
state  code  time    url
-----  ----  ------  ----------------------
UP     200   131 ms  https://example.com
UP     200   77 ms   https://www.python.org
```
Options:
- `--file urls.txt`: one URL per line, `#` comments allowed
- `--expect-text "Add to cart"`: the page must contain this text
- `--retries N`: retries use exponential backoff
- `--log uptime.csv`: append results to a CSV file
- `--webhook https://hooks.slack.com/...`: send an alert on state change only
- `--json`: print JSON instead of a table

Run it every 5 minutes with cron:
```cron
*/5 * * * * /path/to/chorekit-lite uptime --file ~/urls.txt --log ~/uptime.csv --webhook https://hooks.slack.com/services/XXX
```

## How the undo works
1. **Plan:** build `(source, destination)` pairs and resolve name collisions while planning.
2. **Show:** the default run only prints the plan.
3. **Apply and log:** each completed move is written to `.chorekit-undo-<time>.json`, inside a `finally:` block, so even a crashed run leaves an accurate log.
4. **Undo:** replay the log in reverse, never overwrite, and remove folders that are now empty.

## Development
```bash
pip install -e ".[dev]"
pytest -q
```

## Want the full toolkit?
ChoreKit Lite is the free sample of **[ChoreKit](https://rajpanwar.gumroad.com/l/chorekit)**, which adds 8 more tested tools:
- CSV clean, merge, filter and split
- Excel ↔ CSV
- PDF merge, split, extract and text
- JSON ↔ CSV
- HTML reports
- Image resize, WebP and EXIF/GPS stripping
- Checksummed backups
- API health checks

It also includes 54 tests, sample data and step-by-step guides.

## License
MIT. See [LICENSE](LICENSE).
