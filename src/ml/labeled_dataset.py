"""Strict loader for Gold ``hotspot_cell_day_labeled``.

Jalur ini sengaja terpisah dari loader legacy ``ml.dataset.load_cell_day``.
Legacy loader tetap dipakai oleh Feast/feature publishing; modul ini hanya
dipakai oleh jalur training Gold agar baris incomplete tidak masuk target.
"""

from __future__ import annotations

import hashlib
from pathlib import Path

import pandas as pd

from ml.dataset import DatasetError, read_parquet_dataset

LABELED_REQUIRED_COLUMNS = (
    "cell_id",
    "date",
    "label",
    "label_status",
    "label_complete",
    "label_reason",
    "label_rule_version",
    "fingerprint",
    "n_hotspot",
    "center_lat",
    "center_lon",
)

LABEL_STATUS_VALUES = frozenset({"positive", "negative", "incomplete"})
EXPECTED_LABEL_RULE_VERSION = "phase01-temporal-label-v1"
FINGERPRINT_FIELDS = (
    "cell_id",
    "date",
    "label",
    "label_status",
    "label_complete",
    "label_reason",
)


def _missing_columns(frame: pd.DataFrame) -> list[str]:
    return [column for column in LABELED_REQUIRED_COLUMNS if column not in frame.columns]


def _fingerprint_values(row: object) -> str:
    """Serialisasi enam field sesuai fingerprint Gold labeled."""
    values = [
        str(row.cell_id),
        pd.Timestamp(row.date).date().isoformat(),
        "" if pd.isna(row.label) else str(int(row.label)),
        str(row.label_status),
        "true" if bool(row.label_complete) else "false",
        str(row.label_reason),
    ]
    return "|".join("<NULL>" if value == "" else value for value in values)


def labeled_cell_fingerprint(frame: pd.DataFrame) -> pd.Series:
    """Fingerprint per baris dengan enam field Gold labeled."""
    missing = [column for column in FINGERPRINT_FIELDS if column not in frame.columns]
    if missing:
        raise DatasetError(f"Gold labeled kehilangan kolom fingerprint: {', '.join(missing)}")
    return frame.apply(
        lambda row: hashlib.sha256(_fingerprint_values(row).encode("utf-8")).hexdigest(),
        axis=1,
    )


def labeled_label_fingerprint(frame: pd.DataFrame) -> str:
    """Hash deterministik dari kumpulan per-row fingerprint Gold labeled.

    Per-row fingerprint yang dipakai adalah kolom ``fingerprint`` source Gold,
    bukan serialisasi ulang field. Baris diurutkan berdasarkan ``cell_id`` dan
    ``date``, lalu nilai fingerprint digabung dengan newline.
    """
    required = ("cell_id", "date", "fingerprint")
    missing = [column for column in required if column not in frame.columns]
    if missing:
        raise DatasetError(
            f"Gold labeled kehilangan kolom fingerprint agregat: {', '.join(missing)}"
        )
    ordered = frame.sort_values(["cell_id", "date"], kind="stable")
    values = ordered["fingerprint"].astype("string")
    if values.isna().any():
        raise DatasetError("Gold labeled memiliki fingerprint kosong")
    return hashlib.sha256("\n".join(values.tolist()).encode("utf-8")).hexdigest()


def _validate_label_contract(frame: pd.DataFrame) -> None:
    status = frame["label_status"].astype("string")
    if status.isna().any():
        raise DatasetError("Gold labeled memiliki label_status kosong")
    unknown = ~status.isin(LABEL_STATUS_VALUES)
    if unknown.any():
        values = sorted(status[unknown].dropna().unique().tolist())
        raise DatasetError(f"Gold labeled memiliki label_status tidak dikenal: {values}")

    complete = frame["label_complete"]
    if complete.isna().any():
        raise DatasetError("Gold labeled memiliki label_complete kosong")
    complete = complete.astype(bool)

    label = frame["label"]
    if (label.notna() & ~label.isin([0, 1])).any():
        raise DatasetError("Gold labeled memiliki label selain 0/1")

    null_label = label.isna()
    is_one = label.eq(1).fillna(False).astype(bool)
    is_zero = label.eq(0).fillna(False).astype(bool)
    positive = status.eq("positive").fillna(False).astype(bool)
    negative = status.eq("negative").fillna(False).astype(bool)
    incomplete = status.eq("incomplete").fillna(False).astype(bool)

    invalid = (
        (positive & (~is_one | ~complete))
        | (negative & (~is_zero | ~complete))
        | (incomplete & (~null_label | complete))
        | (complete & ~(positive | negative))
        | (~complete & ~incomplete)
    )
    if invalid.any():
        raise DatasetError(
            "Gold labeled memiliki "
            f"{int(invalid.sum())} kombinasi label/status/complete tidak konsisten"
        )


