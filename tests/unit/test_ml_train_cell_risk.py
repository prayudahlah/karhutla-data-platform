from __future__ import annotations

from datetime import date

import pandas as pd
import pytest

from ml.train_cell_risk import (
    FEATURE_COLUMNS,
    LABEL_COLUMNS,
    TrainingError,
    prepare_frame,
    split_temporal,
)


def _frame() -> pd.DataFrame:
    data = {column: 0.0 for column in FEATURE_COLUMNS}
    data.update(
        {
            "date": pd.to_datetime(["2026-09-01", "2026-09-02"]),
            "province": ["Aceh", "Aceh"],
            "weather_complete": [1, 1],
            "label_risk": [0, 1],
            "label_complete": [True, False],
            "label_hotspot_count": [0, 1],
            "label_window_end": pd.to_datetime(["2026-09-03", "2026-09-04"]),
            "gap_days_min": [1, 2],
        }
    )
    return pd.DataFrame(data)


def test_feature_set_excludes_labels_and_direct_tier_leakage() -> None:
    assert set(FEATURE_COLUMNS).isdisjoint(LABEL_COLUMNS)
    assert {"hotspot_kuat", "hotspot_sedang", "gap_days_min"}.isdisjoint(
        FEATURE_COLUMNS
    )


def test_prepare_frame_filters_incomplete_labels() -> None:
    prepared = prepare_frame(_frame())

    assert len(prepared) == 1
    assert prepared.iloc[0]["label_risk"] == 0
    assert str(prepared["province"].dtype) == "category"


def test_split_temporal_rejects_short_purge() -> None:
    frame = pd.DataFrame(
        {
            "date": pd.to_datetime(
                [
                    "2026-09-01",
                    "2026-09-12",
                    "2026-09-16",
                    "2026-09-20",
                    "2026-09-24",
                    "2026-09-28",
                ]
            ),
            "label_risk": [0, 1, 0, 1, 0, 1],
        }
    )

    with pytest.raises(TrainingError, match="minimal 3 hari"):
        split_temporal(
            frame,
            train_start=date(2026, 9, 1),
            train_end=date(2026, 9, 12),
            valid_start=date(2026, 9, 14),
            valid_end=date(2026, 9, 20),
            test_start=date(2026, 9, 24),
            test_end=date(2026, 9, 28),
        )
