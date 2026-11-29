from __future__ import annotations

import hashlib
from pathlib import Path

import pandas as pd
import pytest

from ml import labeled_dataset
from ml.config import MLSettings
from ml.dataset import DatasetError, label_fingerprint, load_cell_day
from ml.labeled_dataset import (
    EXPECTED_LABEL_RULE_VERSION,
    label_rule_version,
    labeled_cell_fingerprint,
    labeled_label_fingerprint,
    load_labeled_cell_day,
)


def _frame() -> pd.DataFrame:
    frame = pd.DataFrame(
        {
            "cell_id": ["0010_0183", "0033_0076", "0034_0033"],
            "date": pd.to_datetime(["2026-09-23", "2026-09-23", "2026-09-23"]),
            "label": pd.array([1, 0, pd.NA], dtype="Int8"),
            "label_status": ["positive", "negative", "incomplete"],
            "label_complete": [True, True, False],
            "label_reason": ["primary_strong", "candidate_no_scar_match", "source_missing"],
            "label_rule_version": [EXPECTED_LABEL_RULE_VERSION] * 3,
            "fingerprint": [""] * 3,
            "n_hotspot": [2, 1, 1],
            "center_lat": [-8.375, -2.625, -2.375],
            "center_lon": [140.875, 114.125, 103.375],
        }
    )
    frame["fingerprint"] = labeled_cell_fingerprint(frame)
    return frame


def _write(tmp_path: Path, frame: pd.DataFrame) -> Path:
    path = tmp_path / "labeled"
    path.mkdir()
    frame.to_parquet(path / "part-00000.parquet", index=False)
    return path


def test_g2_01_valid_labeled_source(tmp_path: Path) -> None:
    loaded = load_labeled_cell_day(_write(tmp_path, _frame()))
    assert len(loaded) == 2
    assert loaded["label_status"].tolist() == ["positive", "negative"]


def test_g2_02_positive_and_g2_03_negative(tmp_path: Path) -> None:
    loaded = load_labeled_cell_day(_write(tmp_path, _frame()))
    assert loaded["label"].astype("int64").tolist() == [1, 0]
    assert loaded["label_status"].tolist() == ["positive", "negative"]


def test_g2_04_incomplete_is_excluded(tmp_path: Path) -> None:
    loaded = load_labeled_cell_day(_write(tmp_path, _frame()), require_complete=True)
    assert loaded["label_status"].eq("incomplete").sum() == 0
    assert loaded["label"].notna().all()


def test_g2_05_null_positive_is_rejected(tmp_path: Path) -> None:
    frame = _frame()
    frame.loc[0, "label"] = pd.NA
    with pytest.raises(DatasetError, match="tidak konsisten"):
        load_labeled_cell_day(_write(tmp_path, frame))


def test_g2_06_null_negative_is_rejected(tmp_path: Path) -> None:
    frame = _frame()
    frame.loc[1, "label"] = pd.NA
    with pytest.raises(DatasetError, match="tidak konsisten"):
        load_labeled_cell_day(_write(tmp_path, frame))


def test_g2_07_binary_incomplete_is_rejected(tmp_path: Path) -> None:
    frame = _frame()
    frame.loc[2, "label"] = 0
    with pytest.raises(DatasetError, match="tidak konsisten"):
        load_labeled_cell_day(_write(tmp_path, frame))


def test_g2_08_invalid_binary_label_is_rejected(tmp_path: Path) -> None:
    frame = _frame()
    frame.loc[0, "label"] = 2
    with pytest.raises(DatasetError, match="selain 0/1"):
        load_labeled_cell_day(_write(tmp_path, frame))


def test_unknown_label_status_is_rejected(tmp_path: Path) -> None:
    frame = _frame()
    frame.loc[0, "label_status"] = "unknown"
    with pytest.raises(DatasetError, match="tidak dikenal"):
        load_labeled_cell_day(_write(tmp_path, frame))


def test_g2_09_missing_required_column_is_rejected(tmp_path: Path) -> None:
    frame = _frame().drop(columns=["label_status"])
    with pytest.raises(DatasetError, match="kehilangan kolom"):
        load_labeled_cell_day(_write(tmp_path, frame))


def test_g2_10_missing_source_is_rejected(tmp_path: Path) -> None:
    with pytest.raises(DatasetError, match="Folder parquet"):
        load_labeled_cell_day(tmp_path / "missing")


