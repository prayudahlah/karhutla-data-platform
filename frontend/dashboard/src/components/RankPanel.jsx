import { decimal, nf } from "../lib";

export default function RankPanel({
  kicker,
  title,
  sub,
  items,
  decimals = 0,
  gold = false,
  note,
  span = "span-4",
}) {
  const largest = Math.max(1, ...items.map((item) => item.value));

  return (
    <article className={`dash-panel ${span}`}>
      <div className="dash-head">
        <div>
          <div className="kicker">{kicker}</div>
          <h2 className="dash-title">{title}</h2>
          <p className="dash-sub">{sub}</p>
        </div>
      </div>

      {items.length ? (
        <div className="rank-list">
          {items.map((item, index) => {
            const printed = decimals ? decimal.format(item.value) : nf.format(Math.round(item.value));
            const width = Math.max(1.5, (item.value / largest) * 100);
            return (
              <div className="rank-row" key={item.name}>
                <span className="rank-no">{String(index + 1).padStart(2, "0")}</span>
                <span className="rank-name" title={`${item.name} · ${printed}`}>
                  {item.name}
                </span>
                <span className="rank-val">
                  {printed}
                  <small>{decimal.format(item.share)}%</small>
                </span>
                <span className={`rank-track${gold ? " gold" : ""}`}>
                  <i style={{ width: `${width.toFixed(1)}%` }} />
                </span>
              </div>
            );
          })}
        </div>
      ) : (
        <p className="dash-empty">Belum ada data pada rentang ini.</p>
      )}

      <p className="panel-note">{note}</p>
    </article>
  );
}
