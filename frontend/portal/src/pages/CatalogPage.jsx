export default function CatalogPage({ data }) {
  const tables = data.tables || [];
  const summary = data.summary || {};
  const columnMax = data.column_max || 1;
  const tableNames = new Set(tables.map((table) => table.name));

  return (
    <div className="shell">
      <div className="page-head">
        <div className="breadcrumb"><a href="/">Ringkasan</a> / Katalog</div>
        <h1 className="serif">Katalog tabel Gold.</h1>
        <p className="lead">
          Status, grain, jumlah kolom, dan sumber setiap tabel Gold. Owner, retensi,
          dan klasifikasi ada di halaman detail masing-masing tabel.
        </p>
      </div>

      {!data.has_catalog ? (
        <div className="notice">
          <strong>Katalog belum ada.</strong> Jalankan <code>task gold-catalog</code>, lalu muat ulang halaman ini.
        </div>
      ) : !tables.length ? (
        <div className="notice">
          <strong>Katalog kosong.</strong> Belum ada kontrak tabel yang terbaca dari <code>docs/data-contracts</code>.
        </div>
      ) : (
        <>
          <div className="cat-summary">
            <div><span className="cat-label">Tabel</span><span className="cat-value mono">{summary.tables}</span></div>
            <div><span className="cat-label">Terpasang</span><span className="cat-value mono">{summary.implemented}</span></div>
            <div><span className="cat-label">Direncanakan</span><span className="cat-value mono">{summary.planned}</span></div>
            <div><span className="cat-label">Kolom terpasang</span><span className="cat-value mono">{summary.columns}</span></div>
          </div>
          <p className="cat-foot">
            Terpasang berarti artefak Gold sudah dibangun dan bisa dibaca API. Katalog build{" "}
            <span className="mono">{data.catalog?.run_id || "-"}</span>.
          </p>

          <div className="table-wrap">
            <table className="data catalog-table">
              <caption className="sr-only">Daftar tabel Gold beserta status, grain, jumlah kolom, dan sumbernya</caption>
              <thead>
                <tr>
                  <th scope="col">Nama</th>
                  <th scope="col">Status</th>
                  <th scope="col">Grain</th>
                  <th scope="col">Kolom</th>
                  <th scope="col">Sumber</th>
                </tr>
              </thead>
              <tbody>
                {tables.map((table) => {
                  const columnCount = Object.keys(table.schema || {}).length;
                  const width = Math.round((columnCount * 100) / columnMax);
                  return (
                    <tr key={table.name}>
                      <th scope="row" className="tbl-cell">
                        <a className="tbl-name mono" href={`/catalog/${table.name}`}>{table.name}</a>
                      </th>
                      <td className="tbl-status" data-label="Status">
                        <span className={`badge ${table.status === "implemented" ? "ok" : "plan"}`}>
                          {table.status === "implemented" ? "Terpasang" : "Direncanakan"}
                        </span>
                      </td>
                      <td className="tbl-grain" data-label="Grain">{table.grain}</td>
                      <td className="mono tbl-col" data-label="Kolom">
                        <span className="col-cell">
                          <span className={`col-meter${table.status !== "implemented" ? " is-plan" : ""}`} aria-hidden="true">
                            <i style={{ width: `${width}%` }} />
                          </span>
                          <span>{columnCount}</span>
                        </span>
                      </td>
                      <td className="src-list mono" data-label="Sumber">
                        {(table.source_models || []).length
                          ? table.source_models.map((source, index) => (
                              <span key={source}>
                                {tableNames.has(source) ? (
                                  <a href={`/catalog/${source}`}>{source}</a>
                                ) : (
                                  source
                                )}
                                {index < table.source_models.length - 1 ? ", " : ""}
                              </span>
                            ))
                          : "-"}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
          <p className="table-hint">Geser ke samping untuk melihat semua kolom.</p>
        </>
      )}
    </div>
  );
}
