"""Inference same-day untuk model risiko hotspot per sel 0,25 derajat.

Modul ini memuat model yang sudah dilatih, membangun fitur dari tabel fitur
Gold, memberi skor, lalu menulis tabel ``risk_prediction_daily``.

Model yang dipakai saat ini adalah model same-day (D+0): fitur dan label
berasal dari tanggal yang sama. Skrip ini tidak membuat ramalan D+1/D+2.
"""

from __future__ import annotations

import argparse
import json
import logging
import shutil
import subprocess
import sys
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any
from uuid import uuid4

import joblib
import numpy as np
import pandas as pd

from ml.config import MLSettings

LOGGER = logging.getLogger("ml.predict")

DEFAULT_OUTPUT_ROOT = Path("data/gold/published/risk_prediction_daily")
DEFAULT_MODEL_NAME = "lgbm-temporal-29"
LABEL_COLUMNS = (
    "label",
    "label_risk",
    "label_hotspot_count",
    "label_window_end",
    "label_complete",
    "tier",
    "burn_date",
    "gap_days",
)


class InferenceError(RuntimeError):
    """Input atau artefak model tidak siap untuk inference."""


@dataclass(frozen=True)
class ModelBundle:
    """Model beserta metadata yang dibutuhkan saat inference."""

    model: Any
    feature_columns: tuple[str, ...]
    categorical_columns: tuple[str, ...]
    categorical_levels: dict[str, tuple[str, ...]]
    threshold_high: float
    threshold_medium: float
    model_version: str
    prediction_horizon_days: int
    feature_source: str
    model_status: str


def _read_json(path: Path) -> dict[str, Any]:
    try:
        payload = json.loads(path.read_text(encoding="utf-8-sig"))
    except OSError as exc:
        raise InferenceError(f"Tidak bisa membaca {path}: {exc}") from exc
    except json.JSONDecodeError as exc:
        raise InferenceError(f"JSON tidak valid di {path}: {exc}") from exc
    if not isinstance(payload, dict):
        raise InferenceError(f"Isi {path} bukan objek JSON")
    return payload


def _read_json_if_exists(path: Path) -> dict[str, Any]:
    if not path.is_file():
        return {}
    return _read_json(path)


def _available_dates(root: Path) -> list[date]:
    dates: list[date] = []
    if not root.is_dir():
        return dates
    for child in root.glob("date=*"):
        raw = child.name.split("=", 1)[-1]
        try:
            dates.append(date.fromisoformat(raw))
        except ValueError:
            continue
    return sorted(dates)


def latest_feature_date(settings: MLSettings) -> date:
    """Tanggal terakhir yang punya partisi fitur sel."""
    dates = _available_dates(settings.feature_cell_root)
    if not dates:
        raise InferenceError(
            f"Tidak ada partisi fitur di {settings.feature_cell_root}. "
            "Jalankan `task ml-features` dulu."
        )
    return dates[-1]


def resolve_model_dir(
    model_dir: Path | None,
    run_id: str | None,
    settings: MLSettings,
    model_name: str = DEFAULT_MODEL_NAME,
) -> Path:
    """Tentukan direktori model dari --model-dir atau --run-id."""
    if model_dir is not None:
        return Path(model_dir)
    if run_id:
        return settings.temporal_model_root / run_id / model_name
    raise InferenceError("Isi --model-dir atau --run-id")


