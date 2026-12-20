import { useEffect } from "react";
import { fmtDate, nf1 } from "../api";
import { RISK_TIER_META, horizonMeta } from "../prediction";

const nf2 = new Intl.NumberFormat("id-ID", { maximumFractionDigits: 2 });

function valueOrDash(value) {
  if (value === null || value === undefined || value === "") return "—";
  return String(value);
}

function Row({ label, value }) {
  return (
    <div className="peta-detail-row">
      <span>{label}</span>
      <b>{valueOrDash(value)}</b>
    </div>
  );
}

export default function PredictionDetailCard({ cell, meta, onClose }) {
  useEffect(() => {
    const onKey = (event) => {
      if (event.key === "Escape") onClose?.();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);

  if (!cell) return null;

  const score = Number(cell.risk_score);
  const scorePct = Number.isFinite(score) ? score * 100 : null;
  const tier = RISK_TIER_META[cell.risk_tier] || null;
  const horizon = cell.horizon_days ?? meta?.horizon_days ?? 0;
  const horizonInfo = horizonMeta(horizon);
  const dateLabel = cell.date
    ? fmtDate(cell.date)
    : meta?.date
      ? fmtDate(meta.date)
      : "—";
  const targetLabel = cell.target_date
    ? fmtDate(cell.target_date)
    : meta?.target_date
      ? fmtDate(meta.target_date)
      : "—";
  const windowLabel =
    Number(horizon) === 2 && dateLabel !== "—" && targetLabel !== "—"
      ? `${dateLabel} – ${targetLabel}`
      : dateLabel;
  const lat = Number(cell.cell_lat);
  const lon = Number(cell.cell_lon);

  return (
    <aside
      className="peta-detail-card peta-prediction-detail"
      role="dialog"
      aria-label={`Detail prediksi sel ${cell.cell_id || ""}`}
    >
      <div className="peta-detail-head">
        <div>
          <div className="peta-detail-kicker">Detail sel prediksi</div>
          <h2>{cell.province || "Tanpa provinsi"}</h2>
          <p>
            Sel <span className="mono">{valueOrDash(cell.cell_id)}</span> ·{" "}
            {horizonInfo.shortLabel}
          </p>
        </div>
        <button
          className="peta-detail-close"
          type="button"
          aria-label="Tutup detail prediksi"
          onClick={onClose}
        >
          &times;
        </button>
      </div>

      <div className="peta-detail-body">
        <section className="peta-detail-section">
          <div className="peta-detail-section-head">
            <h3>Skor risiko</h3>
            {tier ? (
              <span
                className="peta-detail-pill"
                style={{ background: tier.color, color: "#1a0e04" }}
              >
                {tier.label}
              </span>
            ) : null}
          </div>
          <div className="peta-detail-main">
            {scorePct === null ? "—" : nf1.format(scorePct)} <small>%</small>
            <span>Skor risiko relatif model</span>
          </div>
          <p className="peta-detail-advice">
            Skor 0–100% adalah penilaian relatif model pada sel grid 0,25°, bukan
            kepastian kejadian.{" "}
            {Number(horizon) === 2
              ? "Risiko 3 hari D–D+2 mencakup hari D, bukan early warning murni."
              : "Same-day (D) memprediksi risiko pada hari D."}
          </p>
          <div className="peta-detail-grid">
            <Row label="Jenis prediksi" value={horizonInfo.label} />
            <Row label="Tingkat risiko" value={tier?.label || cell.risk_tier} />
            <Row label="Status" value={cell.status} />
            <Row label="Tanggal prediksi" value={dateLabel} />
            <Row
              label={Number(horizon) === 2 ? "Jendela D–D+2" : "Tanggal target"}
              value={Number(horizon) === 2 ? windowLabel : targetLabel}
            />
            <Row label="Model version" value={cell.model_version || meta?.model_version} />
            <Row label="Input record ID" value={cell.input_record_id} />
            <Row label="Predicted at" value={cell.predicted_at} />
            <Row
              label="Koordinat"
              value={
                Number.isFinite(lat) && Number.isFinite(lon)
                  ? `${nf2.format(lat)}, ${nf2.format(lon)}`
                  : "—"
              }
            />
          </div>
        </section>
      </div>

      <div className="peta-detail-foot">
        <p className="peta-detail-note">
          Prediksi risiko ML · data indikatif, bukan peringatan resmi.
        </p>
      </div>
    </aside>
  );
}
