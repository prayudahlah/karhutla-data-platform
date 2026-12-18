from __future__ import annotations

import os
import uuid
from pathlib import Path

import pyarrow as pa
import pytest

from batch.gold.publish import NAMESPACE, load_catalog

pytestmark = pytest.mark.integration


def _require_garage() -> None:
    warehouse = os.environ.get("ICEBERG_WAREHOUSE", "")
    if not warehouse.startswith("s3://"):
        pytest.skip("ICEBERG_WAREHOUSE bukan s3://; Garage test dilewati")
    access_key = os.environ.get("GARAGE_ACCESS_KEY_ID") or os.environ.get(
        "GARAGE_ACCESS_KEY"
    )
    secret_key = os.environ.get("GARAGE_SECRET_ACCESS_KEY") or os.environ.get(
        "GARAGE_SECRET_KEY"
    )
    if not access_key or not secret_key:
        pytest.skip("Kredensial Garage tidak diisi")


def _delete_s3_prefix(warehouse: str, table_name: str) -> None:
    """Hapus objek data test di S3 agar integration test tidak meninggalkan sampah."""
    import boto3
    from botocore.config import Config

    rest = warehouse[5:] if warehouse.startswith("s3://") else warehouse
    bucket, _, base_prefix = rest.partition("/")
    prefix = f"{base_prefix.strip('/')}/{NAMESPACE}/{table_name}/".lstrip("/")
    client = boto3.client(
        "s3",
        endpoint_url=os.environ.get("GARAGE_ENDPOINT", "http://127.0.0.1:3900"),
        aws_access_key_id=os.environ.get("GARAGE_ACCESS_KEY_ID")
        or os.environ.get("GARAGE_ACCESS_KEY", ""),
        aws_secret_access_key=os.environ.get("GARAGE_SECRET_ACCESS_KEY")
        or os.environ.get("GARAGE_SECRET_KEY", ""),
        region_name=os.environ.get("GARAGE_REGION", "garage"),
        config=Config(s3={"addressing_style": "path"}, signature_version="s3v4"),
    )
    paginator = client.get_paginator("list_objects_v2")
    keys = [
        item["Key"]
        for page in paginator.paginate(Bucket=bucket, Prefix=prefix)
        for item in page.get("Contents", [])
    ]
    for start in range(0, len(keys), 1000):
        chunk = keys[start : start + 1000]
        client.delete_objects(
            Bucket=bucket,
            Delete={"Objects": [{"Key": key} for key in chunk], "Quiet": True},
        )


def test_iceberg_append_scan_on_garage(tmp_path: Path, monkeypatch) -> None:
    if (
        not os.environ.get("ICEBERG_WAREHOUSE")
        and os.environ.get("GARAGE_ENDPOINT")
    ):
        monkeypatch.setenv("ICEBERG_WAREHOUSE", "s3://lakehouse/gold/iceberg")
    _require_garage()
    catalog = load_catalog(tmp_path)
    table_name = f"garage_test_{uuid.uuid4().hex[:8]}"
    identifier = f"{NAMESPACE}.{table_name}"
    source = pa.table(
        {
            "id": pa.array([1, 2], type=pa.int64()),
            "label": pa.array(["a", "b"]),
        }
    )
    try:
        table = catalog.create_table(identifier, schema=source.schema)
        table.append(source.cast(table.schema().as_arrow()))

        assert table.scan().to_arrow().num_rows == 2
        assert len(table.metadata.snapshots) == 1
    finally:
        if catalog.table_exists(identifier):
            catalog.drop_table(identifier)
        _delete_s3_prefix(os.environ.get("ICEBERG_WAREHOUSE", ""), table_name)
