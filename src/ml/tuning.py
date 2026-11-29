"""Runner eksperimen tuning LightGBM di atas dataset baseline yang beku.

Modul ini tidak melatih ulang baseline dan tidak menyentuh test. Satu konfigurasi
tuning membaca dataset artifact baseline, melatih model baru pada train, memakai
valid untuk early stopping/evaluasi, lalu menyimpan artefak di folder terpisah.
"""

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
import yaml

from ml.evaluate import best_threshold, binary_metrics, brier, pr_auc
from ml.lgbm import build_lgbm, fit_lgbm, importance_frame, prepare_categorical
from ml.train import threshold_for_precision

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_TARGET_PRECISION = 0.5


class TuningError(RuntimeError):
    """Konfigurasi atau artefak tuning tidak valid."""


def _utc_now() -> str:
    return datetime.now(UTC).isoformat()


def _resolve(path: str | Path) -> Path:
    value = Path(path)
    return value if value.is_absolute() else REPO_ROOT / value


def _sha256(path: str | Path) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _git_commit() -> str | None:
    try:
        result = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            cwd=REPO_ROOT,
            capture_output=True,
            text=True,
            check=False,
            timeout=5,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    return result.stdout.strip() or None if result.returncode == 0 else None


def _package_versions() -> dict[str, str]:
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


def _fbeta(precision: float, recall: float, beta: float) -> float:
    beta_sq = beta * beta
    denominator = beta_sq * precision + recall
    if denominator <= 0:
        return 0.0
    return float((1.0 + beta_sq) * precision * recall / denominator)


def _topk_metrics(
    *,
    keys: pd.DataFrame,
    target: pd.Series,
    probabilities: Sequence[float],
    k: int,
    precision_target: float,
) -> tuple[dict[str, Any], list[dict[str, Any]], pd.DataFrame]:
    """Hitung metrik Top-K per tanggal dan kembalikan baris yang terpilih."""
    if k < 1:
        raise TuningError("k harus >= 1")

    frame = pd.DataFrame(
        {
            "cell_id": keys["cell_id"].to_numpy(),
            "date": pd.to_datetime(keys["date"]).to_numpy(),
            "label": target.to_numpy(dtype=int),
            "proba": np.asarray(probabilities, dtype=float),
        }
    )
    ordered = frame.sort_values(
        ["date", "proba", "cell_id"],
        ascending=[True, False, True],
        kind="mergesort",
    ).copy()
    ordered["rank"] = ordered.groupby("date", sort=False).cumcount() + 1
    selected = ordered.loc[ordered["rank"] <= k].copy()

    daily_rows: list[dict[str, Any]] = []
    for date, group in ordered.groupby("date", sort=True):
        chosen = group.loc[group["rank"] <= k]
        positives = int(group["label"].sum())
        tp = int(chosen["label"].sum())
        alerts = int(len(chosen))
        fp = alerts - tp
        cutoff = float(chosen["proba"].min()) if alerts else float("nan")
        cutoff_tie = False
        candidates_at_cutoff = 0
        selected_at_cutoff = 0
        if alerts and len(group) >= alerts:
            cutoff_tie = bool(
                len(group) > alerts
                and float(group["proba"].iloc[alerts - 1])
                == float(group["proba"].iloc[alerts])
            )
            candidates_at_cutoff = int((group["proba"] == cutoff).sum())
            selected_at_cutoff = int((chosen["proba"] == cutoff).sum())
        precision = tp / alerts if alerts else 0.0
        recall = tp / positives if positives else 0.0
        daily_rows.append(
            {
                "date": pd.Timestamp(date).date().isoformat(),
                "candidates": int(len(group)),
                "positives": positives,
                "alerts": alerts,
                "tp": tp,
                "fp": fp,
                "precision": float(precision),
                "recall": float(recall),
                "cutoff": cutoff,
                "cutoff_tie": cutoff_tie,
                "candidates_at_cutoff": candidates_at_cutoff,
                "selected_at_cutoff": selected_at_cutoff,
            }
        )

    daily = pd.DataFrame(daily_rows)
    total_alerts = int(daily["alerts"].sum())
    total_tp = int(daily["tp"].sum())
    total_fp = int(daily["fp"].sum())
    total_positives = int(frame["label"].sum())
    micro_precision = total_tp / total_alerts if total_alerts else 0.0
    macro_precision = float(daily["precision"].mean()) if len(daily) else 0.0
    recall = total_tp / total_positives if total_positives else 0.0
    f1 = (
        2 * micro_precision * recall / (micro_precision + recall)
        if micro_precision + recall > 0
        else 0.0
    )
    cutoff_values = daily["cutoff"].to_numpy(dtype=float)
    overall = {
        "k": int(k),
        "days": int(len(daily)),
        "rows": int(len(frame)),
        "positives": total_positives,
        "alerts": total_alerts,
        "tp": total_tp,
        "fp": total_fp,
        "precision": float(micro_precision),
        "macro_precision": macro_precision,
        "recall": float(recall),
        "f1": float(f1),
        "f0_5": _fbeta(micro_precision, recall, 0.5),
        "fp_per_day": float(total_fp / len(daily)) if len(daily) else 0.0,
        "alerts_per_day": float(total_alerts / len(daily)) if len(daily) else 0.0,
        "cutoff_mean": float(np.nanmean(cutoff_values)),
        "cutoff_min": float(np.nanmin(cutoff_values)),
        "cutoff_max": float(np.nanmax(cutoff_values)),
        "cutoff_std": float(np.nanstd(cutoff_values, ddof=1)) if len(daily) > 1 else 0.0,
        "days_precision_ge_target": int((daily["precision"] >= precision_target).sum()),
        "precision_target": float(precision_target),
        "tie_break": "proba_desc_then_cell_id_asc",
    }
    return overall, daily_rows, selected


