"""Backup dan restore objek bucket Garage.

Contoh:
    python scripts/backup_garage.py backup --prefix gold/published/cell_daily
    python scripts/backup_garage.py restore --backup backups/<stamp>/garage \
        --bucket lakehouse-restore --prefix restore-test/
"""

from __future__ import annotations

import argparse
import json
import os
from datetime import UTC, datetime
from pathlib import Path

import boto3
from botocore.client import Config
from botocore.exceptions import ClientError

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUT = ROOT / "backups"


def _load_env() -> None:
    try:
        from dotenv import load_dotenv
    except ImportError:
        return
    load_dotenv(ROOT / ".env")


def _client():
    _load_env()
    return boto3.client(
        "s3",
        endpoint_url=os.environ.get("GARAGE_ENDPOINT", "http://127.0.0.1:3900"),
        aws_access_key_id=os.environ.get("GARAGE_ACCESS_KEY_ID", ""),
        aws_secret_access_key=os.environ.get("GARAGE_SECRET_ACCESS_KEY", ""),
        region_name=os.environ.get("GARAGE_REGION", "garage"),
        config=Config(
            s3={"addressing_style": "path"},
            signature_version="s3v4",
        ),
    )


def _bucket() -> str:
    return os.environ.get("GARAGE_BUCKET", "lakehouse")


def _list_objects(client, bucket: str, prefix: str, limit: int | None = None):
    paginator = client.get_paginator("list_objects_v2")
    count = 0
    for page in paginator.paginate(Bucket=bucket, Prefix=prefix):
        for obj in page.get("Contents", []):
            yield obj
            count += 1
            if limit is not None and count >= limit:
                return


def backup_objects(
    destination: Path,
    *,
    bucket: str | None = None,
    prefix: str = "",
    max_objects: int | None = None,
) -> dict:
    """Salin objek bucket ke folder tujuan dan tulis manifest."""
    client = _client()
    resolved_bucket = bucket or _bucket()
    destination.mkdir(parents=True, exist_ok=True)
    objects = []
    total_bytes = 0
    for obj in _list_objects(client, resolved_bucket, prefix, max_objects):
        key = obj["Key"]
        target = destination / key
        target.parent.mkdir(parents=True, exist_ok=True)
        client.download_file(resolved_bucket, key, str(target))
        size = int(obj.get("Size", 0))
        total_bytes += size
        objects.append(
            {
                "key": key,
                "bytes": size,
                "etag": obj.get("ETag"),
                "sha256": _sha256_file(target),
            }
        )
        print(f"downloaded {key} ({size} bytes)")

    manifest = {
        "created_at": datetime.now(UTC).isoformat(),
        "bucket": resolved_bucket,
        "prefix": prefix,
        "objects": len(objects),
        "bytes": total_bytes,
        "destination": str(destination),
        "items": objects,
    }
    (destination / "manifest.json").write_text(
        json.dumps(manifest, indent=2),
        encoding="utf-8",
    )
    return manifest


def _sha256_file(path: Path) -> str:
    import hashlib

    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def backup(args: argparse.Namespace) -> int:
    destination = args.out / datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ") / "garage"
    manifest = backup_objects(
        destination,
        bucket=args.bucket,
        prefix=args.prefix,
        max_objects=args.max_objects,
    )
    print(json.dumps({k: v for k, v in manifest.items() if k != "items"}, indent=2))
    return 0


def _ensure_bucket(client, bucket: str) -> None:
    try:
        client.head_bucket(Bucket=bucket)
    except ClientError as exc:
        code = str(exc.response.get("Error", {}).get("Code", ""))
        if code not in {"404", "NoSuchBucket", "NotFound"}:
            raise
        client.create_bucket(Bucket=bucket)


def restore(args: argparse.Namespace) -> int:
    source = args.backup
    if not source.is_dir():
        raise SystemExit(f"Folder backup tidak ditemukan: {source}")
    client = _client()
    bucket = args.bucket
    _ensure_bucket(client, bucket)
    manifest_path = source / "manifest.json"
    manifest = (
        json.loads(manifest_path.read_text(encoding="utf-8"))
        if manifest_path.exists()
        else {}
    )
    items = manifest.get("items", [])
    if not items:
        items = [
            {"key": str(path.relative_to(source)).replace("\\", "/"), "bytes": path.stat().st_size}
            for path in source.rglob("*")
            if path.is_file() and path.name != "manifest.json"
        ]

    restored = 0
    total_bytes = 0
    for item in items:
        source_path = source / item["key"]
        if not source_path.is_file():
            raise SystemExit(f"File backup hilang: {source_path}")
        target_key = f"{args.prefix.rstrip('/')}/{item['key']}" if args.prefix else item["key"]
        client.upload_file(str(source_path), bucket, target_key)
        restored += 1
        total_bytes += int(item.get("bytes", 0))
        print(f"uploaded {target_key}")

    print(
        json.dumps(
            {
                "bucket": bucket,
                "prefix": args.prefix,
                "objects": restored,
                "bytes": total_bytes,
                "status": "ok",
            },
            indent=2,
        )
    )
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Backup/restore objek Garage")
    sub = parser.add_subparsers(dest="command", required=True)

    p_backup = sub.add_parser("backup")
    p_backup.add_argument("--out", type=Path, default=DEFAULT_OUT)
    p_backup.add_argument("--bucket", default=None)
    p_backup.add_argument("--prefix", default="", help="Kosong berarti seluruh bucket.")
    p_backup.add_argument("--max-objects", type=int, default=None)
    p_backup.set_defaults(func=backup)

    p_restore = sub.add_parser("restore")
    p_restore.add_argument("--backup", type=Path, required=True)
    p_restore.add_argument("--bucket", default="lakehouse-restore")
    p_restore.add_argument("--prefix", default="restore-test/")
    p_restore.set_defaults(func=restore)

    args = parser.parse_args()
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