def load_labeled_cell_day(
    root: str | Path,
    *,
    require_complete: bool = True,
) -> pd.DataFrame:
    """Muat dan validasi Gold labeled.

    ``require_complete=True`` mengembalikan hanya positive/negative yang valid
    untuk training. ``require_complete=False`` mempertahankan baris incomplete
    untuk audit, dengan label tetap nullable.
    """
    frame = read_parquet_dataset(root)
    missing = _missing_columns(frame)
    if missing:
        raise DatasetError(
            "Gold labeled kehilangan kolom: " + ", ".join(missing)
        )

    if frame.duplicated(subset=["cell_id", "date"]).any():
        raise DatasetError("Gold labeled memiliki duplicate cell_id + date")

    rows_total = len(frame)
    frame = frame.copy()
    frame["date"] = pd.to_datetime(frame["date"], errors="coerce").dt.normalize()
    if frame["date"].isna().any():
        raise DatasetError("Gold labeled memiliki date yang tidak valid")

    frame["label"] = pd.to_numeric(frame["label"], errors="coerce")
    frame["label_status"] = frame["label_status"].astype("string")
    frame["label_complete"] = frame["label_complete"].astype("boolean")
    frame["label_reason"] = frame["label_reason"].astype("string")

    _validate_label_contract(frame)

    versions = frame["label_rule_version"].dropna().astype("string").unique().tolist()
    if versions != [EXPECTED_LABEL_RULE_VERSION]:
        raise DatasetError(
            "Gold labeled harus memiliki tepat satu label_rule_version "
            f"{EXPECTED_LABEL_RULE_VERSION!r}; ditemukan {versions!r}"
        )

    if frame["fingerprint"].isna().any():
        raise DatasetError("Gold labeled memiliki fingerprint kosong")
    recomputed = labeled_cell_fingerprint(frame)
    mismatch = recomputed.ne(frame["fingerprint"].astype("string"))
    if mismatch.any():
        raise DatasetError(f"Gold labeled memiliki {int(mismatch.sum())} fingerprint tidak cocok")

    frame["n_hotspot"] = pd.to_numeric(frame["n_hotspot"], errors="coerce")
    if frame["n_hotspot"].isna().any() or (frame["n_hotspot"] < 1).any():
        raise DatasetError("Gold labeled memiliki n_hotspot tidak valid")

    source_fingerprint = labeled_label_fingerprint(frame)
    complete_frame = frame.loc[frame["label_complete"].astype(bool)].copy()
    if complete_frame.empty:
        raise DatasetError("Gold labeled tidak memiliki baris complete")
    training_fingerprint = labeled_label_fingerprint(complete_frame)
    rows_complete = len(complete_frame)
    rows_positive = int(complete_frame["label"].eq(1).fillna(False).sum())
    rows_negative = int(complete_frame["label"].eq(0).fillna(False).sum())

    if require_complete:
        frame = complete_frame

    frame["label_complete"] = frame["label_complete"].astype(bool)
    frame["label"] = frame["label"].astype("Int8")
    frame.attrs["source_label_fingerprint"] = source_fingerprint
    frame.attrs["training_label_fingerprint"] = training_fingerprint
    frame.attrs["rows_total"] = rows_total
    frame.attrs["rows_complete"] = rows_complete
    frame.attrs["rows_excluded_incomplete"] = rows_total - rows_complete
    frame.attrs["rows_positive"] = rows_positive
    frame.attrs["rows_negative"] = rows_negative
    return frame.reset_index(drop=True)


def label_rule_version(frame: pd.DataFrame) -> str:
    """Ambil satu label_rule_version tervalidasi dari Gold labeled."""
    versions = frame["label_rule_version"].dropna().astype("string").unique().tolist()
    if versions != [EXPECTED_LABEL_RULE_VERSION]:
        raise DatasetError(f"label_rule_version tidak konsisten: {versions!r}")
    return versions[0]
