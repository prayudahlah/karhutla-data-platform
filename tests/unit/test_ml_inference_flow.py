from __future__ import annotations

import os
from datetime import date
from pathlib import Path

import pytest

from flows.ml_inference import (
    InferencePipelineError,
    _iceberg_root,
    _published_root,
    discover_model_dirs,
    resolve_prediction_date,
)
from ml.config import MLSettings


def _make_model(root: Path, name: str) -> Path:
    model_dir = root / name
    model_dir.mkdir(parents=True)
    (model_dir / "model.joblib").write_bytes(b"model")
    return model_dir


def _settings(tmp_path: Path) -> MLSettings:
    return MLSettings(temporal_model_root=tmp_path / "models")


def test_discover_model_dirs_picks_latest_run(tmp_path: Path) -> None:
    older = tmp_path / "models" / "20261101T000000Z"
    newer = tmp_path / "models" / "20261130T000000Z"
    _make_model(older, "lgbm-temporal-29")
    _make_model(newer, "lgbm-temporal-29")
    _make_model(newer, "cell-risk-3d")
    os.utime(older, (1, 1))
    os.utime(newer, (2, 2))

    found = discover_model_dirs(_settings(tmp_path))

    assert [path.name for path in found] == ["lgbm-temporal-29", "cell-risk-3d"]
    assert all(path.parent == newer for path in found)


def test_discover_model_dirs_uses_explicit_run_id(tmp_path: Path) -> None:
    run = tmp_path / "models" / "run-1"
    _make_model(run, "lgbm-temporal-29")
    _make_model(tmp_path / "models" / "run-2", "cell-risk-3d")

    found = discover_model_dirs(_settings(tmp_path), run_id="run-1")

    assert [path.name for path in found] == ["lgbm-temporal-29"]


def test_discover_model_dirs_finds_sibling_cell_risk_root(tmp_path: Path) -> None:
    temporal = tmp_path / "models" / "temporal" / "20261122T072446Z"
    cell_risk = tmp_path / "models" / "cell-risk-3d" / "20261130T023327Z"
    _make_model(temporal, "lgbm-temporal-29")
    _make_model(cell_risk, "lgbm-cell-risk-3d")

    found = discover_model_dirs(MLSettings(temporal_model_root=tmp_path / "models" / "temporal"))

    assert found == [
        temporal / "lgbm-temporal-29",
        cell_risk / "lgbm-cell-risk-3d",
    ]


def test_discover_model_dirs_finds_lgbm_cell_risk_name(tmp_path: Path) -> None:
    run = tmp_path / "models" / "run-1"
    _make_model(run, "lgbm-cell-risk-3d")

    found = discover_model_dirs(_settings(tmp_path), run_id="run-1")

    assert [path.name for path in found] == ["lgbm-cell-risk-3d"]


def test_discover_model_dirs_can_mix_runs(tmp_path: Path) -> None:
    older = tmp_path / "models" / "20261101T000000Z"
    newer = tmp_path / "models" / "20261130T000000Z"
    _make_model(older, "cell-risk-3d")
    _make_model(newer, "lgbm-temporal-29")
    os.utime(older, (1, 1))
    os.utime(newer, (2, 2))

    found = discover_model_dirs(_settings(tmp_path))

    assert found == [newer / "lgbm-temporal-29", older / "cell-risk-3d"]


def test_discover_model_dirs_respects_explicit_paths(tmp_path: Path) -> None:
    first = _make_model(tmp_path / "a", "lgbm-temporal-29")
    second = _make_model(tmp_path / "b", "cell-risk-3d")

    found = discover_model_dirs(
        _settings(tmp_path), model_dirs=[str(first), str(second)]
    )

    assert found == [first, second]


