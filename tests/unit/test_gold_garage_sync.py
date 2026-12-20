from __future__ import annotations

import hashlib
from pathlib import Path

import pytest

from batch.gold import garage_sync
from common.storage import ObjectNotFoundError


class _FakePaginator:
    def __init__(self, client: _FakeClient) -> None:
        self.client = client

    def paginate(self, *, Bucket: str, Prefix: str = ""):
        contents = [
            {"Key": key, "Size": len(body)}
            for key, body in sorted(self.client.objects.items())
            if key.startswith(Prefix)
        ]
        yield {"Contents": contents}


class _FakeClient:
    def __init__(self) -> None:
        self.objects: dict[str, bytes] = {}

    def upload_file(self, filename, bucket, key, ExtraArgs=None):
        self.objects[key] = Path(filename).read_bytes()

    def get_paginator(self, name: str):
        return _FakePaginator(self)

    def delete_objects(self, *, Bucket: str, Delete: dict):
        for item in Delete["Objects"]:
            self.objects.pop(item["Key"], None)
        return {"Errors": []}


class _FakeStore:
    def __init__(self) -> None:
        self.bucket = "lakehouse"
        self.client = _FakeClient()

    def head_object(self, key: str) -> dict:
        if key not in self.client.objects:
            raise ObjectNotFoundError(f"not found: {key}")
        body = self.client.objects[key]
        return {
            "ContentLength": len(body),
            "ETag": f'"{hashlib.md5(body).hexdigest()}"',
        }


def test_sync_tree_uploads_then_skips_unchanged(tmp_path: Path) -> None:
    store = _FakeStore()
    root = tmp_path / "published"
    (root / "cell_daily" / "date=2026-11-29").mkdir(parents=True)
    parquet = root / "cell_daily" / "date=2026-11-29" / "part.parquet"
    parquet.write_bytes(b"data-v1")
    (root / "manifest.json").write_text("{}", encoding="utf-8")

    first = garage_sync.sync_tree(store, root, "gold/published")
    assert first["files"] == 2
    assert first["uploaded"] == 2
    assert first["skipped"] == 0
    assert "gold/published/cell_daily/date=2026-11-29/part.parquet" in store.client.objects

    second = garage_sync.sync_tree(store, root, "gold/published")
    assert second["uploaded"] == 0
    assert second["skipped"] == 2

    parquet.write_bytes(b"data-v2")
    third = garage_sync.sync_tree(store, root, "gold/published")
    assert third["uploaded"] == 1
    assert third["skipped"] == 1


def test_delete_prefix_only_removes_matching_prefix() -> None:
    store = _FakeStore()
    store.client.objects.update(
        {
            "gold/iceberg/gold/garage_test_1/a.parquet": b"a",
            "gold/iceberg/gold/cell_daily/b.parquet": b"b",
            "gold/published/keep.parquet": b"k",
        }
    )

    deleted = garage_sync.delete_prefix(store, "gold/iceberg")

    assert deleted == 2
    assert list(store.client.objects) == ["gold/published/keep.parquet"]


def test_sync_ml_artifacts_skips_missing_optional_roots(tmp_path: Path) -> None:
    store = _FakeStore()
    models = tmp_path / "models"
    (models / "temporal" / "run-1").mkdir(parents=True)
    (models / "temporal" / "run-1" / "metrics.json").write_text("{}", encoding="utf-8")

    result = garage_sync.sync_ml_artifacts(
        store,
        models_root=models,
        splits_root=tmp_path / "splits",
        manifests_root=tmp_path / "manifests",
    )

    assert set(result) == {"models"}
    assert result["models"]["uploaded"] == 1
    assert "gold/models/temporal/run-1/metrics.json" in store.client.objects