def load_model_bundle(model_dir: Path) -> ModelBundle:
    """Muat model, daftar fitur, level kategori, dan threshold."""
    if not model_dir.is_dir():
        raise InferenceError(f"Direktori model tidak ditemukan: {model_dir}")

    model_path = model_dir / "model.joblib"
    metrics_path = model_dir / "metrics.json"
    threshold_path = model_dir / "threshold.json"
    inference_path = model_dir / "inference.json"

    if not model_path.is_file():
        raise InferenceError(f"Artefak model tidak ditemukan: {model_path}")
    if not metrics_path.is_file():
        raise InferenceError(f"metrics.json tidak ditemukan: {metrics_path}")

    try:
        model = joblib.load(model_path)
    except Exception as exc:  # noqa: BLE001 - pesan asli model perlu diteruskan
        raise InferenceError(f"Gagal memuat {model_path}: {exc}") from exc

    metrics = _read_json(metrics_path)
    threshold = _read_json_if_exists(threshold_path)
    inference = _read_json_if_exists(inference_path)

    model_features = tuple(getattr(model, "feature_name_", ()) or ())
    raw_features = metrics.get("feature_columns") or model_features
    if not raw_features:
        raise InferenceError(
            "Daftar fitur tidak ditemukan di metrics.json maupun model.feature_name_"
        )
    feature_columns = tuple(str(column) for column in raw_features)
    if model_features and tuple(feature_columns) != model_features:
        raise InferenceError(
            "feature_columns di metrics.json tidak sama dengan fitur model: "
            f"{feature_columns} vs {model_features}"
        )

    categorical_columns = tuple(
        str(column)
        for column in inference.get("categorical_columns", ("province",))
        if str(column) in feature_columns
    )
    pandas_categorical = getattr(getattr(model, "booster_", None), "pandas_categorical", None)
    categorical_levels: dict[str, tuple[str, ...]] = {}
    if categorical_columns:
        if not pandas_categorical:
            raise InferenceError(
                "Model punya kolom kategorikal tetapi tidak menyimpan level kategori. "
                "Tambahkan categorical_levels ke inference.json."
            )
        if len(pandas_categorical) == len(categorical_columns):
            pairs = zip(categorical_columns, pandas_categorical, strict=True)
            categorical_levels = {
                column: tuple(str(level) for level in levels) for column, levels in pairs
            }
        elif len(categorical_columns) == 1 and len(pandas_categorical) == 1:
            categorical_levels[categorical_columns[0]] = tuple(
                str(level) for level in pandas_categorical[0]
            )
        else:
            raise InferenceError(
                "Jumlah level kategori tidak cocok dengan categorical_columns: "
                f"{len(pandas_categorical)} vs {len(categorical_columns)}"
            )

    threshold_high = float(inference.get("threshold_high", threshold.get("selected", 0.5)))
    threshold_medium = float(inference.get("threshold_medium", threshold_high * 0.6))
    if not 0.0 <= threshold_medium <= threshold_high <= 1.0:
        raise InferenceError(
            "Threshold tidak valid: "
            f"medium={threshold_medium}, high={threshold_high}"
        )

    model_version = str(
        inference.get("model_version")
        or f"{model_dir.parent.name}/{model_dir.name}"
    )
    prediction_horizon_days = int(inference.get("prediction_horizon_days", 0))
    if prediction_horizon_days < 0:
        raise InferenceError("prediction_horizon_days tidak boleh negatif")

    return ModelBundle(
        model=model,
        feature_columns=feature_columns,
        categorical_columns=categorical_columns,
        categorical_levels=categorical_levels,
        threshold_high=threshold_high,
        threshold_medium=threshold_medium,
        model_version=model_version,
        prediction_horizon_days=prediction_horizon_days,
        feature_source=str(inference.get("feature_source", "gold_features")),
        model_status=str(inference.get("model_status", "candidate")),
    )


def _read_partition(root: Path, prediction_date: date, label: str) -> pd.DataFrame:
    partition = root / f"date={prediction_date.isoformat()}"
    if not partition.is_dir():
        available = _available_dates(root)
        rentang = (
            f"{available[0].isoformat()} s.d. {available[-1].isoformat()}"
            if available
            else "tidak ada"
        )
        raise InferenceError(
            f"Partisi {label} untuk {prediction_date.isoformat()} tidak ada di {partition}. "
            f"Rentang tersedia: {rentang}."
        )
    try:
        frame = pd.read_parquet(partition)
    except Exception as exc:  # noqa: BLE001 - pesan asli parquet perlu diteruskan
        raise InferenceError(f"Gagal membaca {partition}: {exc}") from exc
    if frame.empty:
        raise InferenceError(f"Partisi {label} kosong: {partition}")
    if "date" not in frame.columns:
        # Partisi Hive menyimpan tanggal di nama folder, bukan di isi parquet.
        frame = frame.assign(date=pd.Timestamp(prediction_date))
    return frame


