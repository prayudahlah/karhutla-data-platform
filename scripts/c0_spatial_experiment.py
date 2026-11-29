"""C0 + spatial neighbor density experiment (baseline stays frozen)."""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
import time
from collections.abc import Mapping, Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd

from ml.dataset import read_parquet_dataset
from ml.evaluate import best_threshold, binary_metrics, brier, pr_auc
from ml.lgbm import build_lgbm, fit_lgbm, importance_frame, prepare_categorical
from ml.tuning import _precision_at_recall, _topk_metrics

REPO_ROOT = Path(__file__).resolve().parents[1]
BASELINE_RUN = REPO_ROOT / "data/gold/models/temporal/20261122T072446Z"
BASELINE_MODEL = BASELINE_RUN / "lgbm-temporal-29"
DATASET_PATH = BASELINE_RUN / "dataset/dataset.joblib"
OUTPUT = REPO_ROOT / "data/gold/models/experiments/c0-spatial-density"
GOLD = REPO_ROOT / "data/gold/published/hotspot_cell_day"


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def utc_now() -> str:
    return datetime.now(UTC).isoformat()


def git_commit() -> str | None:
    result = subprocess.run(
        ["git", "rev-parse", "HEAD"],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=False,
        timeout=5,
    )
    return result.stdout.strip() or None if result.returncode == 0 else None


def package_versions() -> dict[str, str]:
    import lightgbm
    import numpy
    import pandas
    import sklearn

    return {
        "python": sys.version.split()[0],
        "lightgbm": lightgbm.__version__,
        "numpy": numpy.__version__,
        "pandas": pandas.__version__,
        "scikit_learn": sklearn.__version__,
    }


def parse_cell(cell_id: str) -> tuple[int, int]:
    row, col = str(cell_id).split("_")
    return int(row), int(col)


def build_neighbor_lut(dates: set[object]) -> dict[tuple[object, int, int], tuple[int, float]]:
    gold = read_parquet_dataset(GOLD)
    gold["date"] = pd.to_datetime(gold["date"])
    gold = gold.loc[gold["date"].dt.date.isin(dates)]
    lut: dict[tuple[object, int, int], tuple[int, float]] = {}
    for row in gold.itertuples(index=False):
        key = (pd.Timestamp(row.date).date(), int(row.cell_y), int(row.cell_x))
        frp = float(row.frp_max) if pd.notna(row.frp_max) else 0.0
        lut[key] = (int(row.n_hotspot), frp)
    return lut


def spatial_features(
    keys: pd.DataFrame,
    frame: pd.DataFrame,
    lut: Mapping[tuple[object, int, int], tuple[int, float]],
) -> pd.DataFrame:
    rows: list[dict[str, float]] = []
    for idx, row in enumerate(keys.itertuples(index=False)):
        y, x = parse_cell(row.cell_id)
        day = pd.Timestamp(row.date).date()
        own = float(frame.iloc[idx]["n_hotspot"])
        record: dict[str, float] = {}
        for radius, prefix in ((1, "neigh3"), (2, "neigh5")):
            total = 0
            frp_values: list[float] = []
            for dy in range(-radius, radius + 1):
                for dx in range(-radius, radius + 1):
                    if dy == 0 and dx == 0:
                        continue
                    value = lut.get((day, y + dy, x + dx))
                    if value is None:
                        continue
                    total += value[0]
                    frp_values.append(value[1])
            record[f"{prefix}_hotspot_sum"] = float(total)
            record[f"{prefix}_frp_max"] = float(max(frp_values)) if frp_values else 0.0
            record[f"{prefix}_hotspot_ratio"] = float(total / (own + 1.0))
        rows.append(record)
    return pd.DataFrame(rows, index=frame.index)


