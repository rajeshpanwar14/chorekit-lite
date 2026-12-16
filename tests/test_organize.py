"""Tests for organize, backup and images."""
import json
import os
import zipfile
from pathlib import Path

import pytest

from chorekit_lite import organize


def make(path: Path, content="x"):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content)
    return path


# ---------- organize ----------

def test_organize_dry_run_moves_nothing(tmp_path, cli):
    make(tmp_path / "a.pdf")
    make(tmp_path / "b.jpg")
    code, out, _ = cli("organize", tmp_path)
    assert code == 0 and "Dry run: 2 file(s)" in out
    assert (tmp_path / "a.pdf").exists() and not (tmp_path / "Documents").exists()


def test_organize_apply_and_undo(tmp_path, cli):
    make(tmp_path / "a.pdf", "pdf")
    make(tmp_path / "b.jpg", "img")
    make(tmp_path / "c.unknown")
    make(tmp_path / ".hidden")
    code, out, _ = cli("organize", tmp_path, "--apply")
    assert code == 0
    assert (tmp_path / "Documents" / "a.pdf").read_text() == "pdf"
    assert (tmp_path / "Images" / "b.jpg").exists()
    assert (tmp_path / "Other" / "c.unknown").exists()
    assert (tmp_path / ".hidden").exists()  # hidden files left alone
    log = next(tmp_path.glob(".chorekit-undo-*.json"))
    code, out, _ = cli("organize", "--undo", log)
    assert code == 0 and "Restored 3" in out
    assert (tmp_path / "a.pdf").read_text() == "pdf"
    assert not (tmp_path / "Documents").exists()  # emptied folders removed


def test_organize_name_collision(tmp_path):
    make(tmp_path / "Documents" / "a.pdf", "old")
    make(tmp_path / "a.pdf", "new")
    moves = organize.plan_moves(tmp_path, tmp_path, "type", False, False)
    assert moves[0][1].name == "a (1).pdf"


def test_organize_by_ext_and_date(tmp_path):
    f = make(tmp_path / "x.CSV")
    os.utime(f, (1_700_000_000, 1_700_000_000))  # Nov 2023
    assert organize.plan_moves(tmp_path, tmp_path, "ext", False, False)[0][1].parent.name == "csv"
    target = organize.plan_moves(tmp_path, tmp_path, "date", False, False)[0][1]
    assert target.parent.name == "2023-11" and target.parent.parent.name == "2023"


def test_organize_idempotent(tmp_path, cli):
    make(tmp_path / "a.pdf")
    cli("organize", tmp_path, "--apply")
    code, out, _ = cli("organize", tmp_path, "--apply")
    assert "already organized" in out


def test_organize_missing_folder(tmp_path, cli):
    code, _, err = cli("organize", tmp_path / "nope")
    assert code == 2 and "Not a folder" in err