def _normalise_date_column(frame: pd.DataFrame) -> pd.DataFrame:
    if "date" not in frame.columns:
        return frame
    result = frame.copy()
    result["date"] = pd.to_datetime(result["date"], errors="coerce")
    if result["date"].isna().any():
        raise InferenceError("Ada nilai date yang tidak valid di tabel fitur")
    return result


def load_same_day_features(
    prediction_date: date,
    settings: MLSettings,
    *,
    allow_missing_context: bool = False,
) -> pd.DataFrame:
    """Gabungkan fitur sel dan konteks provinsi untuk satu tanggal."""
    cell = _read_partition(settings.feature_cell_root, prediction_date, "fitur sel")
    context = _read_partition(
        settings.feature_province_root,
        prediction_date,
        "konteks provinsi",
    )

    for name, frame in (("fitur sel", cell), ("konteks provinsi", context)):
        for column in ("province", "date"):
            if column not in frame.columns:
                raise InferenceError(f"Kolom {column} tidak ada di {name}")
        frame["province"] = frame["province"].astype("string").str.strip()

    cell = _normalise_date_column(cell)
    context = _normalise_date_column(context)
    cell = cell.loc[cell["date"].dt.date == prediction_date].copy()
    context = context.loc[context["date"].dt.date == prediction_date].copy()

    if cell.empty:
        raise InferenceError(
            f"Fitur sel untuk {prediction_date.isoformat()} kosong setelah filter"
        )
    if context.empty:
        raise InferenceError(
            f"Konteks provinsi untuk {prediction_date.isoformat()} kosong. "
            "Jalankan `task ml-features` dulu."
        )
    if context.duplicated(subset=["province", "date"]).any():
        raise InferenceError(
            "Konteks provinsi punya duplikat province/date; periksa ml_feature_province_day"
        )

    try:
        merged = cell.merge(
            context.drop(columns=["date"]),
            on="province",
            how="left",
            validate="many_to_one",
            indicator=True,
        )
    except pd.errors.MergeError as exc:
        raise InferenceError(f"Gagal join fitur sel dan konteks: {exc}") from exc

    missing_context = int((merged["_merge"] != "both").sum())
    if missing_context:
        missing_provinces = sorted(
            merged.loc[merged["_merge"] != "both", "province"].dropna().unique()
        )
        message = (
            f"{missing_context} baris tidak punya konteks provinsi: "
            f"{', '.join(missing_provinces[:5])}"
        )
        if not allow_missing_context:
            raise InferenceError(message + ". Jalankan `task ml-features` dulu.")
        LOGGER.warning(message)
    merged = merged.drop(columns=["_merge"])

    drop_columns = [column for column in LABEL_COLUMNS if column in merged.columns]
    if drop_columns:
        merged = merged.drop(columns=drop_columns)
    return merged.reset_index(drop=True)


def load_cell_daily_features(
    prediction_date: date,
    settings: MLSettings,
) -> pd.DataFrame:
    """Muat fitur ``cell_daily`` untuk model risiko D-D+2."""
    root = settings.gold_root / "published" / "cell_daily"
    frame = _read_partition(root, prediction_date, "cell_daily")
    frame = _normalise_date_column(frame)
    frame = frame.loc[frame["date"].dt.date == prediction_date].copy()
    if frame.empty:
        raise InferenceError(
            f"cell_daily untuk {prediction_date.isoformat()} kosong setelah filter"
        )
    day = frame["date"].dt.dayofyear
    frame["doy_sin"] = np.sin(2 * np.pi * day / 365.25)
    frame["doy_cos"] = np.cos(2 * np.pi * day / 365.25)
    frame["month"] = frame["date"].dt.month.astype("int8")
    frame["center_lat"] = pd.to_numeric(frame["cell_lat"], errors="coerce")
    frame["center_lon"] = pd.to_numeric(frame["cell_lon"], errors="coerce")
    drop_columns = [column for column in LABEL_COLUMNS if column in frame.columns]
    if drop_columns:
        frame = frame.drop(columns=drop_columns)
    return frame.reset_index(drop=True)