def metric_block(target: pd.Series, proba: np.ndarray) -> dict[str, Any]:
    threshold = best_threshold(target, proba)
    metrics = binary_metrics(target, proba, threshold)
    metrics["f0_5"] = (
        1.25
        * metrics["precision"]
        * metrics["recall"]
        / (0.25 * metrics["precision"] + metrics["recall"])
        if metrics["precision"] + metrics["recall"] > 0
        else 0.0
    )
    return {
        "threshold": float(threshold),
        **metrics,
        "pr_auc": pr_auc(target, proba),
        "brier": brier(target, proba),
    }


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="C0 + spatial neighbor density")
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args(argv)
    if OUTPUT.exists() and not args.force:
        raise SystemExit(f"output exists: {OUTPUT}")
    OUTPUT.mkdir(parents=True, exist_ok=True)

    baseline_metrics = json.loads((BASELINE_MODEL / "metrics.json").read_text(encoding="utf-8"))
    feature_columns = list(baseline_metrics["feature_columns"])
    dataset = joblib.load(DATASET_PATH)
    baseline_predictions = pd.read_parquet(BASELINE_MODEL / "valid_predictions.parquet")

    train_dates = set(pd.to_datetime(dataset.train.keys["date"]).dt.date)
    valid_dates = set(pd.to_datetime(dataset.valid.keys["date"]).dt.date)
    lut = build_neighbor_lut(train_dates | valid_dates)
    train_spatial = spatial_features(dataset.train.keys, dataset.train.X, lut)
    valid_spatial = spatial_features(dataset.valid.keys, dataset.valid.X, lut)
    new_features = list(train_spatial.columns)

    X_train = pd.concat([dataset.train.X[feature_columns], train_spatial], axis=1)
    X_valid = pd.concat([dataset.valid.X[feature_columns], valid_spatial], axis=1)
    model_features = feature_columns + new_features
    categorical = ["province"]

    model = build_lgbm(
        num_leaves=31,
        min_child_samples=50,
        feature_fraction=0.8,
        learning_rate=0.03,
        lambda_l2=1.0,
        n_estimators=2000,
        random_state=42,
        deterministic=True,
        force_col_wise=True,
    )
    started = time.perf_counter()
    fit_lgbm(
        model,
        X_train[model_features],
        dataset.train.y,
        X_valid[model_features],
        dataset.valid.y,
        categorical_columns=categorical,
        early_stopping_rounds=50,
    )
    fit_seconds = time.perf_counter() - started
    proba = model.predict_proba(prepare_categorical(X_valid[model_features], categorical))[:, 1]
    valid = pd.DataFrame(
        {
            "cell_id": dataset.valid.keys["cell_id"].to_numpy(),
            "date": pd.to_datetime(dataset.valid.keys["date"]).to_numpy(),
            "label": dataset.valid.y.to_numpy(dtype=int),
            "proba": proba,
        }
    )
    baseline = baseline_predictions.copy()
    baseline["date"] = pd.to_datetime(baseline["date"])

    topk, daily, selected = _topk_metrics(
        keys=dataset.valid.keys,
        target=dataset.valid.y,
        probabilities=proba,
        k=50,
        precision_target=0.70,
    )
    baseline_topk, baseline_daily, _ = _topk_metrics(
        keys=baseline[["cell_id", "date"]],
        target=baseline["label"],
        probabilities=baseline["proba"],
        k=50,
        precision_target=0.70,
    )
    pr06 = _precision_at_recall(
        target=dataset.valid.y,
        probabilities=proba,
        dates=dataset.valid.keys["date"],
        recall_target=0.60,
    )
    baseline_pr06 = _precision_at_recall(
        target=baseline["label"],
        probabilities=baseline["proba"],
        dates=baseline["date"],
        recall_target=0.60,
    )
    f1 = metric_block(dataset.valid.y, proba)
    baseline_f1 = dict(baseline_metrics["valid"])

    gate = {
        "p50_guardrail": bool(topk["precision"] >= baseline_topk["precision"] - 0.01),
        "precision_at_recall_gain": bool(
            pr06 is not None
            and baseline_pr06 is not None
            and pr06["precision"] - baseline_pr06["precision"] >= 0.02
        ),
        "fp_day_guardrail": bool(topk["fp_per_day"] <= baseline_topk["fp_per_day"]),
        "days_precision": bool(topk["days_precision_ge_target"] >= 4),
        "brier_guardrail": bool(f1["brier"] <= baseline_f1["brier"] + 0.01),
        "pr_auc_guardrail": bool(f1["pr_auc"] >= baseline_f1["pr_auc"] - 0.01),
    }
    gate["pass"] = all(gate.values())

    payload = {
        "id": "c0-spatial-density",
        "generated_at": utc_now(),
        "baseline_run": str(BASELINE_RUN),
        "baseline_model": str(BASELINE_MODEL),
        "model": "lgbm",
        "train_rows": dataset.train.rows,
        "valid_rows": dataset.valid.rows,
        "best_iteration": int(model.best_iteration_ or 0),
        "fit_seconds": fit_seconds,
        "feature_columns": model_features,
        "new_features": new_features,
        "params": model.booster_.params,
        "valid": {
            "f1": f1,
            "topk": topk,
            "precision_at_recall": pr06,
            "pr_auc": f1["pr_auc"],
            "brier": f1["brier"],
        },
        "baseline": {
            "f1": baseline_f1,
            "topk": baseline_topk,
            "precision_at_recall": baseline_pr06,
        },
        "delta": {
            "topk_precision": float(topk["precision"] - baseline_topk["precision"]),
            "topk_recall": float(topk["recall"] - baseline_topk["recall"]),
            "topk_fp_per_day": float(topk["fp_per_day"] - baseline_topk["fp_per_day"]),
            "precision_at_recall": (
                None
                if pr06 is None or baseline_pr06 is None
                else float(pr06["precision"] - baseline_pr06["precision"])
            ),
        },
        "gate": gate,
        "status": "PASS" if gate["pass"] else "FAIL",
        "test_status": "not_evaluated",
        "test_policy": "none",
    }
    (OUTPUT / "metrics.json").write_text(
        json.dumps(payload, indent=2, ensure_ascii=False, default=str) + "\n", encoding="utf-8"
    )
    (OUTPUT / "comparison.csv").write_text(
        "model,precision,recall,f1,f0_5,fp_per_day,alerts_per_day,cutoff_mean,cutoff_min,cutoff_max,days_precision_ge_target\n"
        f"C0_baseline,{baseline_topk['precision']},{baseline_topk['recall']},{baseline_topk['f1']},{baseline_topk['f0_5']},{baseline_topk['fp_per_day']},{baseline_topk['alerts_per_day']},{baseline_topk['cutoff_mean']},{baseline_topk['cutoff_min']},{baseline_topk['cutoff_max']},{baseline_topk['days_precision_ge_target']}\n"
        f"c0-spatial-density,{topk['precision']},{topk['recall']},{topk['f1']},{topk['f0_5']},{topk['fp_per_day']},{topk['alerts_per_day']},{topk['cutoff_mean']},{topk['cutoff_min']},{topk['cutoff_max']},{topk['days_precision_ge_target']}\n",
        encoding="utf-8",
    )
    valid.to_parquet(OUTPUT / "valid_predictions.parquet", index=False)
    selected.to_parquet(OUTPUT / "top50_selected.parquet", index=False)
    importance_frame(model).to_csv(OUTPUT / "feature_importance.csv", index=False)
    (OUTPUT / "daily.csv").write_text(pd.DataFrame(daily).to_csv(index=False), encoding="utf-8")
    model_path = OUTPUT / "model.joblib"
    joblib.dump(model, model_path)
    manifest = {
        "id": payload["id"],
        "generated_at": payload["generated_at"],
        "git_commit": git_commit(),
        "package_versions": package_versions(),
        "baseline_model_sha256": sha256(BASELINE_MODEL / "model.joblib"),
        "baseline_predictions_sha256": sha256(BASELINE_MODEL / "valid_predictions.parquet"),
        "dataset_sha256": sha256(DATASET_PATH),
        "model_sha256": sha256(model_path),
        "feature_columns": model_features,
        "new_features": new_features,
    }
    (OUTPUT / "run_manifest.json").write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    print(
        json.dumps(
            {
                "status": payload["status"],
                "topk_precision": topk["precision"],
                "topk_recall": topk["recall"],
                "fp_per_day": topk["fp_per_day"],
                "precision_at_recall": pr06["precision"] if pr06 else None,
                "baseline_topk_precision": baseline_topk["precision"],
                "baseline_fp_per_day": baseline_topk["fp_per_day"],
                "gate": gate,
                "output": str(OUTPUT),
            },
            indent=2,
            ensure_ascii=False,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

