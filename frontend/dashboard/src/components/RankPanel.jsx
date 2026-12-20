import { decimal, nf } from "../lib";
import { tipData } from "../chartTooltip";

export default function RankPanel({
  title,
  items,
  decimals = 0,
  unit = "",
  gold = false,
  note,
  empty = "Belum ada data pada rentang ini.",
  span = "span-4",
  badge = null,
  emptyText,
  footer = null,
}) {
  const largest = Math.max(1, ...items.map((item) => item.value));
  const emptyMessage = emptyText || empty;

  return (
    <article className={`dash-panel ${span}`}>
      <div className="dash-head">
        <h2 className="dash-title">{title}</h2>
        {badge ? <span className="dash-badge">{badge}</span> : null}
      </div>

      {items.length ? (
        <div className="rank-list">
          {items.map((item, index) => {
            const printed = decimals ? decimal.format(item.value) : nf.format(Math.round(item.value));
            const width = Math.max(1.5, (item.value / largest) * 100);
            return (
              <div
                className="rank-row"
                key={item.name}
                tabIndex={0}
                {...tipData({
                  kicker: `Peringkat ${index + 1} dari ${items.length}`,
                  title: item.name,
                  value: `${printed}${unit ? ` ${unit}` : ""}`,
                  sub: `${decimal.format(item.share)}% dari total`,
                })}
              >
                <span className="rank-no">{String(index + 1).padStart(2, "0")}</span>
                <span className="rank-name">{item.name}</span>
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
        <p className="dash-empty">{emptyMessage}</p>
      )}

      {footer}
      {note ? <p className="panel-note">{note}</p> : null}
    </article>
  );
}
