export default function AdminPage({ data }) {
  const services = data.services || [];

  return (
    <div className="shell">
      <div className="page-head">
        <div className="kicker">Area terbatas</div>
        <h1 className="serif">Halaman admin.</h1>
        <p className="lead">
          Halaman ini hanya bisa dibuka lewat Caddy dengan grup admin. Viewer yang mencoba
          akan dihentikan Authelia dengan 403.
        </p>
      </div>

      {data.user ? (
        <dl className="kv">
          <dt>Remote-User</dt><dd className="mono">{data.user}</dd>
          <dt>Remote-Groups</dt><dd className="mono">{data.groups || "-"}</dd>
        </dl>
      ) : (
        <div className="notice">
          Tidak ada header identitas. Halaman dibuka langsung, bukan lewat Caddy dan Authelia.
        </div>
      )}

      {services.length > 0 && (
        <>
          <h2 className="serif">Layanan operasional.</h2>
          <ul>
            {services.map((service) => (
              <li key={service.name}>
                <a href={service.url}>{service.name}</a> — {service.note}
              </li>
            ))}
          </ul>
        </>
      )}

      <p className="lead">
        Akses sensitif dicatat ke <span className="mono">data/audit/access.jsonl</span>. Port API
        langsung hanya untuk pengembangan; produksi lewat Caddy/Authelia.
      </p>
    </div>
  );
}
