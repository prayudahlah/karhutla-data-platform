from __future__ import annotations

import json
from datetime import date
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
import pytest

from ml.config import MLSettings
from ml.predict import (
    InferenceError,
    ModelBundle,
    align_features,
    build_output,
    load_cell_daily_features,
    load_model_bundle,
    load_same_day_features,
    run_inference,
    write_predictions,
)


class _FakeBooster:
    pandas_categorical = [["Aceh", "Bali"]]


class _FakeModel:
    feature_name_ = ("a", "province")

    def __init__(self) -> None:
        self.booster_ = _FakeBooster()

    def predict_proba(self, frame: pd.DataFrame) -> np.ndarray:
        positive = np.linspace(0.1, 0.9, len(frame))
        return np.column_stack([1.0 - positive, positive])


def _bundle(**overrides: object) -> ModelBundle:
    defaults: dict[str, object] = {
        "model": _FakeModel(),
        "feature_columns": ("a", "province"),
        "categorical_columns": ("province",),
        "categorical_levels": {"province": ("Aceh", "Bali")},
        "threshold_high": 0.7,
        "threshold_medium": 0.4,
        "model_version": "run-1/lgbm",
        "prediction_horizon_days": 0,
        "feature_source": "gold_features",
        "model_status": "candidate",
    }
    defaults.update(overrides)
    return ModelBundle(**defaults)  # type: ignore[arg-type]


def _write_partition(root: Path, day: date, frame: pd.DataFrame) -> None:
    partition = root / f"date={day.isoformat()}"
    partition.mkdir(parents=True)
    frame.to_parquet(partition / "part-00000.parquet", index=False)


def _feature_settings(tmp_path: Path) -> MLSettings:
    return MLSettings(
        feature_cell_root=tmp_path / "cell",
        feature_province_root=tmp_path / "context",
    )


def _write_features(tmp_path: Path, day: date) -> None:
    cell = pd.DataFrame(
        {
            "cell_id": ["c1", "c2"],
            "province": ["Aceh", "Bali"],
            "date": [day, day],
            "center_lat": [1.0, 2.0],
            "center_lon": [3.0, 4.0],
            "a": [10.0, 20.0],
            "label": [0, 1],
            "label_complete": [True, True],
        }
    )
    context = pd.DataFrame(
        {
            "province": ["Aceh", "Bali"],
            "date": [day, day],
            "b": [100.0, 200.0],
        }
    )
    _write_partition(tmp_path / "cell", day, cell)
    _write_partition(tmp_path / "context", day, context)


def test_align_features_uses_model_order_and_categories() -> None:
    frame = pd.DataFrame({"province": ["Bali", "Aceh"], "a": [1, 2]})

    aligned = align_features(frame, _bundle())

    assert list(aligned.columns) == ["a", "province"]
    assert aligned["a"].dtype == "float64"
    assert aligned["province"].cat.categories.tolist() == ["Aceh", "Bali"]
    assert aligned["province"].cat.codes.tolist() == [1, 0]


def test_align_features_rejects_missing_column() -> None:
    frame = pd.DataFrame({"province": ["Aceh"], "a": [1]})
    bundle = _bundle(feature_columns=("a", "province", "hilang"))

    with pytest.raises(InferenceError, match="hilang"):
        align_features(frame, bundle)


def test_align_features_rejects_unknown_province() -> None:
    frame = pd.DataFrame({"province": ["Jakarta"], "a": [1]})

    with pytest.raises(InferenceError, match="tidak dikenal"):
        align_features(frame, _bundle())


def test_align_features_can_map_unknown_province_to_null() -> None:
    frame = pd.DataFrame({"province": ["Jakarta"], "a": [1]})

    aligned = align_features(frame, _bundle(), allow_unknown_category=True)

    assert aligned["province"].isna().all()


def test_build_output_schema_and_tiers() -> None:
    frame = pd.DataFrame(
        {
            "cell_id": ["c1", "c2", "c3"],
            "province": ["Aceh", "Bali", "Aceh"],
            "center_lat": [1.0, 2.0, 3.0],
            "center_lon": [4.0, 5.0, 6.0],
        }
    )
    scores = np.array([0.1, 0.5, 0.8])

    output = build_output(
        frame,
        scores,
        _bundle(prediction_horizon_days=2),
        date(2026, 9, 30),
    )

    assert list(output.columns) == [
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
    ]
    assert output["date"].iloc[0] == date(2026, 9, 30)
    assert output["target_date"].iloc[0] == date(2026, 10, 2)
    assert output["horizon_days"].iloc[0] == 2
    assert output["risk_tier"].tolist() == ["rendah", "sedang", "tinggi"]
    assert output["predicted_at"].dt.tz is None
    assert output["status"].tolist() == ["success", "success", "success"]
    assert output["input_record_id"].tolist() == [
        "c1|2026-09-30",
        "c2|2026-09-30",
        "c3|2026-09-30",
    ]


