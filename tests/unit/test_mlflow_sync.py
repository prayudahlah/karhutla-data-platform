from __future__ import annotations

import json
from pathlib import Path

from scripts.sync_mlflow_experiments import build_version_tags, compare_runs, read_local_run


def _write_local_run(root: Path, run_id: str, *, run_name: str, pr_auc: float) -> None:
    run_dir = root / "123" / run_id
    for name in ("params", "metrics", "tags", "artifacts"):
        (run_dir / name).mkdir(parents=True)
    (run_dir / "meta.yaml").write_text(
        f"run_name: {run_name}\nstatus: 3\nexperiment_id: '123'\n", encoding="utf-8"
    )
    (run_dir / "params" / "model").write_text("lr", encoding="utf-8")
    (run_dir / "metrics" / "test_pr_auc").write_text(f"1 {pr_auc} 0\n", encoding="utf-8")
    (run_dir / "metrics" / "test_rows").write_text("1 5302 0\n", encoding="utf-8")
    (run_dir / "metrics" / "test_positives").write_text("1 635 0\n", encoding="utf-8")
    (run_dir / "tags" / "git_commit").write_text("abc123", encoding="utf-8")
    (run_dir / "tags" / "label_fingerprint").write_text("fp-1", encoding="utf-8")
    (run_dir / "tags" / "freeze_id").write_text("lr-2026-09", encoding="utf-8")
    (run_dir / "artifacts" / "metrics.json").write_text(
        json.dumps(
            {
                "test_window": ["2026-09-19", "2026-09-23"],
                "manifest_hash": "mh-1",
                "label_rule": "kuat+sedang",
                "label_horizon_days": 7,
                "grid_deg": 0.25,
            }
        ),
        encoding="utf-8",
    )


def test_read_local_run_and_build_version_tags(tmp_path: Path) -> None:
    _write_local_run(tmp_path, "run-a", run_name="lr-test", pr_auc=0.71)

    run = read_local_run(tmp_path, "run-a")
    tags = build_version_tags(run, sync_git_commit="sync-commit")

    assert run["run_name"] == "lr-test"
    assert run["metrics"]["test_pr_auc"] == 0.71
    assert run["artifact_files"] == ["metrics.json"]
    assert tags["source_local_run_id"] == "run-a"
    assert tags["code_version"] == "abc123"
    assert tags["test_window"] == "2026-09-19/2026-09-23"
    assert "label_fingerprint=fp-1" in tags["dataset_version"]
    assert tags["model_version"].startswith("lr-test@lr-2026-09@run-a")


def test_compare_runs_same_test_set_and_delta(tmp_path: Path) -> None:
    _write_local_run(tmp_path, "run-a", run_name="lr-test", pr_auc=0.70)
    _write_local_run(tmp_path, "run-b", run_name="lgbm-test", pr_auc=0.75)
    first = read_local_run(tmp_path, "run-a")
    second = read_local_run(tmp_path, "run-b")
    first["version_tags"] = build_version_tags(first, sync_git_commit="c")
    second["version_tags"] = build_version_tags(second, sync_git_commit="c")

    result = compare_runs([first, second])

    assert result["same_test_set"] is True
    assert result["table"]["test_pr_auc"] == {"lr-test": 0.7, "lgbm-test": 0.75}
    assert result["deltas_second_minus_first"]["test_pr_auc"] == 0.05
