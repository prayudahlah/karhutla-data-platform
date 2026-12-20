"""Sinkronkan run MLflow lokal (mlruns) ke server MLflow dan lengkapi versi.

Script ini idempotent berdasarkan tag ``source_local_run_id``: run yang sudah
ada di server tidak diduplikasi. Dipakai untuk bukti F-11 agar eksperimen yang
sudah ada dapat dibuka dan dibandingkan di UI MLflow tanpa retrain ulang.

Contoh:
    python scripts/sync_mlflow_experiments.py --json-out out.json
"""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
from pathlib import Path
from typing import Any

import yaml

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_RUN_IDS = (
    "13d6b2aba967415c83e4ed5dd395582c",  # lr-t3-c10 (LR baseline 29 fitur)
    "5594d7c3db2f4606ada52874d76dc08e",  # lgbm-t3-vif (LightGBM 29 fitur)
)
DEFAULT_TRACKING_URI = "http://127.0.0.1:15000"
DEFAULT_EXPERIMENT = "karhutla-hotspot-risk"


def _git_head() -> str:
    try:
        return subprocess.check_output(
            ["git", "rev-parse", "HEAD"], cwd=ROOT, text=True, stderr=subprocess.DEVNULL
        ).strip()
    except Exception:  # noqa: BLE001
        return ""


def _find_run_dir(local_root: Path, run_id: str) -> Path:
    for experiment_dir in local_root.iterdir():
        candidate = experiment_dir / run_id
        if candidate.is_dir() and (candidate / "meta.yaml").is_file():
            return candidate
    raise FileNotFoundError(f"Run lokal {run_id} tidak ditemukan di {local_root}")


def _read_text_dir(path: Path) -> dict[str, str]:
    values: dict[str, str] = {}
    if path.is_dir():
        for item in path.iterdir():
            if item.is_file():
                values[item.name] = item.read_text(encoding="utf-8", errors="replace").strip()
    return values


def _read_metrics_dir(path: Path) -> dict[str, float]:
    metrics: dict[str, float] = {}
    if path.is_dir():
        for item in path.iterdir():
            if item.is_file():
                try:
                    metrics[item.name] = float(item.read_text(encoding="utf-8").split()[1])
                except (ValueError, IndexError):
                    continue
    return metrics


