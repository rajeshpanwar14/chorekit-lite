from __future__ import annotations

import argparse
import sys

from . import __version__, organize, uptime
from .common import ChoreError

FULL = "Want CSV/Excel/PDF/images/backups/API checks too? See the full ChoreKit (link in README)."


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="chorekit-lite", description="ChoreKit Lite: organize folders and check uptime.", epilog=FULL)
    parser.add_argument("--version", action="version", version=f"chorekit-lite {__version__}")
    sub = parser.add_subparsers(dest="command", metavar="<command>")
    organize.register(sub)
    uptime.register(sub)
    args = parser.parse_args(argv)
    if not getattr(args, "func", None):
        parser.print_help()
        return 2
    try:
        return int(args.func(args) or 0)
    except ChoreError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
