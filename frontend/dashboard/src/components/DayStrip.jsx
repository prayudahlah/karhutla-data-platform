import { compact, dateLong, dateRange, nf } from "../lib";

function heatLevel(ratio) {
  if (ratio <= 0.001) return 1;
  if (ratio < 0.25) return 2;
  if (ratio < 0.5) return 3;
  if (ratio < 0.75) return 4;
  return 5;
}

export default function DayStrip({ daily, start, end }) {
  const byDate = new Map(daily.map((row) => [row.date, Number(row.hotspot_count) || 0]));
  const dates = dateRange(start, end);
  const max = Math.max(0, ...byDate.values());
  const peakDate = dates.find((date) => byDate.get(date) === max);

  return (
    <article className="dash-panel span-12">
      <div className="dash-head">
        <div>
          <div className="kicker">Kalender hotspot</div>
          <h2 className="dash-title">Intensitas harian.</h2>
          <p className="dash-sub">Warna = jumlah hotspot; arahkan kursor untuk detail</p>
        </div>
        <span className="dash-badge">
          {max ? `Puncak ${compact.format(max)} · ${dateLong(peakDate)}` : "Tidak ada data"}
        </span>
      </div>

      <div className="day-strip">
        {dates.map((date) => {
          const value = byDate.get(date);
          if (value === undefined) {
            return (
              <div className="day-cell empty" key={date} title={`${dateLong(date)}: tidak ada data`}>
                {new Date(`${date}T00:00:00Z`).getUTCDate()}
              </div>
            );
          }
          const level = heatLevel(max ? value / max : 0);
          return (
            <div
              className="day-cell"
              key={date}
              title={`${dateLong(date)}: ${nf.format(value)} hotspot`}
              style={{ background: `var(--heat-${level})`, color: "var(--text)" }}
            >
              {new Date(`${date}T00:00:00Z`).getUTCDate()}
            </div>
          );
        })}
      </div>

      <div className="strip-legend">
        <span>rendah</span>
        <i className="heat-1" />
        <i className="heat-2" />
        <i className="heat-3" />
        <i className="heat-4" />
        <i className="heat-5" />
        <span>tinggi</span>
      </div>
    </article>
  );
}
