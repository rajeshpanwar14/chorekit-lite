"""chorekit organize — sort a messy folder into tidy sub-folders, with dry-run and undo."""
from __future__ import annotations

import datetime as dt
import json
import shutil
from pathlib import Path

from .common import ChoreError, unique_path

CATEGORIES = {
    "Images": {".jpg", ".jpeg", ".png", ".gif", ".webp", ".heic", ".bmp", ".tif", ".tiff", ".svg", ".raw", ".cr2", ".nef"},
    "Documents": {".pdf", ".doc", ".docx", ".odt", ".rtf", ".txt", ".md", ".pages", ".epub"},
    "Spreadsheets": {".xls", ".xlsx", ".xlsm", ".ods", ".csv", ".tsv", ".numbers"},
    "Presentations": {".ppt", ".pptx", ".odp", ".key"},
    "Audio": {".mp3", ".wav", ".flac", ".aac", ".m4a", ".ogg", ".aiff"},
    "Video": {".mp4", ".mov", ".avi", ".mkv", ".webm", ".m4v", ".wmv"},
    "Archives": {".zip", ".rar", ".7z", ".tar", ".gz", ".bz2", ".xz", ".tgz"},
    "Code": {".py", ".js", ".ts", ".html", ".css", ".json", ".yaml", ".yml", ".sh", ".java", ".c", ".cpp", ".h", ".go", ".rs", ".rb", ".php", ".sql", ".ipynb"},
    "Installers": {".dmg", ".pkg", ".exe", ".msi", ".deb", ".rpm", ".apk", ".appimage"},
    "Fonts": {".ttf", ".otf", ".woff", ".woff2"},
}
UNDO_PREFIX = ".chorekit-undo-"


def category_for(path: Path) -> str:
    ext = path.suffix.lower()
    for name, exts in CATEGORIES.items():
        if ext in exts:
            return name
    return "Other"


def target_folder(path: Path, by: str) -> str:
    if by == "type":
        return category_for(path)
    if by == "ext":
        return (path.suffix.lower().lstrip(".") or "no-extension")
    if by == "date":
        ts = dt.datetime.fromtimestamp(path.stat().st_mtime)
        return f"{ts:%Y}/{ts:%Y-%m}"
    raise ChoreError(f"Unknown --by value: {by}")


def plan_moves(src: Path, dest: Path, by: str, recursive: bool, include_hidden: bool) -> list[tuple[Path, Path]]:
    if not src.is_dir():
        raise ChoreError(f"Not a folder: {src}")
    files = src.rglob("*") if recursive else src.iterdir()
    moves: list[tuple[Path, Path]] = []
    reserved: set[Path] = set()
    dest_res = dest.resolve()
    for f in sorted(files):
        if not f.is_file() or f.is_symlink():
            continue
        if f.name.startswith(UNDO_PREFIX):
            continue
        rel_parts = f.relative_to(src).parts
        if not include_hidden and any(p.startswith(".") for p in rel_parts):
            continue
        folder = dest / target_folder(f, by)
        # skip files that are already where they belong
        if f.parent.resolve() == folder.resolve():
            continue
        # when recursive, don't re-sort files already inside the destination tree
        if recursive and dest_res in f.resolve().parents and f.resolve().parent != dest_res:
            continue
        target = folder / f.name
        n = 1
        while target.exists() or target in reserved:
            target = folder / f"{f.stem} ({n}){f.suffix}"
            n += 1
        reserved.add(target)
        moves.append((f, target))
    return moves


def apply_moves(moves: list[tuple[Path, Path]], log_dir: Path) -> Path:
    log_dir.mkdir(parents=True, exist_ok=True)
    log_path = unique_path(log_dir / f"{UNDO_PREFIX}{dt.datetime.now():%Y%m%d-%H%M%S}.json")
    done = []
    try:
        for src, dst in moves:
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(src), str(dst))
            done.append({"from": str(src.resolve()), "to": str(dst.resolve())})
    finally:
        # Always write the log so partial runs can still be undone.
        log_path.write_text(json.dumps({"version": 1, "moves": done}, indent=2))
    return log_path


def undo(log_path: Path) -> int:
    if not log_path.is_file():
        raise ChoreError(f"Undo log not found: {log_path}")
    data = json.loads(log_path.read_text())
    restored = 0
    for m in reversed(data.get("moves", [])):
        src, dst = Path(m["to"]), Path(m["from"])
        if not src.exists():
            print(f"  skip (missing): {src}")
            continue
        dst.parent.mkdir(parents=True, exist_ok=True)
        final = unique_path(dst)
        shutil.move(str(src), str(final))
        restored += 1
        # remove folders we emptied
        parent = src.parent
        while parent != parent.parent:
            try:
                parent.rmdir()
            except OSError:
                break
            parent = parent.parent
    log_path.rename(log_path.with_suffix(".undone.json"))
    return restored


def register(sub):
    p = sub.add_parser("organize", help="Sort files into folders by type, extension or date (dry-run by default).",
                       description="Sort a folder of files into sub-folders. Nothing moves unless you pass --apply. "
                                   "Every applied run writes an undo log.")
    p.add_argument("folder", nargs="?", help="Folder to organize")
    p.add_argument("--by", choices=["type", "ext", "date"], default="type", help="How to group files (default: type)")
    p.add_argument("--dest", help="Where to create the sub-folders (default: inside the folder itself)")
    p.add_argument("--recursive", action="store_true", help="Also process files inside sub-folders")
    p.add_argument("--include-hidden", action="store_true", help="Include dot-files and hidden folders")
    p.add_argument("--apply", action="store_true", help="Actually move files (otherwise just show the plan)")
    p.add_argument("--undo", metavar="LOG", help="Undo a previous run using its .chorekit-undo-*.json log")
    p.set_defaults(func=run)


def run(args) -> int:
    if args.undo:
        n = undo(Path(args.undo).expanduser())
        print(f"Restored {n} file(s).")
        return 0
    if not args.folder:
        raise ChoreError("Give a folder to organize, or --undo LOG.")
    src = Path(args.folder).expanduser()
    dest = Path(args.dest).expanduser() if args.dest else src
    moves = plan_moves(src, dest, args.by, args.recursive, args.include_hidden)
    if not moves:
        print("Nothing to do — folder is already organized.")
        return 0
    for s, d in moves:
        print(f"  {s.relative_to(src)}  ->  {d.relative_to(dest) if dest in d.parents else d}")
    if not args.apply:
        print(f"\nDry run: {len(moves)} file(s) would move. Re-run with --apply to do it.")
        return 0
    log = apply_moves(moves, dest)
    print(f"\nMoved {len(moves)} file(s). Undo with:\n  chorekit-lite organize --undo \"{log}\"")
    return 0