def read_local_run(local_root: Path, run_id: str) -> dict[str, Any]:
    run_dir = _find_run_dir(local_root, run_id)
    meta = yaml.safe_load((run_dir / "meta.yaml").read_text(encoding="utf-8")) or {}
    params = _read_text_dir(run_dir / "params")
    metrics = _read_metrics_dir(run_dir / "metrics")
    tags = _read_text_dir(run_dir / "tags")
    artifacts: list[Path] = []
    artifact_root = run_dir / "artifacts"
    if artifact_root.is_dir():
        artifacts = sorted(path for path in artifact_root.rglob("*") if path.is_file())
    metrics_payload: dict[str, Any] = {}
    metrics_json = artifact_root / "metrics.json"
    if metrics_json.is_file():
        try:
            metrics_payload = json.loads(metrics_json.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            metrics_payload = {}
    return {
        "local_run_id": run_id,
        "run_name": meta.get("run_name") or run_id,
        "status": meta.get("status"),
        "params": params,
        "metrics": metrics,
        "tags": tags,
        "metrics_payload": metrics_payload,
        "artifact_files": [str(path.relative_to(artifact_root)) for path in artifacts],
        "artifacts_root": artifact_root,
    }


def build_version_tags(
    local_run: dict[str, Any],
    *,
    sync_git_commit: str,
) -> dict[str, str]:
    tags = local_run.get("tags") or {}
    metrics_payload = local_run.get("metrics_payload") or {}
    test_window = metrics_payload.get("test_window") or []
    test_window_text = (
        f"{test_window[0]}/{test_window[1]}"
        if isinstance(test_window, list) and len(test_window) >= 2
        else str(test_window or "")
    )
    label_fp = str(
        tags.get("label_fingerprint")
        or metrics_payload.get("label_fingerprint")
        or ""
    )
    manifest_hash = str(
        tags.get("manifest_hash") or metrics_payload.get("manifest_hash") or ""
    )
    code_version = str(
        tags.get("git_commit") or metrics_payload.get("git_commit") or ""
    )
    freeze_id = str(tags.get("freeze_id") or metrics_payload.get("freeze_id") or "unfrozen")
    dataset_parts = [
        f"label_fingerprint={label_fp}" if label_fp else "",
        f"manifest_hash={manifest_hash}" if manifest_hash else "",
        f"label_rule={metrics_payload.get('label_rule', '')}",
        f"label_horizon_days={metrics_payload.get('label_horizon_days', '')}",
        f"grid_deg={metrics_payload.get('grid_deg', '')}",
    ]
    dataset_version = ";".join(
        part for part in dataset_parts if part and not part.endswith("=")
    )
    return {
        "source_local_run_id": local_run["local_run_id"],
        "code_version": code_version,
        "dataset_version": dataset_version,
        "test_window": test_window_text,
        "model_version": f"{local_run['run_name']}@{freeze_id}@{local_run['local_run_id'][:12]}",
        "sync_script_git_commit": sync_git_commit,
    }


def compare_runs(runs: list[dict[str, Any]]) -> dict[str, Any]:
    if len(runs) < 2:
        raise ValueError("Butuh minimal dua run untuk dibandingkan")
    keys = (
        "test_pr_auc",
        "test_roc_auc",
        "test_f1",
        "test_brier",
        "test_rows",
        "test_positives",
        "valid_pr_auc",
    )
    table: dict[str, dict[str, float | None]] = {}
    for metric in keys:
        row: dict[str, float | None] = {}
        for run in runs:
            value = (run.get("metrics") or {}).get(metric)
            row[str(run.get("run_name") or run.get("local_run_id"))] = (
                float(value) if value is not None else None
            )
        table[metric] = row
    first, second = runs[0], runs[1]
    deltas = {
        metric: (
            None
            if (first["metrics"].get(metric) is None or second["metrics"].get(metric) is None)
            else round(
                float(second["metrics"][metric]) - float(first["metrics"][metric]),
                6,
            )
        )
        for metric in ("test_pr_auc", "test_roc_auc", "test_f1", "test_brier")
    }
    same_test_set = all(
        run["metrics"].get("test_rows") == first["metrics"].get("test_rows")
        and run["metrics"].get("test_positives") == first["metrics"].get("test_positives")
        and (run.get("version_tags") or {}).get("test_window")
        == (first.get("version_tags") or {}).get("test_window")
        for run in runs
    )
    return {"table": table, "deltas_second_minus_first": deltas, "same_test_set": same_test_set}



def _register_model(
    client: Any, local_run: dict[str, Any], server_run: str
) -> dict[str, Any] | None:
    """Daftarkan artifact model ke MLflow Model Registry secara idempotent."""
    model_type = str((local_run.get("params") or {}).get("model") or "").lower()
    artifact_files = local_run.get("artifact_files") or []
    model_artifact = None
    if model_type == "lr" and "pipeline.joblib" in artifact_files:
        model_artifact = "pipeline.joblib"
    elif "model.joblib" in artifact_files:
        model_artifact = "model.joblib"
    else:
        model_artifact = next((f for f in artifact_files if f.endswith(".joblib")), None)
    if not model_artifact or model_type not in {"lr", "lgbm"}:
        return None
    name = f"karhutla-hotspot-cell-fire-{model_type}"
    try:
        client.get_registered_model(name)
    except Exception:  # noqa: BLE001 - model registry belum ada
        client.create_registered_model(name)
    existing = client.search_model_versions(f"name='{name}'")
    by_run = [item for item in existing if item.run_id == server_run]
    if by_run:
        version = by_run[0]
    else:
        version = client.create_model_version(
            name=name,
            source=f"runs:/{server_run}/{model_artifact}",
            run_id=server_run,
            description=f"Sync lokal {local_run['local_run_id']}",
        )
    client.set_tag(server_run, "registered_model_name", name)
    client.set_tag(server_run, "registered_model_version", str(version.version))
    return {
        "run_name": local_run["run_name"],
        "registered_model_name": name,
        "version": str(version.version),
        "run_id": server_run,
        "source": version.source,
        "status": version.status,
    }

def _sync_one(
    client: Any,
    experiment_id: str,
    local_run: dict[str, Any],
    version_tags: dict[str, str],
) -> dict[str, Any]:
    existing = client.search_runs(
        [experiment_id],
        filter_string=f"tags.source_local_run_id = '{local_run['local_run_id']}'",
        max_results=1,
    )
    if existing:
        server_run = existing[0].info.run_id
        created = False
    else:
        server_run = client.create_run(
            experiment_id,
            run_name=local_run["run_name"],
            tags={**local_run["tags"], **version_tags},
        ).info.run_id
        created = True
    for key, value in local_run["params"].items():
        client.log_param(server_run, key, value)
    for key, value in local_run["metrics"].items():
        client.log_metric(server_run, key, value)
    combined_tags = {
        **local_run["tags"],
        **version_tags,
        "artifact_checksums": json.dumps(
            {
                rel: hashlib.sha256((local_run["artifacts_root"] / rel).read_bytes()).hexdigest()
                for rel in local_run["artifact_files"]
            },
            sort_keys=True,
        ),
    }
    for key, value in combined_tags.items():
        client.set_tag(server_run, key, str(value))
    uploaded = []
    for rel in local_run["artifact_files"]:
        source = local_run["artifacts_root"] / rel
        artifact_path = str(Path(rel).parent).replace("\\", "/")
        if artifact_path in {"", "."}:
            artifact_path = None
        client.log_artifact(server_run, str(source), artifact_path=artifact_path)
        uploaded.append(rel)
    client.set_terminated(server_run, status="FINISHED")
    return {
        "local_run_id": local_run["local_run_id"],
        "server_run_id": server_run,
        "created": created,
        "run_name": local_run["run_name"],
        "version_tags": version_tags,
        "artifact_files": uploaded,
        "registry": _register_model(client, local_run, server_run),
    }


def sync_experiments(
    *,
    local_root: Path,
    tracking_uri: str,
    experiment_name: str,
    local_run_ids: list[str],
) -> dict[str, Any]:
    import mlflow
    from mlflow.tracking import MlflowClient

    mlflow.set_tracking_uri(tracking_uri)
    client = MlflowClient(tracking_uri=tracking_uri)
    experiment = client.get_experiment_by_name(experiment_name)
    if experiment is None:
        experiment_id = client.create_experiment(experiment_name)
    else:
        experiment_id = experiment.experiment_id
    sync_commit = _git_head()
    local_runs = [read_local_run(local_root, run_id) for run_id in local_run_ids]
    for run in local_runs:
        run["version_tags"] = build_version_tags(run, sync_git_commit=sync_commit)
    synced = [_sync_one(client, experiment_id, run, run["version_tags"]) for run in local_runs]
    registry = [item["registry"] for item in synced if item.get("registry")]
    comparison = compare_runs(local_runs)
    return {
        "experiment": {"name": experiment_name, "id": experiment_id},
        "tracking_uri": tracking_uri,
        "sync_script_git_commit": sync_commit,
        "runs": [
            {
                "local_run_id": run["local_run_id"],
                "server_run_id": item["server_run_id"],
                "run_name": run["run_name"],
                "params": run["params"],
                "metrics": run["metrics"],
                "version_tags": run["version_tags"],
                "artifact_files": item["artifact_files"],
                "created": item["created"],
                "registry": item.get("registry"),
            }
            for run, item in zip(local_runs, synced, strict=True)
        ],
        "registry": registry,
        "comparison": comparison,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Sync local MLflow runs to server")
    parser.add_argument("--local-root", type=Path, default=ROOT / "mlruns")
    parser.add_argument("--tracking-uri", default=DEFAULT_TRACKING_URI)
    parser.add_argument("--experiment", default=DEFAULT_EXPERIMENT)
    parser.add_argument("--local-run-id", action="append", dest="run_ids")
    parser.add_argument("--json-out", type=Path)
    args = parser.parse_args()
    result = sync_experiments(
        local_root=args.local_root,
        tracking_uri=args.tracking_uri,
        experiment_name=args.experiment,
        local_run_ids=args.run_ids or list(DEFAULT_RUN_IDS),
    )
    text = json.dumps(result, indent=2, ensure_ascii=False, default=str)
    if args.json_out:
        args.json_out.parent.mkdir(parents=True, exist_ok=True)
        args.json_out.write_text(text + "\n", encoding="utf-8")
    print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
