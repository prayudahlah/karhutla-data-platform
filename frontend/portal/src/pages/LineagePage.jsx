export default function LineagePage({ data }) {
  const graph = data.graph;

  if (!graph) {
    return (
      <div className="shell">
        <div className="page-head">
          <div className="breadcrumb"><a href="/">Ringkasan</a> / Lineage</div>
          <h1 className="serif">Jalur Bronze ke Silver ke Gold.</h1>
          <p className="lead">Dibaca dari <code>lineage.json</code> hasil katalog Gold. Setiap panah menandai ketergantungan antar dataset yang bisa diaudit.</p>
        </div>
        <div className="notice">
          <strong>Lineage belum ada.</strong> Jalankan <code>task gold-catalog</code>, lalu muat ulang halaman ini.
        </div>
      </div>
    );
  }

  return (
    <div className="shell">
      <div className="page-head">
        <div className="breadcrumb"><a href="/">Ringkasan</a> / Lineage</div>
        <h1 className="serif">Jalur Bronze ke Silver ke Gold.</h1>
        <p className="lead">Dibaca dari <code>lineage.json</code> hasil katalog Gold. Setiap panah menandai ketergantungan antar dataset yang bisa diaudit.</p>
      </div>

      <section className="graph-card" aria-labelledby="grafik-judul">
        <div className="graph-head">
          <div>
            <h2 className="graph-title" id="grafik-judul">Alur data</h2>
            <p className="graph-sub">Klik nama tabel Gold untuk detail, klik dataset perantara untuk menyorot jalur hulu dan hilirnya.</p>
          </div>
          <div className="graph-aside">
            <dl className="graph-meta">
              <div><dt>Node</dt><dd>{graph.node_total}</dd></div>
              <div><dt>Edge</dt><dd>{graph.edge_total}</dd></div>
              <div><dt>Run</dt><dd className="mono">{data.lineage_run || "-"}</dd></div>
            </dl>
            {graph.focus && (
              <a className="focus-chip" href="/lineage">
                Fokus: <span className="mono">{graph.focus}</span> <span aria-hidden="true">x</span>
                <span className="sr-only">Hapus fokus</span>
              </a>
            )}
          </div>
        </div>

        <div className="graph-frame">
          <div className="graph-scroll">
            <svg
              className="lineage-svg"
              style={{ minWidth: `${graph.width}px` }}
              viewBox={`0 0 ${graph.width} ${graph.height}`}
              role="group"
              aria-label="Graf lineage"
            >
              <defs>
                <marker id="ln-arrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" orient="auto">
                  <path d="M0,0 L10,5 L0,10 z" className="ln-head" />
                </marker>
                <marker id="ln-arrow-gold" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" orient="auto">
                  <path d="M0,0 L10,5 L0,10 z" className="ln-head gold" />
                </marker>
              </defs>

              {graph.bands.map((band) => (
                <rect
                  key={`band-${band.x}`}
                  className="ln-band"
                  x={band.x - 8}
                  y="28"
                  width={band.width + 16}
                  height={graph.height - 40}
                  rx="10"
                />
              ))}

              {graph.layers.map((layer) => (
                <text key={`layer-${layer.label}`} className="ln-layer" x={layer.x} y="16">
                  {layer.label} ({layer.count})
                </text>
              ))}

              <g className="ln-edges">
                {graph.edges.map((edge) => (
                  <path
                    key={`${edge.from}-${edge.to}-${edge.note || ""}`}
                    className={`ln-edge${edge.into_gold ? " into-gold" : ""}${edge.dim ? " dim" : ""}`}
                    d={edge.path}
                    markerEnd={`url(#${edge.into_gold ? "ln-arrow-gold" : "ln-arrow"})`}
                  >
                    <title>
                      {edge.from} ke {edge.to}{edge.note ? ` (${edge.note})` : ""}
                    </title>
                  </path>
                ))}
              </g>

              <g className="ln-nodes">
                {graph.nodes.map((node) => (
                  <a
                    key={node.id}
                    className={`ln-node ${node.layer}${node.is_table ? " table" : ""}${node.focus ? " is-focus" : ""}${node.dim ? " dim" : ""}`}
                    href={node.href}
                    aria-label={`${node.id}, ${node.layer}${node.is_table ? ", buka detail tabel" : ", sorot jalur"}`}
                  >
                    <title>{`${node.id} (${node.layer}${node.type ? `, ${node.type}` : ""})`}</title>
                    <rect x={node.x} y={node.y} width={node.w} height={node.h} rx="8" />
                    <rect className={`ln-rail ${node.layer}`} x={node.x + 2} y={node.y + 9} width="3" height={node.h - 18} rx="1.5" />
                    <text className="ln-name" x={node.x + 14} y={node.cy + 4}>{node.id}</text>
                  </a>
                ))}
              </g>
            </svg>
          </div>
        </div>
        <p className="graph-hint">
          Geser ke samping untuk melihat Bronze sampai Gold.
          {graph.focus ? ` Node fokus ${graph.focus} ada di kolom ${graph.focus_layer}.` : ""}
        </p>

        <ul className="ln-legend">
          <li><span className="ln-swatch" />Sumber dan dataset perantara</li>
          <li><span className="ln-swatch gold" />Tabel Gold, klik untuk detail</li>
          <li><span className="ln-swatch arrow" />Arah aliran data</li>
          {graph.focus && <li><span className="ln-swatch focus" />Node yang sedang difokuskan</li>}
        </ul>
      </section>

      {graph.focus && (
        <>
          <div className="focus-bar">
            <div>
              <span className="kicker">Fokus</span>
              <p className="focus-title mono">{graph.focus}</p>
              <p className="focus-count">
                {(graph.upstream || []).length} hulu, {(graph.downstream || []).length} hilir,{" "}
                {graph.visible_edge_total} dari {graph.edge_total} edge terkait.
              </p>
            </div>
            <div className="focus-actions">
              {graph.focus_detail && <a className="btn btn-light" href={graph.focus_detail}>Buka detail tabel</a>}
              <a className="btn btn-ghost" href="/lineage">Tampilkan semua</a>
            </div>
          </div>

          {((graph.upstream || []).length > 0 || (graph.downstream || []).length > 0) && (
            <div className="focus-lists">
              <div>
                <span className="kicker">Hulu</span>
                <p className="focus-links">
                  {(graph.upstream || []).length
                    ? graph.upstream.map((id) => <a className="chip" href={`/lineage?focus=${id}`} key={id}>{id}</a>)
                    : <span className="muted">Tidak ada, node ini sumber.</span>}
                </p>
              </div>
              <div>
                <span className="kicker">Hilir</span>
                <p className="focus-links">
                  {(graph.downstream || []).length
                    ? graph.downstream.map((id) => <a className="chip" href={`/lineage?focus=${id}`} key={id}>{id}</a>)
                    : <span className="muted">Tidak ada, node ini ujung.</span>}
                </p>
              </div>
            </div>
          )}
        </>
      )}

      {!graph.focus && graph.focus_missing && (
        <div className="notice">
          <strong>Node tidak ditemukan.</strong> <code>{graph.focus_label}</code> tidak ada di lineage,
          jadi seluruh graf ditampilkan. <a href="/lineage">Hapus fokus</a>.
        </div>
      )}

      <div className="edge-head">
        <h2 className="serif">Edge</h2>
        <p className="edge-sub">
          {graph.focus
            ? `${graph.visible_edge_total} edge pada jalur ${graph.focus}`
            : `${graph.edge_total} ketergantungan antar dataset`}
        </p>
      </div>
      <div className="table-wrap">
        <table className="data edge-table">
          <thead>
            <tr><th scope="col">Dari</th><th scope="col">Ke</th><th scope="col">Catatan</th></tr>
          </thead>
          <tbody>
            {graph.edges.map((edge) => (
              <tr key={`${edge.from}-${edge.to}-${edge.note || ""}`}>
                <td className="mono" data-label="Dari"><a href={`/lineage?focus=${edge.from}`}>{edge.from}</a></td>
                <td className="mono" data-label="Ke"><a href={`/lineage?focus=${edge.to}`}>{edge.to}</a></td>
                <td className="edge-note" data-label="Catatan">{edge.note}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