def test_discover_model_dirs_rejects_missing_artifacts(tmp_path: Path) -> None:
    with pytest.raises(InferencePipelineError):
        discover_model_dirs(_settings(tmp_path), model_dirs=[str(tmp_path / "nope")])

    with pytest.raises(InferencePipelineError):
        discover_model_dirs(_settings(tmp_path))


def test_resolve_prediction_date_prefers_explicit_value(tmp_path: Path) -> None:
    settings = _settings(tmp_path)

    assert resolve_prediction_date(settings, "2026-11-30") == date(2026, 11, 30)
    assert resolve_prediction_date(settings, date(2026, 11, 29)) == date(2026, 11, 29)


def test_resolve_prediction_date_rejects_invalid(tmp_path: Path) -> None:
    with pytest.raises(InferencePipelineError):
        resolve_prediction_date(_settings(tmp_path), "30-11-2026")


def test_gold_and_iceberg_roots_follow_settings(tmp_path: Path) -> None:
    settings = MLSettings(gold_root=tmp_path / "gold")
    monkeypatch = pytest.MonkeyPatch()
    try:
        monkeypatch.delenv("GOLD_PUBLISH_ROOT", raising=False)
        monkeypatch.delenv("ICEBERG_ROOT", raising=False)
        assert _published_root(settings) == tmp_path / "gold" / "published"
        assert _iceberg_root(settings) == tmp_path / "gold" / "_iceberg"
    finally:
        monkeypatch.undo()


def test_inference_pipeline_wires_steps_in_order(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import flows.ml_inference as module

    calls: list[str] = []
    monkeypatch.setenv("GOLD_ROOT", str(tmp_path / "gold"))
    monkeypatch.delenv("GOLD_PUBLISH_ROOT", raising=False)
    monkeypatch.delenv("ICEBERG_ROOT", raising=False)
    monkeypatch.setattr(
        module,
        "publish_features",
        lambda settings: calls.append("features") or {"cell_rows": 5},
    )
    monkeypatch.setattr(
        module,
        "discover_model_dirs",
        lambda settings, run_id=None, model_dirs=None: [tmp_path / "m0", tmp_path / "m2"],
    )
    monkeypatch.setattr(
        module,
        "predict_horizon",
        lambda model_dir, day, output_root, settings: calls.append("predict")
        or {"model_version": Path(model_dir).name, "horizon_days": 0, "rows": 3},
    )
    monkeypatch.setattr(
        module,
        "publish_predictions",
        lambda day, settings, run_id: calls.append("publish") or [{"table": "x"}],
    )
    monkeypatch.setattr(
        module,
        "sync_serving",
        lambda settings: calls.append("sync") or {"gold_cell_daily": 1},
    )
    monkeypatch.setattr(
        module,
        "sync_garage_mirror",
        lambda day, settings: calls.append("garage") or {"iceberg": {}},
    )

    summary = module.inference_pipeline.fn(prediction_date="2026-11-30")

    assert calls == ["features", "predict", "predict", "publish", "sync", "garage"]
    assert summary["prediction_date"] == "2026-11-30"
    assert [model["model_version"] for model in summary["models"]] == ["m0", "m2"]
    assert summary["published"] is True
    assert summary["sync"] == {"gold_cell_daily": 1}
    assert summary["garage"] == {"iceberg": {}}


def test_inference_pipeline_can_skip_steps(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import flows.ml_inference as module

    monkeypatch.setenv("GOLD_ROOT", str(tmp_path / "gold"))
    monkeypatch.setattr(
        module,
        "discover_model_dirs",
        lambda settings, run_id=None, model_dirs=None: [tmp_path / "m0"],
    )
    monkeypatch.setattr(
        module,
        "predict_horizon",
        lambda model_dir, day, output_root, settings: {"model_version": "m0"},
    )

    summary = module.inference_pipeline.fn(
        prediction_date="2026-11-30",
        build_features=False,
        publish=False,
        sync=False,
    )

    assert summary["features"] is None
    assert summary["published"] is False
    assert summary["sync"] is None