def align_features(
    frame: pd.DataFrame,
    bundle: ModelBundle,
    *,
    allow_unknown_category: bool = False,
) -> pd.DataFrame:
    """Susun fitur sesuai urutan dan tipe yang dipakai model."""
    missing = [column for column in bundle.feature_columns if column not in frame.columns]
    if missing:
        raise InferenceError(
            "Fitur berikut tidak ada di tabel Gold: " + ", ".join(missing)
        )

    aligned = frame.copy()
    for column in bundle.feature_columns:
        if column in bundle.categorical_columns:
            values = aligned[column].astype("string")
            levels = bundle.categorical_levels.get(column)
            if levels:
                unknown = values.notna() & ~values.isin(levels)
                if bool(unknown.any()) and not allow_unknown_category:
                    contoh = sorted(values.loc[unknown].dropna().unique())[:5]
                    raise InferenceError(
                        f"Nilai {column} tidak dikenal model: {contoh}. "
                        "Periksa data atau pakai --allow-unknown-category."
                    )
                aligned[column] = pd.Categorical(values, categories=list(levels))
            else:
                aligned[column] = values.astype("category")
        else:
            aligned[column] = pd.to_numeric(aligned[column], errors="coerce").astype(
                "float64"
            )
    return aligned.loc[:, list(bundle.feature_columns)]


def score_frame(features: pd.DataFrame, bundle: ModelBundle) -> np.ndarray:
    """Kembalikan probabilitas kelas positif."""
    try:
        probabilities = bundle.model.predict_proba(features)
    except Exception as exc:  # noqa: BLE001 - pesan model perlu diteruskan
        raise InferenceError(f"Model gagal memberi skor: {exc}") from exc
    scores = np.asarray(probabilities, dtype="float64")
    if scores.ndim != 2 or scores.shape[1] < 2:
        raise InferenceError(
            f"predict_proba mengembalikan bentuk tidak terduga: {scores.shape}"
        )
    positive = scores[:, 1]
    if len(positive) != len(features):
        raise InferenceError(
            f"Jumlah skor ({len(positive)}) tidak sama dengan jumlah baris ({len(features)})"
        )
    if not np.isfinite(positive).all():
        raise InferenceError("Ada skor yang bukan angka finite")
    if ((positive < 0.0) | (positive > 1.0)).any():
        raise InferenceError("Ada skor di luar rentang 0..1")
    return positive


def assign_tiers(scores: np.ndarray, bundle: ModelBundle) -> np.ndarray:
    """Petakan skor ke rendah/sedang/tinggi."""
    return np.where(
        scores >= bundle.threshold_high,
        "tinggi",
        np.where(scores >= bundle.threshold_medium, "sedang", "rendah"),
    )