def _precision_at_recall(
    *,
    target: pd.Series,
    probabilities: Sequence[float],
    dates: pd.Series,
    recall_target: float,
) -> dict[str, Any] | None:
    """Precision tertinggi pada threshold yang mencapai recall >= target."""
    y = pd.Series(target).reset_index(drop=True).astype(int)
    values = np.asarray(probabilities, dtype=float).reshape(-1)
    order = np.argsort(-values, kind="mergesort")
    sorted_target = y.to_numpy()[order]
    sorted_proba = values[order]
    true_positive = np.cumsum(sorted_target)
    false_negative = true_positive[-1] - true_positive
    last_of_tie = np.r_[
        np.flatnonzero(np.diff(sorted_proba) != 0),
        len(sorted_proba) - 1,
    ]
    tp = true_positive[last_of_tie]
    fn = false_negative[last_of_tie]
    recall = tp / np.maximum(tp + fn, 1)
    eligible = np.flatnonzero(recall >= recall_target)
    if eligible.size == 0:
        return None
    # Threshold tertinggi yang masih memenuhi recall target memberi precision terbaik.
    chosen = int(eligible[np.argmax(sorted_proba[last_of_tie][eligible])])
    threshold = float(sorted_proba[last_of_tie][chosen])
    metrics = binary_metrics(y, values, threshold)
    day = pd.Series(dates).reset_index(drop=True)
    alerts_per_day = float((values >= threshold).sum() / day.nunique()) if day.nunique() else 0.0
    metrics["precision_at_recall_target"] = float(metrics["precision"])
    metrics["recall_target"] = float(recall_target)
    metrics["alerts_per_day"] = alerts_per_day
    metrics["fp_per_day"] = float(metrics["fp"] / day.nunique()) if day.nunique() else 0.0
    metrics["f0_5"] = _fbeta(float(metrics["precision"]), float(metrics["recall"]), 0.5)
    return metrics


def _json(path: Path, payload: Mapping[str, Any]) -> None:
    path.write_text(
        json.dumps(payload, indent=2, ensure_ascii=False, default=str) + "\n",
        encoding="utf-8",
    )


