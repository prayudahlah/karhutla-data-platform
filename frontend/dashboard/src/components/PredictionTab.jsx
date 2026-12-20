import { useMemo } from "react";
import { dateLong, decimal, nf } from "../lib";
import { tipData } from "../chartTooltip";

const HORIZONS = [
  {
    value: 0,
    label: "Same-day (D)",
    hint: "Model lgbm-temporal-29: risiko hotspot pada hari D",
  },
  {
    value: 2,
    label: "Risiko 3 hari",
    hint: "D?D+2: risiko hotspot kuat/sedang pada D, D+1, atau D+2 ? termasuk hari D, bukan early warning murni",
  },
];

const TIERS = [
  { key: "tinggi", label: "Tinggi", color: "var(--ember)", hint: "Prioritas utama model" },
  { key: "sedang", label: "Sedang", color: "var(--gold)", hint: "Perlu diwaspadai" },
  { key: "rendah", label: "Rendah", color: "var(--green)", hint: "Prioritas bawah" },
];

const TIER_META = Object.fromEntries(TIERS.map((tier) => [tier.key, tier]));

export default function PredictionTab({
  prediction,
  loading,
  error,
  horizon,
  onHorizon,
  onRetry,
}) {
  const model = useMemo(() => {
    const tierCounts = prediction?.tier_counts || {};
    const counts = {};
    TIERS.forEach((tier) => {
      counts[tier.key] = Number(tierCounts[tier.key]) || 0;
    });
    const total = TIERS.reduce((acc, tier) => acc + counts[tier.key], 0);
    const payloadTotal = Number(prediction?.total) || 0;
    const errorCount = Math.max(0, payloadTotal - total);

    const validRows = (prediction?.rows || []).filter((row) => {
      if (!TIER_META[row.risk_tier]) return false;
      return Number.isFinite(Number(row.risk_score));
    });

    const maxScore = validRows.reduce(
      (acc, row) => Math.max(acc, Number(row.risk_score) || 0),
      0,
    );

    const provinceMap = new Map();
    validRows.forEach((row) => {
      const name = row.province || "Tidak diketahui";
      let entry = provinceMap.get(name);
      if (!entry) {
        entry = {
          province: name,
          cells: 0,
          tinggi: 0,
          sedang: 0,
          rendah: 0,
          scoreSum: 0,
        };
        provinceMap.set(name, entry);
      }
      const score = Number(row.risk_score) || 0;
      entry.cells += 1;
      entry.scoreSum += score;
      if (entry[row.risk_tier] !== undefined) entry[row.risk_tier] += 1;
    });

    const provinceRows = [...provinceMap.values()].map((entry) => ({
      ...entry,
      avg: entry.cells ? entry.scoreSum / entry.cells : 0,
    }));
    const hasHigh = counts.tinggi > 0;
    const sortedProvinces = [...provinceRows].sort((a, b) => {
      if (hasHigh && b.tinggi !== a.tinggi) return b.tinggi - a.tinggi;
      return b.avg - a.avg || b.cells - a.cells || a.province.localeCompare(b.province);
    });
    const topProvinces = sortedProvinces.slice(0, 8);
    const provinceMetric = (row) => (hasHigh ? row.tinggi : row.avg);
    const maxProvinceMetric = Math.max(1, ...topProvinces.map(provinceMetric));

    const topCells = [...validRows]
      .sort((a, b) => Number(b.risk_score) - Number(a.risk_score))
      .slice(0, 8);

    const targetDate =
      prediction?.target_date ||
      validRows.find((row) => row.target_date)?.target_date ||
      null;
    const modelVersion =
      prediction?.model_version ||
      validRows.find((row) => row.model_version)?.model_version ||
      null;
    const shownHorizon = Number.isFinite(Number(prediction?.horizon_days))
      ? Number(prediction.horizon_days)
      : horizon;

    return {
      counts,
      total,
      payloadTotal,
      errorCount,
      validRows,
      maxScore,
      hasHigh,
      provinceRows,
      topProvinces,
      maxProvinceMetric,
      topCells,
      targetDate,
      modelVersion,
      shownHorizon,
    };
  }, [prediction, horizon]);

  const hasData = Boolean(prediction && model.total > 0);
  const horizonShort = model.shownHorizon === 2 ? "D?D+2" : "D";
  const activeHorizon = HORIZONS.find((item) => item.value === horizon) || HORIZONS[0];

  return (
    <div className="pred-tab">
      <div className="tab-head">
        <div>
          <h2 className="tab-title">Prediksi risiko ML</h2>
          <p className="tab-sub">
            Hasil model memetakan sel grid yang perlu diprioritaskan. Pilih Same-day (D)
            atau Risiko 3 hari (D?D+2); D?D+2 mencakup hari D sampai D+2.
          </p>
        </div>
        <div className="pred-horizon-wrap">
          <div className="pred-horizon" role="group" aria-label="Pilih horizon prediksi">
            {HORIZONS.map((item) => (
              <button
                key={item.value}
                type="button"
                aria-pressed={horizon === item.value}
                {...tipData({
                  kicker: "Horizon prediksi",
                  title: item.label,
                  sub: item.hint,
                })}
                onClick={() => onHorizon(item.value)}
              >
                {item.label}
              </button>
            ))}
          </div>
          <span className="pred-horizon-note">Same-day (D) = hari D ? Risiko 3 hari = D?D+2 (termasuk D)</span>
        </div>
      </div>

      {loading && (
        <article className="dash-panel pred-empty">
          <p className="dash-empty">Memuat hasil prediksi ML…</p>
        </article>
      )}

      {!loading && error && (
        <article className="dash-panel pred-empty">
          <div className="dash-head">
            <h2 className="dash-title">Gagal memuat prediksi</h2>
            <span className="dash-badge">Error</span>
          </div>
          <p className="pred-copy">
            Endpoint prediksi tidak merespons ({error}). Periksa layanan API lalu coba lagi.
          </p>
          {onRetry && (
            <button type="button" className="province-btn pred-retry" onClick={onRetry}>
              Coba lagi
            </button>
          )}
        </article>
      )}

      {!loading && !error && !hasData && (
        <article className="dash-panel pred-empty">
          <div className="dash-head">
            <h2 className="dash-title">Belum ada hasil prediksi untuk {activeHorizon.label}</h2>
            <span className="dash-badge">Menunggu data</span>
          </div>
          <p className="pred-copy">
            Tabel prediksi ML <span className="mono">risk_prediction_daily</span> belum berisi
            baris untuk jenis prediksi ini. Begitu pipeline inferensi selesai menulis hasilnya ke Gold,
            tampilan ini otomatis terisi tanpa perlu mengubah dashboard.
          </p>
          <ul className="pred-empty-list">
                        <li>Horizontal bar chart per tingkat risiko</li>
            <li>Ranking provinsi dan sel berisiko tertinggi</li>
          </ul>
        </article>
      )}

      {!loading && !error && hasData && (
        <>
          <div className="pred-meta">
            {prediction.date && <span className="dash-badge">Prediksi {dateLong(prediction.date)}</span>}
            {model.targetDate && model.targetDate !== prediction.date && (
              <span className="dash-badge">Jendela {horizonShort} s.d. {dateLong(model.targetDate)}</span>
            )}
            <span className="dash-badge">Jenis {activeHorizon.label}</span>
            {model.modelVersion && (
              <span className="dash-badge">Model {model.modelVersion}</span>
            )}
          </div>

          <div className="pred-kpis">
            <div
              className="pred-kpi"
              tabIndex={0}
              {...tipData({
                kicker: "Cakupan prediksi",
                title: "Sel diprediksi",
                value: `${nf.format(model.total)} sel`,
                sub: `${nf.format(model.provinceRows.length)} provinsi${
                  prediction.count < model.payloadTotal ? " · dihitung dari sel yang tampil" : ""
                }`,
              })}
            >
              <span className="kicker">Sel diprediksi</span>
              <b>{nf.format(model.total)}</b>
              <span>
                {nf.format(model.provinceRows.length)} provinsi
                {prediction.count < model.payloadTotal ? " (sel tampil)" : ""}
              </span>
            </div>
            <div
              className="pred-kpi"
              tabIndex={0}
              {...tipData({
                kicker: "Tingkat risiko",
                title: "Risiko tinggi",
                value: `${nf.format(model.counts.tinggi)} sel`,
                sub: `${decimal.format((model.counts.tinggi / model.total) * 100)}% dari ${nf.format(model.total)} sel`,
              })}
            >
              <span className="kicker">Risiko tinggi</span>
              <b>{nf.format(model.counts.tinggi)}</b>
              <span>
                {decimal.format((model.counts.tinggi / model.total) * 100)}% dari sel
              </span>
            </div>
            <div
              className="pred-kpi"
              tabIndex={0}
              {...tipData({
                kicker: "Skor risiko",
                title: "Nilai tertinggi (0–100%)",
                value: model.validRows.length ? `${decimal.format(model.maxScore * 100)}%` : "—",
                sub: `Skala relatif model · ${nf.format(model.validRows.length)} sel tampil`,
              })}
            >
              <span className="kicker">Skor risiko tertinggi</span>
              <b>
                {model.validRows.length ? `${decimal.format(model.maxScore * 100)}%` : "—"}
              </b>
              <span>skala 0–100% · {nf.format(model.validRows.length)} sel tampil</span>
            </div>
          </div>

          <div className="dash-grid">
            <article className="dash-panel span-5">
              <div className="dash-head">
                <h2 className="dash-title">Sebaran tingkat risiko</h2>
                <span className="dash-badge">{horizonShort}</span>
              </div>

              <div className="pred-tier pred-tier-roomy">
                {TIERS.map((tier) => {
                  const value = model.counts[tier.key];
                  const share = model.total ? (value / model.total) * 100 : 0;
                  return (
                    <div
                      className="pred-tier-row wide"
                      key={tier.key}
                      tabIndex={0}
                      {...tipData({
                        kicker: `Sebaran tingkat risiko · ${horizonShort}`,
                        title: tier.label,
                        value: `${nf.format(value)} sel (${decimal.format(share)}%)`,
                        sub: tier.hint,
                      })}
                    >
                      <span>{tier.label}</span>
                      <div className="pred-tier-track">
                        <i
                          className={tier.key}
                          style={{ width: `${share.toFixed(1)}%` }}
                        />
                      </div>
                      <b>
                        {nf.format(value)}
                        <small>({decimal.format(share)}%)</small>
                      </b>
                    </div>
                  );
                })}
              </div>

              <p className="panel-note">
                Tinggi = prioritas utama model, sedang = waspada, rendah = prioritas bawah. Skor
                adalah penilaian relatif model pada sel grid 0,25°, bukan kepastian kejadian.
              </p>
            </article>

            <article className="dash-panel span-7">
              <div className="dash-head">
                <h2 className="dash-title">Provinsi paling berisiko</h2>
                <span className="dash-badge">
                  {model.provinceRows.length
                    ? `Top ${model.topProvinces.length} dari ${model.provinceRows.length} provinsi`
                    : "Tidak ada data"}
                </span>
              </div>

              {model.topProvinces.length ? (
                <>
                  <p className="pred-hint">
                    {model.hasHigh
                      ? "Diurutkan dari jumlah sel berisiko tinggi."
                      : "Belum ada sel risiko tinggi; diurutkan dari rata-rata skor risiko."}
                  </p>
                  <div className="rank-list">
                    {model.topProvinces.map((row, index) => {
                      const metric = model.hasHigh ? row.tinggi : row.avg;
                      const width = Math.max(
                        metric > 0 ? 2 : 0,
                        (metric / model.maxProvinceMetric) * 100,
                      );
                      return (
                        <div
                          className="rank-row"
                          key={row.province}
                          tabIndex={0}
                          {...tipData({
                            kicker: `Provinsi berisiko · ${horizonShort}`,
                            title: row.province,
                            value: model.hasHigh
                              ? `${nf.format(row.tinggi)} sel tinggi`
                              : `Rata-rata skor ${decimal.format(row.avg * 100)}%`,
                            sub: `${nf.format(row.cells)} sel diprediksi · Tinggi ${nf.format(
                              row.tinggi,
                            )} · Sedang ${nf.format(row.sedang)} · Rendah ${nf.format(
                              row.rendah,
                            )} · Rata-rata ${decimal.format(row.avg * 100)}%`,
                          })}
                        >
                          <span className="rank-no">
                            {String(index + 1).padStart(2, "0")}
                          </span>
                          <span className="rank-name">{row.province}</span>
                          <span className="rank-val">
                            {model.hasHigh
                              ? nf.format(row.tinggi)
                              : `${decimal.format(row.avg * 100)}%`}
                            <small>{model.hasHigh ? "sel tinggi" : "rata-rata"}</small>
                          </span>
                          <span className="rank-track risk">
                            <i style={{ width: `${width.toFixed(1)}%` }} />
                          </span>
                        </div>
                      );
                    })}
                  </div>
                  <p className="panel-note">
                    {model.hasHigh
                      ? "Batang = jumlah sel berisiko tinggi di tiap provinsi."
                      : "Batang = rata-rata skor risiko sel di tiap provinsi."}{" "}
                    Arahkan kursor untuk rincian sel sedang dan rendah.
                  </p>
                </>
              ) : (
                <p className="dash-empty">Tidak ada baris prediksi yang valid untuk ditampilkan.</p>
              )}
            </article>

            <article className="dash-panel span-12 pred-top-cells-panel">
              <div className="dash-head">
                <h2 className="dash-title">Sel dengan skor risiko tertinggi</h2>
                <span className="dash-badge">
                  {model.topCells.length ? `${model.topCells.length} sel teratas` : "—"}
                </span>
              </div>

              {model.topCells.length ? (
                <>
                  <div className="pred-cell-bars">
                    {model.topCells.map((row, index) => {
                      const score = Number(row.risk_score) || 0;
                      const pct = Math.max(0, Math.min(100, score * 100));
                      const tier = TIER_META[row.risk_tier];
                      return (
                        <div
                          className="pred-cell-bar"
                          key={`${row.cell_id}-${row.date || ""}-${row.horizon_days ?? ""}-${index}`}
                          tabIndex={0}
                          {...tipData({
                            kicker: `Sel risiko tertinggi · ${horizonShort}`,
                            title: `${row.cell_id} · ${row.province || "—"}`,
                            value: `Skor risiko ${decimal.format(pct)}%`,
                            sub: `Tingkat ${tier?.label || "—"}${
                              row.date ? ` · ${dateLong(row.date)}` : ""
                            }`,
                          })}
                        >
                          <div className="pred-cell-bar-head">
                            <span className="pred-cell-bar-name">
                              <span className="mono">{row.cell_id}</span>
                              <small>{row.province || "—"}</small>
                            </span>
                            <span className="pred-cell-bar-val">
                              {decimal.format(pct)}%
                              <small>{tier?.label || "—"}</small>
                            </span>
                          </div>
                          <span className={`pred-cell-bar-track ${row.risk_tier}`}>
                            <i style={{ width: `${pct.toFixed(1)}%` }} />
                          </span>
                        </div>
                      );
                    })}
                  </div>

                  <p className="panel-note">
                    {model.modelVersion ? `Model ${model.modelVersion} · horizon ${horizonShort}. ` : ""}
                    {model.errorCount > 0
                      ? `${nf.format(model.errorCount)} sel berstatus error tidak diikutkan. `
                      : ""}
                    {prediction.count < model.payloadTotal
                      ? `Menampilkan ${nf.format(prediction.count)} sel berisiko tertinggi dari total ${nf.format(model.payloadTotal)} sel; rincian provinsi dihitung dari sel yang tampil. `
                      : ""}
                    Skor risiko 0–100% menunjukkan prioritas relatif dari model, bukan kepastian
                    kejadian.
                  </p>
                </>
              ) : (
                <p className="dash-empty">Tidak ada sel dengan skor risiko yang valid.</p>
              )}
            </article>
          </div>
        </>
      )}
    </div>
  );
}