def build_output(
    frame: pd.DataFrame,
    scores: np.ndarray,
    bundle: ModelBundle,
    prediction_date: date,
    *,
    statuses: np.ndarray | Sequence[str] | None = None,
) -> pd.DataFrame:
    """Bentuk tabel risk_prediction_daily.

    Baris yang gagal dinilai tetap ditulis dengan ``status='error'`` dan
    ``risk_score``/``risk_tier`` kosong supaya kegagalan per baris tidak
    menggagalkan seluruh run inference.
    """
    required = ("cell_id", "province", "center_lat", "center_lon")
    missing = [column for column in required if column not in frame.columns]
    if missing:
        raise InferenceError(
            "Kolom identitas tidak lengkap: " + ", ".join(missing)
        )
    if len(frame) != len(scores):
        raise InferenceError(
            f"Jumlah baris ({len(frame)}) tidak sama dengan jumlah skor ({len(scores)})"
        )
    if statuses is None:
        status_array = np.full(len(frame), "success", dtype=object)
    else:
        status_array = np.asarray(statuses, dtype=object)
        if len(status_array) != len(frame):
            raise InferenceError(
                f"Jumlah status ({len(status_array)}) tidak sama dengan jumlah baris ({len(frame)})"
            )

    scores_array = np.asarray(scores, dtype="float64")
    success = status_array == "success"
    risk_tier = np.full(len(frame), "error", dtype=object)
    if success.any():
        risk_tier[success] = assign_tiers(scores_array[success], bundle)
    risk_score = pd.Series(scores_array, dtype="float64")
    risk_score[~success] = np.nan

    target_date = prediction_date + timedelta(days=bundle.prediction_horizon_days)
    predicted_at = pd.Timestamp(datetime.now(UTC).replace(tzinfo=None))
    cell_ids = frame["cell_id"].astype("string")
    output = pd.DataFrame(
        {
            "date": pd.Timestamp(prediction_date),
            "target_date": pd.Timestamp(target_date),
            "horizon_days": np.int16(bundle.prediction_horizon_days),
            "cell_id": cell_ids,
            "input_record_id": cell_ids.astype(str)
            + "|"
            + prediction_date.isoformat(),
            "province": frame["province"].astype("string"),
            "cell_lat": pd.to_numeric(frame["center_lat"], errors="coerce"),
            "cell_lon": pd.to_numeric(frame["center_lon"], errors="coerce"),
            "risk_score": risk_score,
            "risk_tier": risk_tier,
            "model_version": bundle.model_version,
            "predicted_at": predicted_at,
            "status": status_array,
        }
    )
    output["date"] = output["date"].dt.date
    output["target_date"] = output["target_date"].dt.date
    return output.loc[
        :,
        [
            "date",
            "target_date",
            "horizon_days",
            "cell_id",
            "input_record_id",
            "province",
            "cell_lat",
            "cell_lon",
            "risk_score",
            "risk_tier",
            "model_version",
            "predicted_at",
            "status",
        ],
    ]


def _git_commit() -> str | None:
    try:
        return subprocess.check_output(
            ["git", "rev-parse", "HEAD"],
            cwd=Path(__file__).resolve().parents[2],
            text=True,
            stderr=subprocess.DEVNULL,
        ).strip()
    except (OSError, subprocess.CalledProcessError):
        return None


def _score_summary(scores: pd.Series) -> dict[str, float | None]:
    values = pd.to_numeric(scores, errors="coerce").dropna()
    if values.empty:
        return {"min": None, "p50": None, "p90": None, "max": None, "mean": None}
    return {
        "min": float(values.min()),
        "p50": float(values.quantile(0.5)),
        "p90": float(values.quantile(0.9)),
        "max": float(values.max()),
        "mean": float(values.mean()),
    }


