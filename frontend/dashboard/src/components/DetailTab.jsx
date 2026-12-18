import { decimal, nf } from "../lib";
import TierWeeklyChart from "./TierWeeklyChart";
import FrpChart from "./FrpChart";
import DayStrip from "./DayStrip";

const TIERS = [
  { key: "tinggi", label: "Tinggi", color: "var(--ember)" },
  { key: "sedang", label: "Sedang", color: "var(--gold)" },
  { key: "rendah", label: "Rendah", color: "var(--green)" },
];

export default function DetailTab({ daily, predictions, modelVersion, start, end }) {
  const rows = predictions?.rows || [];
  const tierCounts = predictions?.tierCounts || null;
  const total = Number(predictions?.total ?? rows.length) || rows.length;
  const showing = rows.length;

  const counts = { tinggi: 0, sedang: 0, rendah: 0 };
  if (tierCounts) {
    TIERS.forEach((tier) => {
      counts[tier.key] = Number(tierCounts[tier.key] || 0);
    });
  } else {
    rows.forEach((row) => {
      const key = String(row.risk_tier || "").toLowerCase();
      if (counts[key] !== undefined) counts[key] += 1;
    });
  }

  const avgScore = showing
    ? rows.reduce((acc, row) => acc + (Number(row.risk_score) || 0), 0) / showing
    : 0;

  const byProvince = new Map();
  rows.forEach((row) => {
    if (!row.province) return;
    const entry = byProvince.get(row.province) || { high: 0, total: 0 };
    entry.total += 1;
    if (String(row.risk_tier).toLowerCase() === "tinggi") entry.high += 1;
    byProvince.set(row.province, entry);
  });
  const topProvince = [...byProvince.entries()]
    .sort((a, b) => b[1].high - a[1].high || b[1].total - a[1].total)[0];

  const rank = [...byProvince.entries()]
    .sort((a, b) => b[1].high - a[1].high || b[1].total - a[1].total)
    .slice(0, 5);

  const peak = daily.reduce(
    (acc, row) => (Number(row.hotspot_count) > Number(acc?.hotspot_count || 0) ? row : acc),
    null,
  );
  const avgDaily = daily.length
    ? daily.reduce((acc, row) => acc + (Number(row.hotspot_count) || 0), 0) / daily.length
    : 0;
  const peakFrp = daily.reduce(
    (acc, row) => Math.max(acc, Number(row.frp_sum) || 0),
    0,
  );

  return (
    <>
      <div className="tab-kpis">
        <div className="tab-kpi accent">
          <span className="kicker">Puncak harian</span>
          <b>{peak ? nf.format(peak.hotspot_count) : "—"}</b>
          <span>{peak ? `${peak.date}` : "—"}</span>
        </div>
        <div className="tab-kpi">
          <span className="kicker">Rata-rata harian</span>
          <b>{nf.format(Math.round(avgDaily))}</b>
          <span>hotspot / hari</span>
        </div>
        <div className="tab-kpi">
          <span className="kicker">Hari terdata</span>
          <b>{nf.format(daily.length)}</b>
          <span>hari dengan data</span>
        </div>
        <div className="tab-kpi">
          <span className="kicker">Puncak Σ FRP</span>
          <b>{nf.format(Math.round(peakFrp))}</b>
          <span>MW</span>
        </div>
        <div className="tab-kpi text">
          <span className="kicker">Kesiapan model</span>
          <b className="todo">{total ? "Aktif" : "Kosong"}</b>
          <span>{total ? "Prediksi tersedia" : "Belum ada prediction"}</span>
        </div>
      </div>

      <div className="dash-grid">
        <TierWeeklyChart daily={daily} start={start} end={end} />
        <FrpChart daily={daily} />
        <DayStrip daily={daily} start={start} end={end} />

        <article className="dash-panel span-7 dash-prediction">
          <div className="dash-head">
            <div>
              <div className="kicker">Prediksi</div>
              <h2 className="dash-title">Risiko D-D+2.</h2>
              <p className="dash-sub">
                {modelVersion ? `Model ${modelVersion}` : "Model belum tersedia"}
              </p>
            </div>
            <span className="dash-badge done">D+2</span>
          </div>

          <div className="pred-kpis">
            <div className="pred-kpi">
              <span className="kicker">Sel risiko tinggi</span>
              <b>{nf.format(counts.tinggi)}</b>
              <span>dari {nf.format(total)} sel</span>
            </div>
            <div className="pred-kpi">
              <span className="kicker">Provinsi tertinggi</span>
              <b>{topProvince ? topProvince[0] : "—"}</b>
              <span>{topProvince ? `${nf.format(topProvince[1].high)} sel tinggi` : "—"}</span>
            </div>
            <div className="pred-kpi">
              <span className="kicker">Rata-rata skor</span>
              <b>{showing ? decimal.format(avgScore) : "–"}</b>
              <span>{showing ? (total > showing ? "skor 0–1 · 1.000 teratas" : "skor 0–1") : "–"}</span>
            </div>
          </div>

          <div className="pred-tier">
            {TIERS.map((tier) => {
              const share = total ? (counts[tier.key] / total) * 100 : 0;
              return (
                <div className="pred-tier-row" key={tier.key}>
                  <span>{tier.label}</span>
                  <b>{nf.format(counts[tier.key])}</b>
                  <span className="pred-tier-track">
                    <i className={tier.key} style={{ width: `${share}%` }} />
                  </span>
                </div>
              );
            })}
          </div>

          {rank.length ? (
            <div className="rank-list">
              {rank.map(([name, entry]) => (
                <div className="rank-row" key={name}>
                  <span className="rank-name">{name}</span>
                  <span className="rank-val">
                    {nf.format(entry.high)}
                    <small>sel tinggi</small>
                  </span>
                </div>
              ))}
            </div>
          ) : (
            <p className="dash-empty">Belum ada baris prediksi untuk tanggal ini.</p>
          )}

          <p className="panel-note">
            {total > showing
              ? `Menampilkan ${nf.format(showing)} dari ${nf.format(total)} sel teratas. `
              : ""}
            {total
              ? "Klik Peta penuh untuk melihat sebaran spasial. Prediksi bersifat indikatif."
              : "Tabel risk_prediction_daily kosong di lingkungan ini; panel akan terisi setelah job inferensi dijalankan."}
          </p>
        </article>

        <article className="dash-panel span-5">
          <div className="dash-head">
            <div>
              <div className="kicker">Kesiapan</div>
              <h2 className="dash-title">Menuju prediksi.</h2>
              <p className="dash-sub">Checklist integrasi ML</p>
            </div>
            <span className="dash-badge done">{total ? "Aktif" : "Kosong"}</span>
          </div>
          <ul className="readiness-list">
            <li>
              <span>Model artifact</span>
              <b className="status done">{modelVersion || "Belum ada"}</b>
            </li>
            <li>
              <span>
                Endpoint <span className="mono">/predictions/daily</span>
              </span>
              <b className="status done">200</b>
            </li>
            <li>
              <span>
                Tabel <span className="mono">risk_prediction_daily</span>
              </span>
              <b className="status done">{nf.format(total)}</b>
            </li>
            <li>
              <span>Panel dashboard</span>
              <b className="status done">Aktif</b>
            </li>
          </ul>
          <p className="panel-note">
            {total
              ? "Prediksi D-D+2 aktif untuk tanggal yang dipilih."
              : "Jalankan inferensi same-day/D-D+2 untuk mengisi panel ini."}
          </p>
        </article>
      </div>
    </>
  );
}