def test_publish_iceberg_clean_and_env_override(tmp_path: Path, monkeypatch) -> None:
    store = _FakeStore()
    store.client.objects["gold/iceberg/gold/garage_test_x/a.parquet"] = b"x"
    catalog_root = tmp_path / "iceberg_mirror"
    catalog_root.mkdir()
    (catalog_root / "catalog.db").write_bytes(b"old")
    (catalog_root / "current.json").write_text("{}", encoding="utf-8")

    calls: dict[str, object] = {}
    closed = {"value": False}

    class _Connection:
        def close(self) -> None:
            closed["value"] = True

    class _Catalog:
        def table_exists(self, identifier: str) -> bool:
            return True

    def fake_load_catalog(path: Path):
        calls["catalog_root"] = path
        return _Catalog()

    def fake_publish_all(catalog, connection, gold_root, **kwargs):
        calls["warehouse_env"] = __import__("os").environ.get("ICEBERG_WAREHOUSE")
        calls["kwargs"] = kwargs
        return [{"table": "gold.cell_daily", "rows": 10}]

    monkeypatch.setattr(garage_sync.gold_publish, "load_catalog", fake_load_catalog)
    monkeypatch.setattr(garage_sync.gold_publish, "publish_all", fake_publish_all)
    monkeypatch.setattr(garage_sync.duckdb, "connect", lambda: _Connection())
    monkeypatch.setattr(
        garage_sync,
        "list_prefix_stats",
        lambda store, prefix: {"objects": 1, "bytes": 10},
    )

    result = garage_sync.publish_iceberg(
        store,
        gold_root=tmp_path / "published",
        catalog_root=catalog_root,
        warehouse="s3://lakehouse/gold/iceberg",
        clean=True,
        run_id="run-1",
    )

    assert result["deleted_objects"] == 1
    assert result["mode"] == "full"
    assert result["garage"] == {"objects": 1, "bytes": 10}
    assert calls["catalog_root"] == catalog_root
    assert calls["warehouse_env"] == "s3://lakehouse/gold/iceberg"
    assert calls["kwargs"]["strict"] is True
    assert calls["kwargs"]["iceberg_root"] == catalog_root
    assert calls["kwargs"]["run_id"] == "run-1"
    assert not (catalog_root / "catalog.db").exists()
    assert not (catalog_root / "current.json").exists()
    assert closed["value"] is True
    assert "gold/iceberg/gold/garage_test_x/a.parquet" not in store.client.objects


def test_publish_iceberg_skips_when_mirror_state_matches(tmp_path: Path, monkeypatch) -> None:
    store = _FakeStore()
    local_state = tmp_path / "local_state.json"
    state_payload = {"tables": {"cell_daily": {"parquet": {"row_count": 10}}}}
    local_state.write_text(__import__("json").dumps(state_payload), encoding="utf-8")
    catalog_root = tmp_path / "iceberg_mirror"
    catalog_root.mkdir()
    (catalog_root / "catalog.db").write_bytes(b"ok")
    (catalog_root / "current.json").write_text("{}", encoding="utf-8")
    (catalog_root / "publish_state.json").write_text(
        __import__("json").dumps(state_payload), encoding="utf-8"
    )

    def fail_publish(*args, **kwargs):
        raise AssertionError("publish_all tidak boleh dipanggil jika mirror sudah sinkron")

    monkeypatch.setattr(garage_sync.gold_publish, "publish_all", fail_publish)
    monkeypatch.setattr(
        garage_sync, "list_prefix_stats", lambda store, prefix: {"objects": 2, "bytes": 20}
    )

    result = garage_sync.publish_iceberg(
        store,
        gold_root=tmp_path / "published",
        catalog_root=catalog_root,
        warehouse="s3://lakehouse/gold/iceberg",
        tables=("cell_daily",),
        source_state=local_state,
    )

    assert result["skipped"] is True
    assert result["garage"] == {"objects": 2, "bytes": 20}


def test_s3_uri_parts_rejects_non_s3(tmp_path: Path) -> None:
    with pytest.raises(garage_sync.GarageSyncError):
        garage_sync.s3_uri_parts(str(tmp_path))
    assert garage_sync.s3_uri_parts("s3://lakehouse/gold/iceberg") == (
        "lakehouse",
        "gold/iceberg",
    )