def test_write_predictions_is_idempotent(tmp_path: Path) -> None:
    frame = pd.DataFrame(
        {
            "cell_id": ["c1", "c2"],
            "province": ["Aceh", "Bali"],
            "center_lat": [1.0, 2.0],
            "center_lon": [3.0, 4.0],
        }
    )
    bundle = _bundle()
    output = build_output(frame, np.array([0.2, 0.8]), bundle, date(2026, 9, 30))

    first = write_predictions(
        output,
        root=tmp_path,
        prediction_date=date(2026, 9, 30),
        bundle=bundle,
    )
    second = write_predictions(
        output,
        root=tmp_path,
        prediction_date=date(2026, 9, 30),
        bundle=bundle,
    )

    partition = tmp_path / "date=2026-09-30"
    assert partition.is_dir()
    assert len(list(partition.glob("*.parquet"))) == 1
    assert len(list(tmp_path.glob("date=*"))) == 1
    assert first["rows"] == second["rows"] == 2
    assert first["tier_counts"] == {"rendah": 1, "tinggi": 1}
    assert (tmp_path / "_manifests" / "date=2026-09-30-h0.json").is_file()
    stored = pd.read_parquet(partition)
    assert len(stored) == 2


def test_load_model_bundle_reads_metadata(tmp_path: Path) -> None:
    model_dir = tmp_path / "run-1" / "lgbm"
    model_dir.mkdir(parents=True)
    joblib.dump(_FakeModel(), model_dir / "model.joblib")
    (model_dir / "metrics.json").write_text(
        json.dumps({"feature_columns": ["a", "province"]}),
        encoding="utf-8",
    )
    (model_dir / "threshold.json").write_text(
        json.dumps({"selected": 0.6}),
        encoding="utf-8",
    )
    (model_dir / "inference.json").write_text(
        json.dumps(
            {
                "prediction_horizon_days": 0,
                "categorical_columns": ["province"],
                "model_status": "candidate",
            }
        ),
        encoding="utf-8",
    )

    bundle = load_model_bundle(model_dir)

    assert bundle.feature_columns == ("a", "province")
    assert bundle.categorical_levels["province"] == ("Aceh", "Bali")
    assert bundle.threshold_high == 0.6
    assert bundle.threshold_medium == pytest.approx(0.36)
    assert bundle.model_version == "run-1/lgbm"
    assert bundle.prediction_horizon_days == 0


def test_load_same_day_features_joins_context_and_drops_labels(tmp_path: Path) -> None:
    day = date(2026, 9, 30)
    _write_features(tmp_path, day)

    merged = load_same_day_features(day, _feature_settings(tmp_path))

    assert len(merged) == 2
    assert "b" in merged.columns
    assert "label" not in merged.columns
    assert "label_complete" not in merged.columns
    assert merged["province"].tolist() == ["Aceh", "Bali"]


def test_load_same_day_features_rejects_missing_date(tmp_path: Path) -> None:
    _write_features(tmp_path, date(2026, 9, 30))

    with pytest.raises(InferenceError, match="tidak ada"):
        load_same_day_features(date(2026, 10, 1), _feature_settings(tmp_path))


def test_run_inference_rejects_non_same_day_model(tmp_path: Path) -> None:
    model_dir = tmp_path / "model"
    model_dir.mkdir()
    joblib.dump(_FakeModel(), model_dir / "model.joblib")
    (model_dir / "metrics.json").write_text(
        json.dumps({"feature_columns": ["a", "province"]}),
        encoding="utf-8",
    )
    (model_dir / "threshold.json").write_text(
        json.dumps({"selected": 0.6}),
        encoding="utf-8",
    )
    (model_dir / "inference.json").write_text(
        json.dumps(
            {
                "prediction_horizon_days": 2,
                "feature_source": "unknown",
                "categorical_columns": ["province"],
            }
        ),
        encoding="utf-8",
    )

    with pytest.raises(InferenceError, match="belum tersedia"):
        run_inference(
            model_dir=model_dir,
            prediction_date=date(2026, 9, 30),
            output_root=tmp_path / "predictions",
            settings=_feature_settings(tmp_path),
        )


