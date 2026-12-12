import { useMemo } from "react";
import { compact, dateLong, nf } from "../lib";

const W = 720;
const H = 270;
const PAD = { l: 46, r: 18, t: 18, b: 36 };

export default function TrendPanel({ daily }) {
  const model = useMemo(() => {
    if (!daily.length) return null;
    const n = daily.length;
    const max = Math.max(1, ...daily.map((row) => Number(row.hotspot_count) || 0));
    const innerW = W - PAD.l - PAD.r;
    const innerH = H - PAD.t - PAD.b;
    const x = (i) => PAD.l + (n === 1 ? innerW / 2 : (i / (n - 1)) * innerW);
    const y = (v) => PAD.t + innerH - (v / max) * innerH;

    const line = daily
      .map((row, i) => `${i === 0 ? "M" : "L"}${x(i).toFixed(1)} ${y(Number(row.hotspot_count) || 0).toFixed(1)}`)
      .join(" ");

    const ma = daily.map((row, i) => {
      const window = daily.slice(Math.max(0, i - 6), i + 1);
      const avg = window.reduce((acc, item) => acc + (Number(item.hotspot_count) || 0), 0) / window.length;
      return avg;
    });
    const maLine = ma
      .map((v, i) => `${i === 0 ? "M" : "L"}${x(i).toFixed(1)} ${y(v).toFixed(1)}`)
      .join(" ");

    let peakIndex = 0;
    daily.forEach((row, i) => {
      if (Number(row.hotspot_count) > Number(daily[peakIndex].hotspot_count)) peakIndex = i;
    });
    const peak = daily[peakIndex];

    return { n, max, x, y, line, maLine, peak, peakIndex, ma, lastAvg: ma[ma.length - 1] };
  }, [daily]);

  const badge = model
    ? `${nf.format(model.peak.hotspot_count)} · ${dateLong(model.peak.date)}`
    : "—";

  return (
    <article className="dash-panel span-6">
      <div className="dash-head">
        <div>
          <div className="kicker">Waktu</div>
          <h2 className="dash-title">Tren hotspot harian</h2>
          <p className="dash-sub">Harian · garis putus rata-rata 7 hari</p>
        </div>
        <span className="dash-badge">{badge}</span>
      </div>

      <div className="trend-frame">
        <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label="Tren hotspot harian">
          {model &&
            [0, 0.25, 0.5, 0.75, 1].map((ratio) => {
              const y = model.y(model.max * ratio);
              return (
                <g key={ratio}>
                  <line
                    x1={PAD.l}
                    x2={W - PAD.r}
                    y1={y}
                    y2={y}
                    stroke="var(--line)"
                    strokeOpacity=".55"
                    strokeDasharray={ratio === 0 ? "0" : "3 5"}
                  />
                  <text x={PAD.l - 8} y={y + 3.5} textAnchor="end" fontSize="10" fill="var(--label)">
                    {compact.format(model.max * ratio)}
                  </text>
                </g>
              );
            })}

          {model &&
            [0, Math.floor(model.n / 4), Math.floor(model.n / 2), Math.floor((3 * model.n) / 4), model.n - 1].map(
              (i) => (
                <text
                  key={`x-${i}`}
                  x={model.x(i)}
                  y={H - 12}
                  textAnchor="middle"
                  fontSize="10"
                  fill="var(--label)"
                >
                  {dateLong(daily[i]?.date).replace(/ \d{4}$/, "")}
                </text>
              ),
            )}

          {model && (
            <>
              <path d={model.line} fill="none" stroke="var(--amber)" strokeWidth="2" strokeLinejoin="round" />
              <path
                d={model.maLine}
                fill="none"
                stroke="var(--green)"
                strokeWidth="1.4"
                strokeDasharray="5 4"
                opacity=".9"
              />
              <circle
                cx={model.x(model.peakIndex)}
                cy={model.y(model.peak.hotspot_count)}
                r="3.4"
                fill="var(--amber)"
                stroke="var(--panel)"
                strokeWidth="2"
              />
            </>
          )}

          {!model && (
            <text x={W / 2} y={H / 2} textAnchor="middle" fill="var(--label)" fontSize="13">
              Tidak ada data harian pada rentang ini.
            </text>
          )}
        </svg>
      </div>

      <p className="panel-note">
        {model
          ? `Rata-rata 7 hari terakhir ${nf.format(Math.round(model.lastAvg))} · puncak ${nf.format(
              model.peak.hotspot_count,
            )}.`
          : "—"}
      </p>
    </article>
  );
}
