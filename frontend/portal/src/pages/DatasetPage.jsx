function pretty(value) {
  if (value == null) return "";
  if (typeof value === "string") return value;
  try {
    return JSON.stringify(value, null, 2);
  } catch {
    return String(value);
  }
}

function metaText(value) {
  if (value == null || value === "") return "-";
  if (Array.isArray(value)) return value.map(metaText).join(", ");
  if (typeof value === "object") {
    return Object.entries(value)
      .map(([key, item]) => `${key}: ${metaText(item)}`)
      .join(" · ");
  }
  return String(value);
}

export default function DatasetPage({ data }) {
  const table = data.table || {};
  const isRaw = Boolean(data.is_raw);
  const location = data.location || { rows: [] };
  const freshness = data.freshness || { rows: [] };
  const columns = data.columns || [];
  const tableNames = new Set(data.table_names || []);
  const implemented = table.status === "implemented";

  return (
    <div className="shell">
      <div className="page-head">
        <div className="breadcrumb"><a href="/catalog">Katalog</a> / {table.name}</div>
        <h1 className="serif">
          <span className="mono">{table.name}</span>{" "}
          <span className={`badge ${implemented ? "ok" : "plan"}`}>
            {implemented ? "Terpasang" : "Direncanakan"}
          </span>
        </h1>
        <p className="lead">{table.grain || table.format}</p>
      </div>

      <div className="detail-grid">
        <aside className="detail-side">
          <section className="side-card">
            <h2 className="side-title">Ringkasan</h2>
            <dl className="spec-list compact">
              <dt>Owner</dt><dd>{metaText(table.owner)}</dd>
              <dt>Layer</dt><dd>{String(table.layer || "").charAt(0).toUpperCase() + String(table.layer || "").slice(1)}</dd>
              <dt>Klasifikasi</dt><dd>{metaText(table.classification)}</dd>
              <dt>Retensi / rebuild</dt><dd>{metaText(table.retention)}</dd>
              {table.business_key?.length ? (
                <>
                  <dt>Business key</dt><dd className="mono">{table.business_key.join(", ")}</dd>
                </>
              ) : null}
              {isRaw && table.format ? (
                <>
                  <dt>Format</dt><dd>{metaText(table.format)}</dd>
                </>
              ) : null}
              {isRaw && table.owner_contact ? (
                <>
                  <dt>Kontak owner</dt><dd>{metaText(table.owner_contact)}</dd>
                </>
              ) : null}
            </dl>
            {!isRaw && (
              <a className="side-lineage" href={`/lineage?focus=${table.name}`}>
                Lihat {table.name} di lineage <span aria-hidden="true">→</span>
              </a>
            )}
          </section>

          {isRaw ? (
            <section className="side-card">
              <h2 className="side-title">Lineage</h2>
              <dl className="spec-list compact">
                <dt>Hulu</dt><dd>{metaText(table.lineage?.upstream)}</dd>
                <dt>Pipeline</dt><dd>{metaText(table.lineage?.pipeline)}</dd>
                <dt>Hilir</dt><dd>{metaText(table.lineage?.downstream)}</dd>
              </dl>
            </section>
          ) : (
            <section className="side-card">
              <h2 className="side-title">Sumber</h2>
              <p className="side-chips">
                {(table.source_models || []).length
                  ? table.source_models.map((source) =>
                      tableNames.has(source) ? (
                        <a className="chip" href={`/catalog/${source}`} key={source}>{source}</a>
                      ) : (
                        <span className="chip chip-static" key={source}>{source}</span>
                      ),
                    )
                  : <span className="muted">Tidak ada, tabel ini sumber.</span>}
              </p>
            </section>
          )}

          <section className="side-card">
            <h2 className="side-title">Sumber</h2>
            <p className="side-chips">
              {(table.source_models || []).length
                ? table.source_models.map((source) =>
                    tableNames.has(source) ? (
                      <a className="chip" href={`/catalog/${source}`} key={source}>{source}</a>
                    ) : (
                      <span className="chip chip-static" key={source}>{source}</span>
                    ),
                  )
                : <span className="muted">Tidak ada, tabel ini sumber.</span>}
            </p>
          </section>

          <section className="side-card">
            <h2 className="side-title">Konsumen</h2>
            <ul className="side-plain">
              {(table.consumers || []).length
                ? table.consumers.map((consumer) => <li key={consumer}>{consumer}</li>)
                : <li className="muted">Belum ada konsumen.</li>}
            </ul>
          </section>
        </aside>

        <div className="detail-main">
          <section className="panel-block">
            <h2 className="sec-title" id="freshness">Freshness</h2>
            {(freshness.rows || []).filter((row) => row.key !== "alert_threshold").length ? (
              <dl className="spec-list">
                {(freshness.rows || [])
                  .filter((row) => row.key !== "alert_threshold")
                  .map((row) => (
                    <div key={row.label} style={{ display: "contents" }}>
                      <dt>{row.label}</dt><dd>{row.value}</dd>
                    </div>
                  ))}
              </dl>
            ) : (
              <p className="muted">Kontrak belum mencantumkan freshness.</p>
            )}
            {freshness.alert && (
              <div className="alert-note">
                <span className="cat-label">Ambang alert</span>
                <p>{freshness.alert}</p>
              </div>
            )}
            {freshness.raw && (
              <details className="raw">
                <summary>Lihat JSON freshness</summary>
                <pre className="code">{pretty(freshness.raw)}</pre>
              </details>
            )}
          </section>

          <section className="panel-block">
            <h2 className="sec-title" id="lokasi">Lokasi</h2>
            {(location.rows || []).length ? (
              <dl className="spec-list">
                {location.rows.map((row) => (
                  <div key={row.label} style={{ display: "contents" }}>
                    <dt>{row.label}</dt>
                    <dd>{row.code ? <code>{row.value}</code> : row.value}</dd>
                  </div>
                ))}
              </dl>
            ) : (
              <p className="muted">Kontrak belum mencantumkan lokasi.</p>
            )}
            {location.note && <p className="spec-note">{location.note}</p>}
            {location.raw && (
              <details className="raw">
                <summary>Lihat JSON lokasi</summary>
                <pre className="code">{pretty(location.raw)}</pre>
              </details>
            )}
          </section>

          {(table.quality_rules || []).length > 0 && (
            <section className="panel-block">
              <h2 className="sec-title" id="kualitas">
                Aturan kualitas <span className="count">{table.quality_rules.length} aturan</span>
              </h2>
              <ul className="rule-list">
                {table.quality_rules.map((rule) => <li key={rule}>{rule}</li>)}
              </ul>
            </section>
          )}

          <section className="panel-block">
            <h2 className="sec-title" id="skema">
              Skema <span className="count">{columns.length} kolom</span>
            </h2>
            <p className="schema-hint">Geser ke samping untuk melihat tipe dan keterangan kolom.</p>
            <div className="schema-scroll">
              <table className="data schema-table">
                <caption className="sr-only">Skema kolom {table.name}, {columns.length} kolom</caption>
                <thead>
                  <tr><th scope="col">Kolom</th><th scope="col">Tipe</th><th scope="col">Keterangan</th></tr>
                </thead>
                <tbody>
                  {columns.map((column) => (
                    <tr key={column.name}>
                      <td className="mono" data-label="Kolom">{column.name}</td>
                      <td data-label="Tipe"><span className="type-badge mono">{column.type}</span></td>
                      <td className="tbl-grain" data-label="Keterangan">{column.description}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>
        </div>
      </div>
    </div>
  );
}