def test_g2_11_and_g2_12_fingerprint_is_contractual_and_deterministic(tmp_path: Path) -> None:
    frame = _frame()
    loaded = load_labeled_cell_day(_write(tmp_path, frame), require_complete=False)
    assert len(loaded) == 3
    assert loaded["label"].isna().sum() == 1
    assert loaded["fingerprint"].str.fullmatch(r"[0-9a-f]{64}").all()

    first = labeled_label_fingerprint(loaded)
    shuffled = loaded.sample(frac=1.0, random_state=7)
    assert labeled_label_fingerprint(shuffled) == first

    ordered = loaded.sort_values(["cell_id", "date"], kind="stable")
    expected = hashlib.sha256(
        "\n".join(ordered["fingerprint"].astype(str)).encode("utf-8")
    ).hexdigest()
    assert first == expected


def test_g2_13_rule_version_is_exposed(tmp_path: Path) -> None:
    loaded = load_labeled_cell_day(_write(tmp_path, _frame()))
    assert label_rule_version(loaded) == EXPECTED_LABEL_RULE_VERSION


def _recompute_fingerprint(frame: pd.DataFrame) -> pd.DataFrame:
    result = frame.copy()
    result["fingerprint"] = labeled_cell_fingerprint(result)
    return result


def test_g2_21_source_and_training_fingerprint_scope(tmp_path: Path) -> None:
    full = load_labeled_cell_day(_write(tmp_path, _frame()), require_complete=False)
    complete = full.loc[full["label_complete"].astype(bool)].copy()
    source = labeled_label_fingerprint(full)
    training = labeled_label_fingerprint(complete)

    assert full.attrs["source_label_fingerprint"] == source
    assert full.attrs["training_label_fingerprint"] == training
    assert training == labeled_label_fingerprint(
        full.loc[full["label_complete"].astype(bool)]
    )
    assert source != training


def test_g2_22_complete_mutation_changes_both(tmp_path: Path) -> None:
    full = load_labeled_cell_day(_write(tmp_path, _frame()), require_complete=False)
    complete = full.loc[full["label_complete"].astype(bool)].copy()
    source_before = labeled_label_fingerprint(full)
    training_before = labeled_label_fingerprint(complete)

    changed = full.copy()
    changed.loc[0, "label_reason"] = "primary_strong_changed"
    changed = _recompute_fingerprint(changed)

    assert labeled_label_fingerprint(changed) != source_before
    changed_complete = changed.loc[changed["label_complete"].astype(bool)]
    assert labeled_label_fingerprint(changed_complete) != training_before


def test_g2_23_incomplete_mutation_changes_source_only(tmp_path: Path) -> None:
    full = load_labeled_cell_day(_write(tmp_path, _frame()), require_complete=False)
    complete = full.loc[full["label_complete"].astype(bool)].copy()
    source_before = labeled_label_fingerprint(full)
    training_before = labeled_label_fingerprint(complete)

    changed = full.copy()
    changed.loc[2, "label_reason"] = "source_missing_changed"
    changed = _recompute_fingerprint(changed)

    assert labeled_label_fingerprint(changed) != source_before
    changed_complete = changed.loc[changed["label_complete"].astype(bool)]
    assert labeled_label_fingerprint(changed_complete) == training_before


def test_g2_24_manifest_alias_and_counts(monkeypatch) -> None:
    captured: dict[str, object] = {}
    cells = _frame().drop(index=2).reset_index(drop=True)
    cells.attrs.update(
        {
            "source_label_fingerprint": "source-fp",
            "training_label_fingerprint": "training-fp",
            "rows_total": 3,
            "rows_complete": 2,
            "rows_excluded_incomplete": 1,
            "rows_positive": 1,
            "rows_negative": 1,
        }
    )

    monkeypatch.setattr(
        labeled_dataset,
        "load_labeled_cell_day",
        lambda root, require_complete: cells,
    )
    monkeypatch.setattr(
        labeled_dataset,
        "label_rule_version",
        lambda frame: EXPECTED_LABEL_RULE_VERSION,
    )

    def fake_prepare(frame, **kwargs):
        captured["kwargs"] = kwargs
        return "prepared"

    from ml import dataset as dataset_module

    monkeypatch.setattr(dataset_module, "prepare_dataset", fake_prepare)
    assert (
        dataset_module.prepare_from_settings(
            MLSettings(gold_labeled_root=Path("labeled-root")),
            include_context=False,
            min_train_rows=0,
        )
        == "prepared"
    )

    extra = captured["kwargs"]["extra_manifest"]
    assert extra["source_label_fingerprint"] == "source-fp"
    assert extra["training_label_fingerprint"] == "training-fp"
    assert extra["label_fingerprint"] == "training-fp"
    assert extra["rows_total"] == 3
    assert extra["rows_complete"] == 2
    assert extra["rows_excluded_incomplete"] == 1
    assert extra["rows_positive"] == 1
    assert extra["rows_negative"] == 1
    assert extra["label_rule_version"] == EXPECTED_LABEL_RULE_VERSION


