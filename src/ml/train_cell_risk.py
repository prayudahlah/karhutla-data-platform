"""Latih model risiko hotspot 3 hari (D..D+2) dari Gold ``cell_daily``.

Target: ``label_risk`` = 1 bila ada hotspot kuat/sedang pada D, D+1, atau D+2.
Model ini berbeda dari model same-day yang dilatih dari ``hotspot_cell_day``.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from datetime import date
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd

from ml.config import MLSettings
from ml.evaluate import best_threshold, binary_metrics, precision_at_k
from ml.lgbm import build_lgbm, fit_lgbm, importance_frame

FEATURE_COLUMNS: tuple[str, ...] = (
    "hotspot_count",
    "hotspot_lemah",
    "hotspot_kandidat",
    "hotspot_day",
    "hotspot_night",
    "frp_sum",
    "frp_mean",
    "frp_max",
    "confidence_mean",
    "scar_pixels_cum",
    "scar_area_km2_cum",
    "scar_pixels_30d",
    "scar_area_km2_30d",
    "days_since_last_scar",
    "temp_mean",
    "temp_max",
    "rh_mean",
    "rh_min",
    "precip_sum",
    "wind_speed_max",
    "vpd_max",
    "soil_moisture_mean",
    "et0_sum",
    "weather_hours",
    "weather_complete",
    "pm25_mean",
    "pm25_max",
    "pm10_mean",
    "co_mean",
    "no2_mean",
    "so2_mean",
    "o3_mean",
    "aod_mean",
    "aq_hours",
    "cell_lat",
    "cell_lon",
    "distance_km",
    "province",
    "doy_sin",
    "doy_cos",
    "month",
)
CATEGORICAL_COLUMNS: tuple[str, ...] = ("province",)
LABEL_COLUMNS: tuple[str, ...] = (
    "label_risk",
    "label_hotspot_count",
    "label_window_end",
    "label_complete",
)


class TrainingError(RuntimeError):
    """Data atau konfigurasi training tidak valid."""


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


def _parse_date(value: str) -> date:
    try:
        return date.fromisoformat(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(f"Tanggal tidak valid: {value}") from exc


def load_cell_daily(path: Path) -> pd.DataFrame:
    if not path.is_dir():
        raise TrainingError(f"Folder cell_daily tidak ditemukan: {path}")
    try:
        frame = pd.read_parquet(path)
    except Exception as exc:  # noqa: BLE001
        raise TrainingError(f"Gagal membaca {path}: {exc}") from exc
    if frame.empty:
        raise TrainingError("cell_daily kosong")
    frame = frame.copy()
    frame["date"] = pd.to_datetime(frame["date"], errors="coerce")
    if frame["date"].isna().any():
        raise TrainingError("Ada date tidak valid di cell_daily")
    frame["doy"] = frame["date"].dt.dayofyear
    frame["doy_sin"] = np.sin(2 * np.pi * frame["doy"] / 365.25)
    frame["doy_cos"] = np.cos(2 * np.pi * frame["doy"] / 365.25)
    frame["month"] = frame["date"].dt.month.astype("int8")
    frame["weather_complete"] = frame["weather_complete"].astype("int8")
    frame["province"] = frame["province"].astype("string")
    return frame


def prepare_frame(frame: pd.DataFrame) -> pd.DataFrame:
    missing = [column for column in FEATURE_COLUMNS if column not in frame.columns]
    if missing:
        raise TrainingError("Fitur hilang di cell_daily: " + ", ".join(missing))
    if "label_risk" not in frame.columns or "label_complete" not in frame.columns:
        raise TrainingError("cell_daily tidak memiliki label_risk/label_complete")

    prepared = frame.loc[frame["label_complete"]].copy()
    prepared = prepared.loc[prepared["label_risk"].isin([0, 1])].copy()
    prepared["label_risk"] = prepared["label_risk"].astype("int8")
    prepared["province"] = pd.Categorical(
        prepared["province"],
        categories=sorted(prepared["province"].dropna().unique().tolist()),
    )
    for column in FEATURE_COLUMNS:
        if column in CATEGORICAL_COLUMNS:
            continue
        prepared[column] = pd.to_numeric(prepared[column], errors="coerce")
    if prepared.empty:
        raise TrainingError("Tidak ada baris label_complete yang bisa dipakai")
    return prepared.reset_index(drop=True)


def split_temporal(
    frame: pd.DataFrame,
    *,
    train_start: date,
    train_end: date,
    valid_start: date,
    valid_end: date,
    test_start: date,
    test_end: date,
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    if (valid_start - train_end).days < 3:
        raise TrainingError("Jarak train-valid minimal 3 hari untuk label D..D+2")
    if (test_start - valid_end).days < 3:
        raise TrainingError("Jarak valid-test minimal 3 hari untuk label D..D+2")

    def take(start: date, end: date, name: str) -> pd.DataFrame:
        mask = (frame["date"].dt.date >= start) & (frame["date"].dt.date <= end)
        part = frame.loc[mask].copy()
        if part.empty:
            raise TrainingError(f"Split {name} kosong ({start}..{end})")
        if part["label_risk"].nunique() < 2:
            raise TrainingError(f"Split {name} hanya punya satu kelas")
        return part.reset_index(drop=True)

    return (
        take(train_start, train_end, "train"),
        take(valid_start, valid_end, "valid"),
        take(test_start, test_end, "test"),
    )


def _metrics(frame: pd.DataFrame, proba: np.ndarray, threshold: float) -> dict[str, Any]:
    return binary_metrics(frame["label_risk"], proba, threshold)


def train(
    *,
    data_root: Path,
    output_root: Path,
    train_start: date,
    train_end: date,
    valid_start: date,
    valid_end: date,
    test_start: date,
    test_end: date,
    log_mlflow: bool = False,
    mlflow_tracking_uri: str | None = None,
) -> Path:
    raw = load_cell_daily(data_root)
    frame = prepare_frame(raw)
    train_frame, valid_frame, test_frame = split_temporal(
        frame,
        train_start=train_start,
        train_end=train_end,
        valid_start=valid_start,
        valid_end=valid_end,
        test_start=test_start,
        test_end=test_end,
    )

    x_train = train_frame[list(FEATURE_COLUMNS)]
    y_train = train_frame["label_risk"]
    x_valid = valid_frame[list(FEATURE_COLUMNS)]
    y_valid = valid_frame["label_risk"]
    x_test = test_frame[list(FEATURE_COLUMNS)]
    y_test = test_frame["label_risk"]

    positives = int(y_train.sum())
    negatives = int(len(y_train) - positives)
    if positives == 0 or negatives == 0:
        raise TrainingError("Train tidak punya dua kelas")
    model = build_lgbm(
        min_child_samples=50,
        learning_rate=0.03,
        n_estimators=2000,
        scale_pos_weight=negatives / positives,
    )
    fit_lgbm(
        model,
        x_train,
        y_train,
        x_valid,
        y_valid,
        categorical_columns=CATEGORICAL_COLUMNS,
    )

    valid_proba = model.predict_proba(x_valid)[:, 1]
    test_proba = model.predict_proba(x_test)[:, 1]
    threshold = best_threshold(y_valid, valid_proba, metric="f1")
    valid_metrics = _metrics(valid_frame, valid_proba, threshold)
    test_metrics = _metrics(test_frame, test_proba, threshold)
    p100 = precision_at_k(
        y_test,
        test_proba,
        test_frame["date"].dt.date,
        k=100,
    )

    run_id = pd.Timestamp.now(tz="UTC").strftime("%Y%m%dT%H%M%SZ")
    model_dir = output_root / run_id / "lgbm-cell-risk-3d"
    model_dir.mkdir(parents=True, exist_ok=False)

    joblib.dump(model, model_dir / "model.joblib")
    importance_frame(model).to_csv(model_dir / "feature_importance.csv", index=False)
    valid_frame.assign(proba=valid_proba).to_parquet(
        model_dir / "valid_predictions.parquet",
        index=False,
    )
    test_frame.assign(proba=test_proba).to_parquet(
        model_dir / "test_predictions.parquet",
        index=False,
    )
    threshold_payload = {
        "selected": float(threshold),
        "selected_metric": "f1_valid",
        "horizon_days": 2,
    }
    (model_dir / "threshold.json").write_text(
        json.dumps(threshold_payload, indent=2),
        encoding="utf-8",
    )
    (model_dir / "inference.json").write_text(
        json.dumps(
            {
                "prediction_horizon_days": 2,
                "prediction_type": "forecast_3d",
                "feature_source": "cell_daily",
                "categorical_columns": list(CATEGORICAL_COLUMNS),
                "model_status": "candidate",
                "model_version": f"{run_id}/lgbm-cell-risk-3d",
                "threshold_high": float(threshold),
                "threshold_medium": float(threshold) * 0.6,
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    split_payload = {
        "run_id": run_id,
        "generated_at": pd.Timestamp.now(tz="UTC").isoformat(),
        "git_commit": _git_commit(),
        "data_root": str(data_root),
        "horizon_days": 2,
        "label_rule": "kuat+sedang",
        "feature_count": len(FEATURE_COLUMNS),
        "feature_columns": list(FEATURE_COLUMNS),
        "excluded_columns": list(LABEL_COLUMNS) + ["gap_days_min", "audit_*"],
        "splits": {
            "train": {"start": str(train_start), "end": str(train_end), "rows": len(train_frame)},
            "valid": {"start": str(valid_start), "end": str(valid_end), "rows": len(valid_frame)},
            "test": {"start": str(test_start), "end": str(test_end), "rows": len(test_frame)},
        },
        "positives": {
            "train": int(y_train.sum()),
            "valid": int(y_valid.sum()),
            "test": int(y_test.sum()),
        },
    }
    (model_dir / "split_manifest.json").write_text(
        json.dumps(split_payload, indent=2),
        encoding="utf-8",
    )
    metrics = {
        "run_id": run_id,
        "model": "lgbm",
        "model_name": "lgbm-cell-risk-3d",
        "horizon_days": 2,
        "feature_count": len(FEATURE_COLUMNS),
        "threshold": float(threshold),
        "valid": valid_metrics,
        "test": test_metrics,
        "precision_at_100_test": float(p100),
        "best_iteration": int(getattr(model, "best_iteration_", 0) or 0),
        "git_commit": _git_commit(),
    }
    (model_dir / "metrics.json").write_text(
        json.dumps(metrics, indent=2, default=str),
        encoding="utf-8",
    )
    mlflow_run_id = None
    if log_mlflow:
        mlflow_run_id = _log_mlflow(
            model=model,
            model_dir=model_dir,
            metrics=metrics,
            tracking_uri=mlflow_tracking_uri,
        )
        metrics["mlflow_run_id"] = mlflow_run_id
        (model_dir / "metrics.json").write_text(
            json.dumps(metrics, indent=2, default=str),
            encoding="utf-8",
        )
    print(json.dumps({**metrics, "model_dir": str(model_dir)}, indent=2, default=str))
    return model_dir


def _log_mlflow(
    *,
    model: Any,
    model_dir: Path,
    metrics: dict[str, Any],
    tracking_uri: str | None = None,
) -> str:
    """Catat run model 3 hari ke MLflow tanpa mengubah artefak lokal."""
    try:
        import mlflow
    except ImportError as exc:
        raise TrainingError(
            "MLflow belum terpasang; pasang extra ml atau jalankan tanpa --log-mlflow"
        ) from exc

    resolved_uri = (
        tracking_uri
        or os.getenv("MLFLOW_TRACKING_URI")
        or "file:./mlruns"
    )
    mlflow.set_tracking_uri(resolved_uri)
    mlflow.set_experiment(MLSettings.from_env().experiment)
    with mlflow.start_run(run_name=f"cell-risk-3d-{metrics['run_id']}") as run:
        mlflow.log_params(
            {
                "model": metrics["model_name"],
                "horizon_days": metrics["horizon_days"],
                "feature_count": metrics["feature_count"],
                "threshold": metrics["threshold"],
                "split": "temporal",
                "git_commit": metrics.get("git_commit") or "unknown",
            }
        )
        for split in ("valid", "test"):
            for name, value in (metrics.get(split) or {}).items():
                if value is None:
                    continue
                mlflow.log_metric(f"{split}_{name}", float(value))
        mlflow.log_metric("precision_at_100_test", float(metrics["precision_at_100_test"]))
        for artifact in model_dir.glob("*"):
            if artifact.is_file():
                mlflow.log_artifact(str(artifact))
        mlflow.lightgbm.log_model(model, artifact_path="model")
        return run.info.run_id


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Latih model risiko hotspot D-D+2")
    parser.add_argument(
        "--data",
        type=Path,
        default=MLSettings.from_env().cell_daily_root,
    )
    parser.add_argument(
        "--output-root",
        type=Path,
        default=MLSettings.from_env().gold_root / "models" / "cell-risk-3d",
    )
    parser.add_argument("--train-start", type=_parse_date, default=date(2026, 9, 1))
    parser.add_argument("--train-end", type=_parse_date, default=date(2026, 9, 12))
    parser.add_argument("--valid-start", type=_parse_date, default=date(2026, 9, 16))
    parser.add_argument("--valid-end", type=_parse_date, default=date(2026, 9, 20))
    parser.add_argument("--test-start", type=_parse_date, default=date(2026, 9, 24))
    parser.add_argument("--test-end", type=_parse_date, default=date(2026, 9, 28))
    parser.add_argument(
        "--log-mlflow",
        action="store_true",
        help="Catat parameter, metrik, dan artefak ke MLflow.",
    )
    parser.add_argument(
        "--mlflow-tracking-uri",
        default=None,
        help="Override MLFLOW_TRACKING_URI untuk run ini.",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    try:
        train(
            data_root=args.data,
            output_root=args.output_root,
            train_start=args.train_start,
            train_end=args.train_end,
            valid_start=args.valid_start,
            valid_end=args.valid_end,
            test_start=args.test_start,
            test_end=args.test_end,
            log_mlflow=args.log_mlflow,
            mlflow_tracking_uri=args.mlflow_tracking_uri,
        )
    except (TrainingError, ValueError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