def write_predictions(
    output: pd.DataFrame,
    *,
    root: Path,
    prediction_date: date,
    bundle: ModelBundle,
) -> dict[str, Any]:
    """Tulis partisi prediksi dan manifest secara atomik."""
    if output.empty:
        raise InferenceError("Tidak ada baris prediksi untuk ditulis")
    if output["cell_id"].duplicated().any():
        raise InferenceError("cell_id duplikat dalam satu tanggal prediksi")

    root.mkdir(parents=True, exist_ok=True)
    partition = root / f"date={prediction_date.isoformat()}"
    existing = None
    if partition.is_dir():
        parquet_files = list(partition.glob("*.parquet"))
        if parquet_files:
            existing = pd.read_parquet(partition)
            same_date = pd.to_datetime(existing["date"]).dt.date == prediction_date
            same_horizon = (
                pd.to_numeric(existing["horizon_days"], errors="coerce")
                == bundle.prediction_horizon_days
            )
            existing = existing.loc[~(same_date & same_horizon)].copy()

    combined = output
    if existing is not None and not existing.empty:
        combined = pd.concat([existing, output], ignore_index=True)
        combined = combined.sort_values(
            ["date", "horizon_days", "cell_id"],
            kind="stable",
        ).reset_index(drop=True)

    manifest_dir = root / "_manifests"
    manifest_dir.mkdir(parents=True, exist_ok=True)
    temporary = root / f".tmp-{uuid4().hex}"
    temporary.mkdir(parents=True)

    tier_counts = {
        str(key): int(value)
        for key, value in output["risk_tier"].value_counts().sort_index().items()
    }
    status_counts = {
        str(key): int(value)
        for key, value in output["status"].value_counts().sort_index().items()
    }
    manifest: dict[str, Any] = {
        "date": prediction_date.isoformat(),
        "target_date": output["target_date"].iloc[0].isoformat(),
        "horizon_days": int(bundle.prediction_horizon_days),
        "prediction_type": (
            "nowcast_same_day"
            if bundle.prediction_horizon_days == 0
            else f"forecast_h{int(bundle.prediction_horizon_days)}"
        ),
        "model_version": bundle.model_version,
        "model_status": bundle.model_status,
        "feature_source": bundle.feature_source,
        "rows": int(len(output)),
        "combined_rows": int(len(combined)),
        "score": _score_summary(output["risk_score"]),
        "tier_counts": tier_counts,
        "status_counts": status_counts,
        "threshold_high": bundle.threshold_high,
        "threshold_medium": bundle.threshold_medium,
        "created_at": datetime.now(UTC).isoformat(),
        "git_commit": _git_commit(),
    }

    try:
        combined.to_parquet(
            temporary / "part-00000.parquet",
            index=False,
            compression="zstd",
        )
        if partition.exists():
            shutil.rmtree(partition)
        temporary.rename(partition)

        manifest_path = manifest_dir / (
            f"date={prediction_date.isoformat()}-h{bundle.prediction_horizon_days}.json"
        )
        manifest_temporary = manifest_dir / f".tmp-{uuid4().hex}.json"
        manifest_temporary.write_text(
            json.dumps(manifest, indent=2, default=str),
            encoding="utf-8",
        )
        manifest_temporary.replace(manifest_path)
    except Exception:
        shutil.rmtree(temporary, ignore_errors=True)
        raise

    manifest["path"] = str(partition)
    manifest["manifest_path"] = str(manifest_path)
    return manifest


def run_inference(
    *,
    model_dir: Path,
    prediction_date: date,
    output_root: Path = DEFAULT_OUTPUT_ROOT,
    settings: MLSettings | None = None,
    dry_run: bool = False,
    limit: int | None = None,
    allow_missing_context: bool = False,
    allow_unknown_category: bool = False,
) -> dict[str, Any]:
    """Jalankan inference same-day dan kembalikan ringkasan."""
    resolved_settings = settings or MLSettings.from_env()
    bundle = load_model_bundle(model_dir)
    if bundle.feature_source == "gold_features":
        if bundle.prediction_horizon_days != 0:
            raise InferenceError(
                "Model gold_features hanya mendukung horizon 0 (same-day)."
            )
        frame = load_same_day_features(
            prediction_date,
            resolved_settings,
            allow_missing_context=allow_missing_context,
        )
    elif bundle.feature_source == "cell_daily":
        if bundle.prediction_horizon_days != 2:
            raise InferenceError(
                "Model cell_daily harus memakai prediction_horizon_days=2."
            )
        frame = load_cell_daily_features(prediction_date, resolved_settings)
    else:
        raise InferenceError(
            f"Adapter fitur {bundle.feature_source!r} belum tersedia."
        )
    if limit is not None:
        if limit <= 0:
            raise InferenceError("--limit harus lebih dari 0")
        frame = frame.sort_values("cell_id").head(limit).reset_index(drop=True)

    statuses = np.full(len(frame), "success", dtype=object)
    score_errors: list[str] = []
    try:
        features = align_features(
            frame,
            bundle,
            allow_unknown_category=allow_unknown_category,
        )
        scores = score_frame(features, bundle)
    except InferenceError as exc:
        # Fitur wajib tidak lengkap untuk seluruh atau sebagian tabel: tandai
        # baris sebagai error alih-alih menggagalkan seluruh run inference.
        score_errors = [str(exc)]
        statuses = np.full(len(frame), "error", dtype=object)
        scores = np.full(len(frame), np.nan, dtype="float64")
        LOGGER.error(
            "Inference rows marked error: model=%s rows=%d reason=%s",
            bundle.model_version,
            len(frame),
            exc,
        )
    output = build_output(
        frame,
        scores,
        bundle,
        prediction_date,
        statuses=statuses,
    )

    status_counts = {
        str(key): int(value)
        for key, value in output["status"].value_counts().sort_index().items()
    }
    summary: dict[str, Any] = {
        "date": prediction_date.isoformat(),
        "target_date": output["target_date"].iloc[0].isoformat(),
        "horizon_days": int(bundle.prediction_horizon_days),
        "model_version": bundle.model_version,
        "model_status": bundle.model_status,
        "feature_source": bundle.feature_source,
        "rows": int(len(output)),
        "status_counts": status_counts,
        "score": _score_summary(output["risk_score"].dropna()),
        "tier_counts": {
            str(key): int(value)
            for key, value in output["risk_tier"].value_counts().sort_index().items()
        },
        "threshold_high": bundle.threshold_high,
        "threshold_medium": bundle.threshold_medium,
        "written": False,
        "errors": score_errors,
    }
    LOGGER.info(
        "Inference summary model=%s rows=%d success=%d error=%d",
        bundle.model_version,
        len(output),
        status_counts.get("success", 0),
        status_counts.get("error", 0),
    )
    if dry_run:
        LOGGER.info("Dry run: %s baris siap ditulis", len(output))
        return summary

    manifest = write_predictions(
        output,
        root=output_root,
        prediction_date=prediction_date,
        bundle=bundle,
    )
    summary["written"] = True
    summary["path"] = manifest["path"]
    summary["manifest"] = manifest
    return summary


