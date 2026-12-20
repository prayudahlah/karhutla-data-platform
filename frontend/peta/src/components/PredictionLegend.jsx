import { RISK_TIERS } from "../prediction";

export default function PredictionLegend() {
  return (
    <div className="peta-legend-wrap">
      <div className="peta-legend peta-legend-prediction" aria-label="Legenda risiko prediksi">
        <strong>Risiko prediksi</strong>
        {RISK_TIERS.map((tier) => (
          <span className="peta-pred-legend-row" key={tier.key}>
            <i style={{ background: tier.color }} />
            <b>{tier.label}</b>
            <small>{tier.hint}</small>
          </span>
        ))}
        <em>
          Warna = tingkat risiko · ukuran = skor relatif 0–100%. Klik tingkat di
          panel untuk menyaring peta.
        </em>
      </div>
    </div>
  );
}
