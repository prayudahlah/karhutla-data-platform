"""Sinkronisasi data Gold dan artefak ML ke Garage.

Modul ini membuat Garage menjadi mirror lengkap untuk data yang dipakai ML:

- Iceberg Gold dipublish ke ``s3://lakehouse/gold/iceberg`` memakai katalog
  SQLite mirror terpisah (default ``data/gold/_iceberg_garage``) sehingga
  katalog canonical lokal tidak berubah.
- Parquet Gold + tabel fitur ML diunggah ke ``gold/published/``.
- Artefak model + split/manifest ML diunggah ke ``gold/models/``,
  ``gold/splits/``, dan ``gold/manifests/``.

Upload file bersifat idempotent: file yang ETag/size-nya sama dengan objek di
Garage dilewati.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from pathlib import Path
from typing import Any

import duckdb

from batch.gold import publish as gold_publish
from common.config import GarageSettings, load_dotenv
from common.storage import BronzeStore, ObjectNotFoundError

DEFAULT_PUBLISHED_ROOT = Path("data/gold/published")
DEFAULT_MODELS_ROOT = Path("data/gold/models")
DEFAULT_SPLITS_ROOT = Path("data/gold/splits")
DEFAULT_MANIFESTS_ROOT = Path("data/gold/manifests")
DEFAULT_CATALOG_ROOT = Path("data/gold/_iceberg_garage")
DEFAULT_WAREHOUSE = "s3://lakehouse/gold/iceberg"

GOLD_PUBLISHED_PREFIX = "gold/published"
GOLD_MODELS_PREFIX = "gold/models"
GOLD_SPLITS_PREFIX = "gold/splits"
GOLD_MANIFESTS_PREFIX = "gold/manifests"


class GarageSyncError(RuntimeError):
    """Kesalahan konfigurasi atau sinkronisasi Gold/ML ke Garage."""


def build_store() -> BronzeStore:
    load_dotenv(".env")
    return BronzeStore(GarageSettings.from_env())


def s3_uri_parts(uri: str) -> tuple[str, str]:
    if not uri.startswith("s3://"):
        raise GarageSyncError(f"Warehouse harus URI s3://, dapat {uri!r}")
    rest = uri[5:]
    bucket, _, prefix = rest.partition("/")
    if not bucket:
        raise GarageSyncError(f"Bucket kosong pada URI {uri!r}")
    return bucket, prefix.strip("/")


def _md5_file(path: Path) -> str:
    digest = hashlib.md5()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _content_type(path: Path) -> str:
    return {
        ".parquet": "application/vnd.apache.parquet",
        ".json": "application/json",
        ".jsonl": "application/x-ndjson",
        ".csv": "text/csv",
        ".md": "text/markdown",
        ".yaml": "application/yaml",
        ".yml": "application/yaml",
        ".png": "image/png",
        ".joblib": "application/octet-stream",
    }.get(path.suffix.lower(), "application/octet-stream")


def _remote_matches(store: BronzeStore, key: str, path: Path) -> bool:
    try:
        head = store.head_object(key)
    except ObjectNotFoundError:
        return False
    etag = str(head.get("ETag", "")).strip('"')
    if not etag or "-" in etag:
        return False
    return int(head.get("ContentLength", -1)) == path.stat().st_size and etag == _md5_file(path)


def _upload_file(store: BronzeStore, key: str, path: Path) -> None:
    store.client.upload_file(
        str(path),
        store.bucket,
        key,
        ExtraArgs={"ContentType": _content_type(path)},
    )


def list_prefix_stats(store: BronzeStore, prefix: str) -> dict[str, int]:
    normalized = prefix.strip("/")
    paginator = store.client.get_paginator("list_objects_v2")
    objects = 0
    total_bytes = 0
    kwargs: dict[str, Any] = {"Bucket": store.bucket}
    if normalized:
        kwargs["Prefix"] = f"{normalized}/"
    for page in paginator.paginate(**kwargs):
        for item in page.get("Contents", []):
            objects += 1
            total_bytes += int(item.get("Size", 0))
    return {"objects": objects, "bytes": total_bytes}


def delete_prefix(store: BronzeStore, prefix: str) -> int:
    normalized = prefix.strip("/")
    if not normalized:
        raise GarageSyncError("Refusing to delete entire bucket")
    paginator = store.client.get_paginator("list_objects_v2")
    keys: list[str] = []
    for page in paginator.paginate(Bucket=store.bucket, Prefix=f"{normalized}/"):
        keys.extend(str(item["Key"]) for item in page.get("Contents", []))
    deleted = 0
    for start in range(0, len(keys), 1000):
        chunk = keys[start : start + 1000]
        response = store.client.delete_objects(
            Bucket=store.bucket,
            Delete={"Objects": [{"Key": key} for key in chunk], "Quiet": True},
        )
        errors = response.get("Errors") or []
        if errors:
            raise GarageSyncError(f"Gagal menghapus objek di {normalized}/: {errors[:3]}")
        deleted += len(chunk)
    return deleted


def sync_tree(
    store: BronzeStore,
    local_root: str | Path,
    prefix: str,
    *,
    suffixes: Sequence[str] | None = None,
) -> dict[str, Any]:
    root = Path(local_root)
    if not root.is_dir():
        raise GarageSyncError(f"Folder lokal tidak ditemukan: {root}")
    allowed = {suffix.lower() for suffix in suffixes} if suffixes else None
    files = sorted(
        path
        for path in root.rglob("*")
        if path.is_file() and (allowed is None or path.suffix.lower() in allowed)
    )
    if not files:
        raise GarageSyncError(f"Tidak ada file untuk diunggah di {root}")
    normalized_prefix = prefix.strip("/")
    uploaded = 0
    skipped = 0
    bytes_total = 0
    bytes_uploaded = 0
    for path in files:
        relative = path.relative_to(root).as_posix()
        key = f"{normalized_prefix}/{relative}" if normalized_prefix else relative
        size = path.stat().st_size
        bytes_total += size
        if _remote_matches(store, key, path):
            skipped += 1
            continue
        _upload_file(store, key, path)
        uploaded += 1
        bytes_uploaded += size
    return {
        "local_root": str(root),
        "prefix": normalized_prefix,
        "files": len(files),
        "uploaded": uploaded,
        "skipped": skipped,
        "bytes_total": bytes_total,
        "bytes_uploaded": bytes_uploaded,
    }


def _read_json(path: Path) -> dict[str, Any] | None:
    if not path.is_file():
        return None
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return payload if isinstance(payload, dict) else None


def _mirror_is_current(
    local_state_path: Path,
    catalog_root: Path,
    selected: Sequence[str],
) -> bool:
    if not (catalog_root / "catalog.db").is_file() or not (catalog_root / "current.json").is_file():
        return False
    local_state = _read_json(local_state_path)
    mirror_state = _read_json(catalog_root / "publish_state.json")
    if not local_state or not mirror_state:
        return False
    local_tables = local_state.get("tables") or {}
    mirror_tables = mirror_state.get("tables") or {}
    for name in selected:
        local_checksum = (local_tables.get(name) or {}).get("parquet")
        mirror_checksum = (mirror_tables.get(name) or {}).get("parquet")
        if local_checksum is None or mirror_checksum is None:
            return False
        if local_checksum != mirror_checksum:
            return False
    return True


def _reset_catalog_root(catalog_root: Path) -> None:
    for name in (
        "catalog.db",
        "catalog.db-wal",
        "catalog.db-shm",
        "current.json",
        "publish_state.json",
    ):
        target = catalog_root / name
        if target.exists():
            target.unlink()
    warehouse = catalog_root / "warehouse"
    if warehouse.exists():
        shutil.rmtree(warehouse)


@contextmanager
def _env_override(name: str, value: str) -> Iterator[None]:
    previous = os.environ.get(name)
    os.environ[name] = value
    try:
        yield
    finally:
        if previous is None:
            os.environ.pop(name, None)
        else:
            os.environ[name] = previous


def publish_iceberg(
    store: BronzeStore,
    *,
    gold_root: str | Path = DEFAULT_PUBLISHED_ROOT,
    catalog_root: str | Path = DEFAULT_CATALOG_ROOT,
    warehouse: str = DEFAULT_WAREHOUSE,
    clean: bool = False,
    mode: str = "full",
    tables: Sequence[str] | None = None,
    partition_value: Any | None = None,
    run_id: str | None = None,
    source_state: str | Path | None = None,
) -> dict[str, Any]:
    bucket, prefix = s3_uri_parts(warehouse)
    if bucket != store.bucket:
        raise GarageSyncError(
            f"Bucket warehouse {bucket!r} berbeda dengan bucket store {store.bucket!r}"
        )
    catalog_path = Path(catalog_root)
    deleted_objects = 0
    if clean:
        deleted_objects = delete_prefix(store, prefix)
        _reset_catalog_root(catalog_path)

    selected = tuple(tables) if tables else tuple(gold_publish.TABLES)
    state_path = (
        Path(source_state)
        if source_state is not None
        else Path(gold_root).parent / "_iceberg" / "publish_state.json"
    )
    if mode in {"full", "upsert"} and _mirror_is_current(state_path, catalog_path, selected):
        return {
            "warehouse": warehouse,
            "catalog_root": str(catalog_path),
            "deleted_objects": deleted_objects,
            "mode": mode,
            "skipped": True,
            "reason": "mirror Garage sudah cocok dengan publish_state lokal",
            "garage": list_prefix_stats(store, prefix),
        }

    with _env_override("ICEBERG_WAREHOUSE", warehouse):
        catalog = gold_publish.load_catalog(catalog_path)
        # Upsert hanya aman jika seluruh tabel mirror sudah ada (strict parity
        # memeriksa semua tabel); jika belum, publish penuh agar katalog lengkap.
        if mode == "upsert" and not all(
            catalog.table_exists(f"{gold_publish.NAMESPACE}.{name}")
            for name in tuple(gold_publish.TABLES)
        ):
            mode = "full"
            tables = None
            partition_value = None
        connection = duckdb.connect()
        try:
            summaries = gold_publish.publish_all(
                catalog,
                connection,
                Path(gold_root),
                mode=mode,
                tables=tables,
                strict=True,
                run_id=run_id,
                iceberg_root=catalog_path,
                partition_value=partition_value,
            )
        finally:
            connection.close()

    current_path = catalog_path / "current.json"
    current = (
        json.loads(current_path.read_text(encoding="utf-8"))
        if current_path.is_file()
        else None
    )
    return {
        "warehouse": warehouse,
        "catalog_root": str(catalog_path),
        "deleted_objects": deleted_objects,
        "mode": mode,
        "tables": summaries,
        "current": current,
        "garage": list_prefix_stats(store, prefix),
    }


def verify_iceberg(
    store: BronzeStore,
    *,
    gold_root: str | Path = DEFAULT_PUBLISHED_ROOT,
    catalog_root: str | Path = DEFAULT_CATALOG_ROOT,
    warehouse: str = DEFAULT_WAREHOUSE,
    tables: Sequence[str] | None = None,
) -> dict[str, Any]:
    bucket, prefix = s3_uri_parts(warehouse)
    if bucket != store.bucket:
        raise GarageSyncError(
            f"Bucket warehouse {bucket!r} berbeda dengan bucket store {store.bucket!r}"
        )
    with _env_override("ICEBERG_WAREHOUSE", warehouse):
        catalog = gold_publish.load_catalog(Path(catalog_root))
        connection = duckdb.connect()
        try:
            checks = gold_publish.check_all(
                catalog,
                connection,
                Path(gold_root),
                tables,
            )
        finally:
            connection.close()
    return {
        "warehouse": warehouse,
        "checks": checks,
        "ok": all(bool(check.get("ok")) for check in checks),
        "garage": list_prefix_stats(store, prefix),
    }


def sync_gold(
    store: BronzeStore,
    *,
    published_root: str | Path = DEFAULT_PUBLISHED_ROOT,
    catalog_root: str | Path = DEFAULT_CATALOG_ROOT,
    warehouse: str = DEFAULT_WAREHOUSE,
    clean: bool = False,
    mode: str = "full",
    tables: Sequence[str] | None = None,
    partition_value: Any | None = None,
    run_id: str | None = None,
    source_state: str | Path | None = None,
    sync_parquet: bool = True,
) -> dict[str, Any]:
    iceberg = publish_iceberg(
        store,
        gold_root=published_root,
        catalog_root=catalog_root,
        warehouse=warehouse,
        clean=clean,
        mode=mode,
        tables=tables,
        partition_value=partition_value,
        run_id=run_id,
        source_state=source_state,
    )
    parquet = (
        sync_tree(store, published_root, GOLD_PUBLISHED_PREFIX)
        if sync_parquet
        else None
    )
    return {"iceberg": iceberg, "parquet": parquet}


def sync_ml_artifacts(
    store: BronzeStore,
    *,
    models_root: str | Path = DEFAULT_MODELS_ROOT,
    splits_root: str | Path = DEFAULT_SPLITS_ROOT,
    manifests_root: str | Path = DEFAULT_MANIFESTS_ROOT,
) -> dict[str, Any]:
    results: dict[str, Any] = {}
    for name, root, prefix in (
        ("models", models_root, GOLD_MODELS_PREFIX),
        ("splits", splits_root, GOLD_SPLITS_PREFIX),
        ("manifests", manifests_root, GOLD_MANIFESTS_PREFIX),
    ):
        path = Path(root)
        if path.is_dir() and any(item.is_file() for item in path.rglob("*")):
            results[name] = sync_tree(store, path, prefix)
    if not results:
        raise GarageSyncError("Tidak ada artefak ML yang ditemukan untuk disinkronkan")
    return results


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Sinkronkan Gold Iceberg/Parquet dan artefak ML ke Garage"
    )
    parser.add_argument(
        "action",
        choices=["all", "iceberg", "parquet", "ml", "verify"],
        help="aksi sinkronisasi",
    )
    parser.add_argument("--gold-root", default=str(DEFAULT_PUBLISHED_ROOT))
    parser.add_argument("--models-root", default=str(DEFAULT_MODELS_ROOT))
    parser.add_argument("--splits-root", default=str(DEFAULT_SPLITS_ROOT))
    parser.add_argument("--manifests-root", default=str(DEFAULT_MANIFESTS_ROOT))
    parser.add_argument("--catalog-root", default=str(DEFAULT_CATALOG_ROOT))
    parser.add_argument("--warehouse", default=DEFAULT_WAREHOUSE)
    parser.add_argument(
        "--clean",
        action="store_true",
        help="hapus prefix warehouse Garage + reset katalog mirror sebelum publish",
    )
    parser.add_argument("--run-id", default=None)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)
    store = build_store()
    if args.action == "iceberg":
        result: Any = publish_iceberg(
            store,
            gold_root=args.gold_root,
            catalog_root=args.catalog_root,
            warehouse=args.warehouse,
            clean=args.clean,
            run_id=args.run_id,
        )
    elif args.action == "parquet":
        result = sync_tree(store, args.gold_root, GOLD_PUBLISHED_PREFIX)
    elif args.action == "ml":
        result = sync_ml_artifacts(
            store,
            models_root=args.models_root,
            splits_root=args.splits_root,
            manifests_root=args.manifests_root,
        )
    elif args.action == "verify":
        result = verify_iceberg(
            store,
            gold_root=args.gold_root,
            catalog_root=args.catalog_root,
            warehouse=args.warehouse,
        )
        print(json.dumps(result, indent=2, ensure_ascii=False, default=str))
        return 0 if result["ok"] else 1
    else:
        result = sync_gold(
            store,
            published_root=args.gold_root,
            catalog_root=args.catalog_root,
            warehouse=args.warehouse,
            clean=args.clean,
            run_id=args.run_id,
        )
        result["ml"] = sync_ml_artifacts(
            store,
            models_root=args.models_root,
            splits_root=args.splits_root,
            manifests_root=args.manifests_root,
        )
    print(json.dumps(result, indent=2, ensure_ascii=False, default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