def _parse_date(value: str) -> date:
    try:
        return date.fromisoformat(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(
            f"Tanggal harus YYYY-MM-DD, bukan {value!r}"
        ) from exc


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Inference same-day untuk risk_prediction_daily",
    )
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--model-dir", type=Path, help="Direktori artefak model")
    source.add_argument("--run-id", help="Run id di data/gold/models/temporal")
    parser.add_argument(
        "--model-name",
        default=DEFAULT_MODEL_NAME,
        help="Nama subdirektori model saat memakai --run-id",
    )
    parser.add_argument("--date", type=_parse_date, help="Tanggal prediksi YYYY-MM-DD")
    parser.add_argument(
        "--output-root",
        type=Path,
        default=DEFAULT_OUTPUT_ROOT,
        help="Akar keluaran risk_prediction_daily",
    )
    parser.add_argument("--dry-run", action="store_true", help="Validasi tanpa menulis")
    parser.add_argument("--limit", type=int, help="Batasi jumlah baris untuk smoke test")
    parser.add_argument(
        "--allow-missing-context",
        action="store_true",
        help="Teruskan walau sebagian provinsi tidak punya konteks",
    )
    parser.add_argument(
        "--allow-unknown-category",
        action="store_true",
        help="Petakan kategori tidak dikenal menjadi nilai kosong",
    )
    parser.add_argument(
        "--log-level",
        default="INFO",
        choices=("DEBUG", "INFO", "WARNING", "ERROR"),
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)
    logging.basicConfig(
        level=getattr(logging, args.log_level),
        format="%(asctime)s %(levelname)s %(message)s",
    )

    settings = MLSettings.from_env()
    prediction_date = args.date or latest_feature_date(settings)
    model_dir = resolve_model_dir(
        args.model_dir,
        args.run_id,
        settings,
        args.model_name,
    )
    try:
        summary = run_inference(
            model_dir=model_dir,
            prediction_date=prediction_date,
            output_root=args.output_root,
            settings=settings,
            dry_run=args.dry_run,
            limit=args.limit,
            allow_missing_context=args.allow_missing_context,
            allow_unknown_category=args.allow_unknown_category,
        )
    except InferenceError as exc:
        LOGGER.error("%s", exc)
        return 2
    print(json.dumps(summary, indent=2, default=str))
    return 0


if __name__ == "__main__":
    sys.exit(main())