def run(config_path: str | Path, *, force: bool = False) -> dict[str, Any]:
    config_file = _resolve(config_path)
    if not config_file.is_file():
        raise TuningError(f"config tidak ditemukan: {config_file}")
    config = yaml.safe_load(config_file.read_text(encoding="utf-8")) or {}
    config["_sha256"] = _sha256(config_file)
    config["_path"] = str(config_file)

    baseline_run = _resolve(config["baseline_run"])
    baseline_model_dir = _resolve(config["baseline_model"])
    dataset_path = _resolve(config["dataset"])
    output = _resolve(config["output"])
    if output.exists() and not force:
        raise TuningError(
            f"output sudah ada: {output}. Pakai --force hanya jika memang ingin menimpa."
        )
    output.mkdir(parents=True, exist_ok=True)

    baseline_metrics_path = baseline_model_dir / "metrics.json"
    baseline_metrics = json.loads(baseline_metrics_path.read_text(encoding="utf-8"))
    feature_columns = list(baseline_metrics["feature_columns"])
    baseline_predictions_path = baseline_model_dir / "valid_predictions.parquet"
    baseline_predictions = pd.read_parquet(baseline_predictions_path)
    dataset = joblib.load(dataset_path)

    missing = [column for column in feature_columns if column not in dataset.valid.X.columns]
    if missing:
        raise TuningError(f"fitur baseline tidak ada di dataset: {missing}")
    categorical = [
        column for column in dataset.categorical_columns if column in feature_columns
    ]

    params = dict(config.get("params") or {})
    early_stopping_rounds = int(config.get("early_stopping_rounds", 50))
    model = build_lgbm(**params)
    started = time.perf_counter()
    fit_lgbm(
        model,
        dataset.train.X[feature_columns],
        dataset.train.y,
        dataset.valid.X[feature_columns],
        dataset.valid.y,
        categorical_columns=categorical,
        early_stopping_rounds=early_stopping_rounds,
    )
    fit_seconds = time.perf_counter() - started

    valid_proba = model.predict_proba(
        prepare_categorical(dataset.valid.X[feature_columns], categorical)
    )[:, 1]
    valid_predictions = pd.DataFrame(
        {
            "cell_id": dataset.valid.keys["cell_id"].to_numpy(),
            "date": pd.to_datetime(dataset.valid.keys["date"]).to_numpy(),
            "label": dataset.valid.y.to_numpy(dtype=int),
            "proba": valid_proba,
        }
    )
    merged = valid_predictions.merge(
        baseline_predictions,
        on=["cell_id", "date"],
        how="outer",
        suffixes=("_c1", "_c0"),
        validate="one_to_one",
        indicator=True,
    )
    if len(merged) != len(valid_predictions) or not (merged["_merge"] == "both").all():
        raise TuningError("universe C1 dan baseline tidak identik")
    if not (merged["label_c1"].to_numpy() == merged["label_c0"].to_numpy()).all():
        raise TuningError("label C1 dan baseline tidak identik")

    selection = dict(config.get("selection") or {})
    k = int(selection.get("k", 50))
    precision_target = float(selection.get("precision_target", 0.70))
    recall_target = float(selection.get("recall_target", 0.60))

    topk, daily, selected = _topk_metrics(
        keys=dataset.valid.keys,
        target=dataset.valid.y,
        probabilities=valid_proba,
        k=k,
        precision_target=precision_target,
    )
    f1_threshold = best_threshold(dataset.valid.y, valid_proba)
    precision_threshold = threshold_for_precision(
        dataset.valid.y, valid_proba, target=DEFAULT_TARGET_PRECISION
    )
    f1_metrics = binary_metrics(dataset.valid.y, valid_proba, f1_threshold)
    f1_metrics["f0_5"] = _fbeta(
        float(f1_metrics["precision"]), float(f1_metrics["recall"]), 0.5
    )
    pr_at_recall = _precision_at_recall(
        target=dataset.valid.y,
        probabilities=valid_proba,
        dates=dataset.valid.keys["date"],
        recall_target=recall_target,
    )

    baseline_topk, baseline_daily, _ = _topk_metrics(
        keys=baseline_predictions[["cell_id", "date"]],
        target=baseline_predictions["label"],
        probabilities=baseline_predictions["proba"],
        k=k,
        precision_target=precision_target,
    )
    baseline_pr_at_recall = _precision_at_recall(
        target=baseline_predictions["label"],
        probabilities=baseline_predictions["proba"],
        dates=baseline_predictions["date"],
        recall_target=recall_target,
    )
    baseline_valid = dict(baseline_metrics["valid"])

    p50_delta = topk["precision"] - baseline_topk["precision"]
    p_at_recall_delta = (
        (pr_at_recall["precision"] - baseline_pr_at_recall["precision"])
        if pr_at_recall is not None and baseline_pr_at_recall is not None
        else None
    )
    fp_day_delta = topk["fp_per_day"] - baseline_topk["fp_per_day"]
    brier_c1 = brier(dataset.valid.y, valid_proba)
    pr_auc_c1 = pr_auc(dataset.valid.y, valid_proba)
    gate = {
        "p50_guardrail": bool(topk["precision"] >= baseline_topk["precision"] - 0.01),
        "precision_at_recall_gain": bool(
            p_at_recall_delta is not None and p_at_recall_delta >= 0.02
        ),
        "fp_day_guardrail": bool(topk["fp_per_day"] <= baseline_topk["fp_per_day"]),
        "days_precision": bool(topk["days_precision_ge_target"] >= 4),
        "brier_guardrail": bool(brier_c1 <= baseline_valid["brier"] + 0.01),
        "pr_auc_guardrail": bool(pr_auc_c1 >= baseline_valid["pr_auc"] - 0.01),
    }
    gate["pass"] = all(gate.values())

    threshold_payload = {
        "selected": float(f1_threshold),
        "selected_metric": "f1_valid",
        "precision_target": DEFAULT_TARGET_PRECISION,
        "threshold_for_precision_target": float(precision_threshold),
        "policy": "top_k",
        "k": k,
    }
    policy_payload = {
        "policy": "top_k",
        "k": k,
        "capacity_per_day": int(selection.get("capacity_per_day", k)),
        "precision_target": precision_target,
        "recall_target": recall_target,
        "tie_break": "proba_desc_then_cell_id_asc",
        "selection_split": "2026-09-11..2026-09-15",
        "metrics": topk,
        "daily": daily,
    }

    payload = {
        "id": config.get("id", "lgbm-tuning"),
        "generated_at": _utc_now(),
        "model": "lgbm",
        "baseline_run": str(baseline_run),
        "baseline_model": str(baseline_model_dir),
        "config_path": str(config_file),
        "config_hash": config["_sha256"],
        "feature_columns": feature_columns,
        "categorical_columns": categorical,
        "train_rows": dataset.train.rows,
        "valid_rows": dataset.valid.rows,
        "test_rows": dataset.test.rows,
        "best_iteration": int(model.best_iteration_ or params.get("n_estimators", 0)),
        "early_stopping_rounds": early_stopping_rounds,
        "fit_seconds": fit_seconds,
        "params": params,
        "valid": {
            "pr_auc": pr_auc_c1,
            "brier": brier_c1,
            "f1_threshold": threshold_payload,
            "f1": f1_metrics,
            "topk": topk,
            "precision_at_recall": pr_at_recall,
        },
        "baseline": {
            "f1": baseline_valid,
            "topk": baseline_topk,
            "precision_at_recall": baseline_pr_at_recall,
        },
        "delta": {
            "topk_precision": float(p50_delta),
            "topk_recall": float(topk["recall"] - baseline_topk["recall"]),
            "topk_fp_per_day": float(fp_day_delta),
            "topk_f1": float(topk["f1"] - baseline_topk["f1"]),
            "topk_f0_5": float(topk["f0_5"] - baseline_topk["f0_5"]),
            "precision_at_recall": p_at_recall_delta,
        },
        "gate": gate,
        "status": "PASS" if gate["pass"] else "FAIL",
        "test_status": "not_evaluated",
        "test_policy": "none",
    }

    _json(output / "metrics.json", payload)
    _json(output / "threshold.json", threshold_payload)
    _json(output / "policy_top50.json", policy_payload)
    _json(output / "params.json", {"params": params, "booster_params": model.booster_.params})
    valid_predictions.to_parquet(output / "valid_predictions.parquet", index=False)
    selected.to_parquet(output / "top50_selected.parquet", index=False)
    importance_frame(model).to_csv(output / "feature_importance.csv", index=False)
    pd.DataFrame(
        [
            {"model": "C0_baseline", **{k: baseline_topk[k] for k in (
                "precision", "recall", "f1", "f0_5", "fp_per_day", "alerts_per_day",
                "cutoff_mean", "cutoff_min", "cutoff_max", "days_precision_ge_target",
            )}},
            {"model": str(config.get("id", "candidate")), **{k: topk[k] for k in (
                "precision", "recall", "f1", "f0_5", "fp_per_day", "alerts_per_day",
                "cutoff_mean", "cutoff_min", "cutoff_max", "days_precision_ge_target",
            )}},
        ]
    ).to_csv(output / "comparison.csv", index=False)

    model_path = output / "model.joblib"
    joblib.dump(model, model_path)
    manifest = {
        "id": payload["id"],
        "generated_at": payload["generated_at"],
        "git_commit": _git_commit(),
        "package_versions": _package_versions(),
        "config_sha256": config["_sha256"],
        "baseline_run": str(baseline_run),
        "baseline_model_sha256": _sha256(baseline_model_dir / "model.joblib"),
        "baseline_predictions_sha256": _sha256(baseline_predictions_path),
        "dataset_sha256": _sha256(dataset_path),
        "model_sha256": _sha256(model_path),
        "valid_predictions_sha256": _sha256(output / "valid_predictions.parquet"),
        "feature_columns": feature_columns,
        "params": params,
        "best_iteration": payload["best_iteration"],
        "early_stopping_rounds": early_stopping_rounds,
    }
    _json(output / "run_manifest.json", manifest)
    return payload


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Jalankan satu konfigurasi tuning LightGBM")
    parser.add_argument("--config", required=True, help="berkas YAML konfigurasi tuning")
    parser.add_argument("--force", action="store_true", help="timpa folder output")
    args = parser.parse_args(argv)
    try:
        payload = run(args.config, force=args.force)
    except (TuningError, FileNotFoundError, KeyError, ValueError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    print(json.dumps(
        {
            "id": payload["id"],
            "status": payload["status"],
            "best_iteration": payload["best_iteration"],
            "topk_precision": payload["valid"]["topk"]["precision"],
            "topk_recall": payload["valid"]["topk"]["recall"],
            "topk_fp_per_day": payload["valid"]["topk"]["fp_per_day"],
            "precision_at_recall": (
                None
                if payload["valid"]["precision_at_recall"] is None
                else payload["valid"]["precision_at_recall"]["precision"]
            ),
            "delta": payload["delta"],
            "gate": payload["gate"],
        },
        indent=2,
        ensure_ascii=False,
    ))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
