from __future__ import annotations

import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def _backup_module():
    spec = importlib.util.spec_from_file_location(
        "backup_script", ROOT / "scripts" / "backup.py"
    )
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def _make_backup(root: Path, stamp: str) -> Path:
    folder = root / stamp
    folder.mkdir(parents=True)
    (folder / "manifest.json").write_text(json.dumps({"created_at": stamp}), encoding="utf-8")
    return folder


def test_prune_keeps_daily_and_weekly_backups(tmp_path) -> None:
    backup = _backup_module()
    # 10 hari berturut-turut: harus menyisakan 7 terbaru + 4 mingguan baru.
    stamps = [
        "20261101T020000Z",
        "20261102T020000Z",
        "20261103T020000Z",
        "20261104T020000Z",
        "20261105T020000Z",
        "20261106T020000Z",
        "20261107T020000Z",
        "20261108T020000Z",
        "20261109T020000Z",
        "20261110T020000Z",
    ]
    for stamp in stamps:
        _make_backup(tmp_path, stamp)

    removed = backup.prune_backups(tmp_path, daily=7, weekly=4)

    remaining = sorted(p.name for p in tmp_path.iterdir() if p.is_dir())
    # 7 harian terbaru + wakil mingguan (maksimal 4 minggu) dari sisanya.
    assert len(remaining) == 9
    assert len(removed) == 1
    assert {p.name for p in removed} == {"20261102T020000Z"}
    assert "20261101T020000Z" in remaining


def test_prune_ignores_folders_without_manifest(tmp_path) -> None:
    backup = _backup_module()
    (tmp_path / "20261101T020000Z").mkdir()
    _make_backup(tmp_path, "20261102T020000Z")

    removed = backup.prune_backups(tmp_path, daily=1, weekly=1)

    assert removed == []
    assert (tmp_path / "20261101T020000Z").is_dir()
