import { decimal, nf } from "../lib";

const R = 70;
const CIRC = 2 * Math.PI * R;

const SEGMENTS = [
  { key: "kuat", label: "Kuat", color: "var(--tier-kuat)" },
  { key: "sedang", label: "Sedang", color: "var(--tier-sedang)" },
  { key: "lemah", label: "Lemah", color: "var(--tier-lemah)" },
  { key: "kandidat", label: "Kandidat", color: "var(--tier-kandidat)" },
];

export default function DonutPanel({ values, note }) {
  const total = SEGMENTS.reduce((acc, seg) => acc + (values[seg.key] || 0), 0);
  let offset = 0;

  return (
    <article className="dash-panel span-4">
      <div className="dash-head">
        <div>
          <div className="kicker">Tingkat bukti</div>
          <h2 className="dash-title">Komposisi tingkat bukti</h2>
          <p className="dash-sub">Kuat + sedang + lemah + kandidat</p>
        </div>
      </div>

      <div className="donut-wrap">
        <svg className="donut-svg" viewBox="0 0 200 200" role="img" aria-label="Komposisi tingkat bukti hotspot">
          <circle cx="100" cy="100" r={R} fill="none" stroke="var(--line-soft)" strokeWidth="22" />
          {total > 0 &&
            SEGMENTS.map((seg) => {
              const value = values[seg.key] || 0;
              const length = (value / total) * CIRC;
              const dash = `${length} ${CIRC - length}`;
              const circle = (
                <circle
                  key={seg.key}
                  cx="100"
                  cy="100"
                  r={R}
                  fill="none"
                  stroke={seg.color}
                  strokeWidth="22"
                  strokeDasharray={dash}
                  strokeDashoffset={-offset}
                  transform="rotate(-90 100 100)"
                />
              );
              offset += length;
              return value > 0 ? circle : null;
            })}
          <text x="100" y="96" textAnchor="middle" fontSize="20" fontWeight="700" fill="var(--text)">
            {total ? nf.format(Math.round(total / 1000)) + " rb" : "—"}
          </text>
          <text x="100" y="114" textAnchor="middle" fontSize="10" fill="var(--label)">
            hotspot
          </text>
        </svg>

        <div className="donut-legend">
          {SEGMENTS.map((seg) => {
            const value = values[seg.key] || 0;
            return (
              <div className="donut-item" key={seg.key}>
                <i style={{ background: seg.color }} />
                {seg.label}
                <b>
                  {nf.format(value)}
                  <small>{total ? `${decimal.format((value / total) * 100)}%` : "—"}</small>
                </b>
              </div>
            );
          })}
        </div>
      </div>

      <p className="panel-note">{note}</p>
    </article>
  );
}
