from __future__ import annotations

from common.job_metrics import record_job_metrics


def test_record_job_metrics_writes_prometheus_textfile(tmp_path) -> None:
    target = record_job_metrics(
        job="ml-inference-daily",
        status="success",
        duration_seconds=1.25,
        rows=42,
        model_version="cell-risk-3d/v1",
        path=tmp_path,
    )

    text = target.read_text(encoding="utf-8")
    assert target.name == "prefect_job_ml_inference_daily.prom"
    assert 'prefect_job_status{job="ml-inference-daily"} 1' in text
    assert 'prefect_job_duration_seconds{job="ml-inference-daily"} 1.250000' in text
    assert 'prefect_job_rows{job="ml-inference-daily"} 42' in text
    assert 'prefect_job_error_rows{job="ml-inference-daily"} 0' in text
    assert 'prefect_model_info{job="ml-inference-daily",model_version="cell-risk-3d/v1"} 1' in text


def test_record_job_metrics_marks_failed_job_zero(tmp_path) -> None:
    target = record_job_metrics(
        job="gold-daily",
        status="failed",
        duration_seconds=0.1,
        path=tmp_path,
    )

    text = target.read_text(encoding="utf-8")
    assert 'prefect_job_status{job="gold-daily"} 0' in text
