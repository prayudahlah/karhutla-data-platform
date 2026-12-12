import { compact, dateLong, dateRange, nf } from "../lib";

const W = 640;
const H = 260;
const PAD = { l: 58, r: 20, t: 24, b: 38 };

export default function TierWeeklyChart({ daily, start, end }) {
  const byDate = new Map(daily.map((row) => [row.date, row]));
  const dates = dateRange(start, end);
  const buckets = [];

  for (let i = 0; i < dates.length; i += 7) {
    const slice = dates.slice(i, i + 7);
    const bucket = { start: slice[0], kuat: 0, sedang: 0, lemah: 0, kandidat: 0 };
    slice.forEach((date) => {
      const row = byDate.get(date);
      if (!row) return;
      bucket.kuat += Number(row.hotspot_kuat) || 0;
      bucket.sedang += Number(row.hotspot_sedang) || 0;
      bucket.lemah += Number(row.hotspot_lemah) || 0;
      bucket.kandidat += Number(row.hotspot_kandidat) || 0;
    });
    buckets.push(bucket);
  }

  const totals = buckets.map(
    (bucket) => bucket.kuat + bucket.sedang + bucket.lemah + bucket.kandidat,
  );
  const peakValue = Math.max(...totals, 0);
  const peakIndex = totals.indexOf(peakValue);

  const plotW = W - PAD.l - PAD.r;
  const plotH = H - PAD.t - PAD.b;
  const yMax = Math.max(1, peakValue * 1.08);
  const slot = plotW / Math.max(1, buckets.length);
  const barWidth = Math.max(12, Math.min(54, slot * 0.6));

  const badge = peakValue
    ? `Puncak minggu · ${compact.format(peakValue)} · ${dateLong(buckets[peakIndex]?.start)}`
    : "Tidak ada data";

  return (
    <article className="dash-panel span-7">
      <div className="dash-head">
        <div>
          <div className="kicker">Tren hotspot</div>
          <h2 className="dash-title">Mingguan per tier.</h2>
          <p className="dash-sub">Kuat, sedang, lemah, kandidat</p>
        </div>
        <span className="dash-badge">{badge}</span>
      </div>

      <div className="chart-frame">
        <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label="Grafik tren hotspot mingguan per tier">
          {[0, 1 / 3, 2 / 3, 1].map((fraction) => {
            const y = PAD.t + plotH - fraction * plotH;
            return (
              <g key={fraction}>
                <line x1={PAD.l} x2={W - PAD.r} y1={y} y2={y} stroke="var(--line)" strokeWidth="1" />
                <text x={PAD.l - 10} y={y + 4} textAnchor="end" fontSize="10" fill="var(--label)">
                  {compact.format(yMax * fraction)}
                </text>
              </g>
            );
          })}

          {buckets.map((bucket, index) => {
            const center = PAD.l + slot * index + slot / 2;
            const x = center - barWidth / 2;
            let cursor = PAD.t + plotH;
            const parts = [
              ["kuat", "var(--tier-kuat)"],
              ["sedang", "var(--tier-sedang)"],
              ["lemah", "var(--tier-lemah)"],
              ["kandidat", "var(--tier-kandidat)"],
            ];
            return (
              <g key={bucket.start}>
                {parts.map(([key, color]) => {
                  const value = bucket[key];
                  if (!value) return null;
                  const height = (value / yMax) * plotH;
                  cursor -= height;
                  return (
                    <rect
                      key={key}
                      x={x}
                      y={cursor}
                      width={barWidth}
                      height={height}
                      rx="2"
                      fill={color}
                    >
                      <title>{`${key}: ${nf.format(value)}`}</title>
                    </rect>
                  );
                })}
                {(buckets.length <= 7 || index % 2 === 0) && (
                  <text
                    x={center}
                    y={H - 10}
                    textAnchor="middle"
                    fontSize="10"
                    fill="var(--label)"
                  >
                    {dateLong(bucket.start).replace(/ \d{4}$/, "")}
                  </text>
                )}
              </g>
            );
          })}

          {!peakValue && (
            <text x={W / 2} y={H / 2} textAnchor="middle" fill="var(--label)" fontSize="13">
              Belum ada data.
            </text>
          )}
        </svg>
      </div>

      <div className="chart-legend">
        <span><i className="tier-kuat" />Kuat</span>
        <span><i className="tier-sedang" />Sedang</span>
        <span><i className="tier-lemah" />Lemah</span>
        <span><i className="tier-kandidat" />Kandidat</span>
      </div>
    </article>
  );
}