def test_g2_14_legacy_loader_remains_compatible(tmp_path: Path) -> None:
    legacy = _frame().drop(
        columns=["label_status", "label_reason", "label_rule_version", "fingerprint"]
    )
    legacy = legacy.drop(index=2).reset_index(drop=True)
    loaded = load_cell_day(_write(tmp_path, legacy))
    assert len(loaded) == 2
    assert loaded["label"].astype("int64").tolist() == [1, 0]


def test_g2_15_legacy_fingerprint_is_stable() -> None:
    legacy = _frame().drop(
        columns=["label_status", "label_reason", "label_rule_version", "fingerprint"]
    )
    legacy = legacy.drop(index=2).reset_index(drop=True)
    first = label_fingerprint(legacy)
    second = label_fingerprint(legacy.sample(frac=1.0, random_state=3))
    assert first == second
    assert len(first) == 64


def test_g2_16_gold_source_uses_labeled(monkeypatch) -> None:
    captured: dict[str, object] = {}
    cells = _frame().drop(index=2).reset_index(drop=True)

    monkeypatch.setattr(
        labeled_dataset,
        "load_labeled_cell_day",
        lambda root, require_complete: cells,
    )
    monkeypatch.setattr(
        labeled_dataset,
        "labeled_label_fingerprint",
        lambda frame: "labeled-fp",
    )
    monkeypatch.setattr(
        labeled_dataset,
        "label_rule_version",
        lambda frame: EXPECTED_LABEL_RULE_VERSION,
    )

    def fake_prepare(frame, **kwargs):
        captured["frame"] = frame
        captured["kwargs"] = kwargs
        return "prepared"

    from ml import dataset as dataset_module

    monkeypatch.setattr(dataset_module, "prepare_dataset", fake_prepare)
    result = dataset_module.prepare_from_settings(
        MLSettings(gold_labeled_root=Path("labeled-root")),
        include_context=False,
        min_train_rows=0,
        feature_source="gold",
    )
    assert result == "prepared"
    assert captured["frame"] is cells
    assert captured["kwargs"]["extra_manifest"]["label_fingerprint"] == "labeled-fp"
    assert captured["kwargs"]["extra_manifest"]["label_rule_version"] == EXPECTED_LABEL_RULE_VERSION
    assert captured["kwargs"]["require_complete"] is True


def test_g2_17_feast_source_remains_feast(monkeypatch) -> None:
    from ml import dataset as dataset_module
    from ml import feast_dataset

    monkeypatch.setattr(
        feast_dataset,
        "prepare_from_feast",
        lambda settings, min_train_rows: "feast",
    )
    result = dataset_module.prepare_from_settings(
        MLSettings(),
        include_context=False,
        min_train_rows=0,
        feature_source="feast",
    )
    assert result == "feast"


def test_g2_18_old_gold_without_status_is_rejected(tmp_path: Path) -> None:
    legacy = _frame().drop(
        columns=["label_status", "label_reason", "label_rule_version", "fingerprint"]
    )
    legacy = legacy.drop(index=2).reset_index(drop=True)
    with pytest.raises(DatasetError, match="kehilangan kolom"):
        load_labeled_cell_day(_write(tmp_path, legacy))


def test_g2_19_incomplete_never_enters_training_target(tmp_path: Path) -> None:
    loaded = load_labeled_cell_day(_write(tmp_path, _frame()), require_complete=True)
    assert len(loaded) == 2
    assert loaded["label"].isna().sum() == 0
    assert loaded["label_status"].eq("incomplete").sum() == 0


def test_g2_20_grid_identity_is_preserved(tmp_path: Path) -> None:
    original = _frame()
    loaded = load_labeled_cell_day(_write(tmp_path, original), require_complete=False)
    assert loaded["cell_id"].tolist() == original["cell_id"].tolist()
    assert all(cell.count("_") == 1 and len(cell) == 9 for cell in loaded["cell_id"])


def test_default_labeled_root_is_new_path() -> None:
    assert MLSettings().gold_labeled_root == Path("data/gold/published/hotspot_cell_day_labeled")
