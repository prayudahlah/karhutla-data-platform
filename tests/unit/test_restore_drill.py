from __future__ import annotations

import importlib.util
import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]


def _restore_module():
    spec = importlib.util.spec_from_file_location(
        "restore_script", ROOT / "scripts" / "restore.py"
    )
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def _make_backup(root: Path, stamp: str, created_at: str | None = None) -> Path:
    folder = root / stamp
    folder.mkdir(parents=True)
    manifest = {"created_at": created_at or f"{stamp[:4]}-{stamp[4:6]}-{stamp[6:8]}T00:00:00+00:00"}
    (folder / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    return folder


def test_latest_backup_picks_newest_folder(tmp_path: Path) -> None:
    restore = _restore_module()
    _make_backup(tmp_path, "20261101T000000Z")
    newest = _make_backup(tmp_path, "20261130T000000Z")

    assert restore._latest_backup(tmp_path) == newest


def test_latest_backup_requires_manifest(tmp_path: Path) -> None:
    restore = _restore_module()
    (tmp_path / "20261101T000000Z").mkdir()

    with pytest.raises(FileNotFoundError):
        restore._latest_backup(tmp_path)


def test_latest_backup_rejects_missing_root(tmp_path: Path) -> None:
    restore = _restore_module()

    with pytest.raises(FileNotFoundError):
        restore._latest_backup(tmp_path / "tidak-ada")


def test_backup_info_computes_rpo_proxy(tmp_path: Path) -> None:
    restore = _restore_module()
    created = datetime(2026, 11, 30, 2, 0, tzinfo=UTC)
    backup = _make_backup(tmp_path, "20261130T020000Z", created.isoformat())

    info = restore._backup_info(backup, created + timedelta(hours=3))

    assert info["git_commit"] is None
    assert info["age_seconds"] == 10800.0


def test_backup_info_tolerates_missing_created_at(tmp_path: Path) -> None:
    restore = _restore_module()
    folder = tmp_path / "20261130T020000Z"
    folder.mkdir(parents=True)
    (folder / "manifest.json").write_text("{}", encoding="utf-8")

    info = restore._backup_info(folder, datetime.now(UTC))

    assert info["age_seconds"] is None


def test_restore_ok_requires_core_tables() -> None:
    restore = _restore_module()

    assert restore._restore_ok(
        {
            "gold_cell_daily": 10,
            "gold_province_daily": 2,
            "gold_burn_scar_monthly": 1,
            "gold_risk_prediction_daily": 0,
        }
    )
    assert not restore._restore_ok(
        {
            "gold_cell_daily": 0,
            "gold_province_daily": 2,
            "gold_burn_scar_monthly": 1,
        }
    )
    assert not restore._restore_ok({})


def test_iceberg_published_at_reads_pointer(tmp_path: Path) -> None:
    restore = _restore_module()
    (tmp_path / "current.json").write_text(
        json.dumps({"published_at": "2026-12-12T07:00:00+00:00"}),
        encoding="utf-8",
    )

    assert restore._iceberg_published_at(tmp_path) == "2026-12-12T07:00:00+00:00"


def test_iceberg_published_at_handles_missing_pointer(tmp_path: Path) -> None:
    restore = _restore_module()

    assert restore._iceberg_published_at(tmp_path) is None