def test_run_inference_writes_partition(tmp_path: Path) -> None:
    day = date(2026, 9, 30)
    _write_features(tmp_path, day)
    model_dir = tmp_path / "model"
    model_dir.mkdir()
    joblib.dump(_FakeModel(), model_dir / "model.joblib")
    (model_dir / "metrics.json").write_text(
        json.dumps({"feature_columns": ["a", "province"]}),
        encoding="utf-8",
    )
    (model_dir / "threshold.json").write_text(
        json.dumps({"selected": 0.6}),
        encoding="utf-8",
    )
    output_root = tmp_path / "predictions"

    summary = run_inference(
        model_dir=model_dir,
        prediction_date=day,
        output_root=output_root,
        settings=_feature_settings(tmp_path),
    )

    assert summary["rows"] == 2
    assert summary["written"] is True
    assert summary["date"] == "2026-09-30"
    assert summary["target_date"] == "2026-09-30"
    stored = pd.read_parquet(output_root / "date=2026-09-30" / "part-00000.parquet")
    assert len(stored) == 2
    assert stored["risk_score"].between(0, 1).all()

def test_load_cell_daily_features_adds_date_features(tmp_path: Path) -> None:
    day = date(2026, 9, 30)
    root = tmp_path / "data" / "gold" / "published" / "cell_daily"
    frame = pd.DataFrame(
        {
            "cell_id": ["c1"],
            "province": ["Aceh"],
            "date": [day],
            "cell_lat": [3.0],
            "cell_lon": [103.0],
            "hotspot_count": [4],
            "label_risk": [1],
            "label_complete": [True],
        }
    )
    _write_partition(root, day, frame)
    settings = MLSettings(gold_root=tmp_path / "data" / "gold")

    result = load_cell_daily_features(day, settings)

    assert len(result) == 1
    assert "doy_sin" in result.columns
    assert "doy_cos" in result.columns
    assert "month" in result.columns
    assert result.loc[0, "center_lat"] == 3.0
    assert result.loc[0, "center_lon"] == 103.0
    assert "label_risk" not in result.columns


class _FailingModel(_FakeModel):
    def predict_proba(self, frame: pd.DataFrame) -> np.ndarray:
        raise ValueError("fitur wajib hilang")


def test_run_inference_marks_missing_feature_rows_as_error(tmp_path: Path) -> None:
    day = date(2026, 9, 30)
    _write_features(tmp_path, day)
    model_dir = tmp_path / "model"
    model_dir.mkdir()
    joblib.dump(_FailingModel(), model_dir / "model.joblib")
    (model_dir / "metrics.json").write_text(
        json.dumps({"feature_columns": ["a", "province"]}),
        encoding="utf-8",
    )
    (model_dir / "threshold.json").write_text(
        json.dumps({"selected": 0.6}),
        encoding="utf-8",
    )
    output_root = tmp_path / "predictions"

    summary = run_inference(
        model_dir=model_dir,
        prediction_date=day,
        output_root=output_root,
        settings=_feature_settings(tmp_path),
    )

    assert summary["rows"] == 2
    assert summary["status_counts"] == {"error": 2}
    stored = pd.read_parquet(output_root / "date=2026-09-30" / "part-00000.parquet")
    assert stored["status"].tolist() == ["error", "error"]
    assert stored["risk_score"].isna().all()
    assert stored["input_record_id"].tolist() == [
        "c1|2026-09-30",
        "c2|2026-09-30",
    ]


def test_write_predictions_keeps_other_horizon(tmp_path: Path) -> None:
    day = date(2026, 9, 30)
    same_day = build_output(
        pd.DataFrame(
            {
                "cell_id": ["c1"],
                "province": ["Aceh"],
                "center_lat": [3.0],
                "center_lon": [103.0],
            }
        ),
        np.array([0.2]),
        _bundle(),
        day,
    )
    forecast = build_output(
        pd.DataFrame(
            {
                "cell_id": ["c2"],
                "province": ["Bali"],
                "center_lat": [4.0],
                "center_lon": [104.0],
            }
        ),
        np.array([0.8]),
        _bundle(prediction_horizon_days=2, feature_source="cell_daily"),
        day,
    )

    write_predictions(
        same_day,
        root=tmp_path,
        prediction_date=day,
        bundle=_bundle(),
    )
    write_predictions(
        forecast,
        root=tmp_path,
        prediction_date=day,
        bundle=_bundle(prediction_horizon_days=2, feature_source="cell_daily"),
    )

    stored = pd.read_parquet(tmp_path / "date=2026-09-30" / "part-00000.parquet")
    assert stored["horizon_days"].value_counts().to_dict() == {0: 1, 2: 1}
    assert (tmp_path / "_manifests" / "date=2026-09-30-h0.json").is_file()
    assert (tmp_path / "_manifests" / "date=2026-09-30-h2.json").is_file()
