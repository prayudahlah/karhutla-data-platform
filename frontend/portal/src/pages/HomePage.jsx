export default function HomePage({ data }) {
  const stats = data.stats || {};
  const levels = stats.levels || {};
  const periodLabel = stats.period_label || "September 2026";
  const dash = "\u2014";
  const services = data.services || [];
  const user = data.user || "";
  const dashboardUrl = data.dashboard_url || "/dashboard";

  return (
    <>
      <section className="hero">
        <div className="hero-glow" />
        <svg
          className="treeline"
          viewBox="0 0 1440 300"
          preserveAspectRatio="xMidYMax slice"
          aria-hidden="true"
          fill="#07110C"
        >
          <path d="M-20,300 L12,120 L43,300 L46,79 L83,300 L63,157 L87,300 L104,78 L144,300 L129,165 L158,300 L172,88 L203,300 L217,136 L242,300 L248,126 L271,300 L308,114 L339,300 L342,138 L373,300 L370,85 L394,300 L424,94 L458,300 L460,117 L487,300 L496,59 L526,300 L515,104 L537,300 L566,101 L604,300 L596,75 L631,300 L640,107 L676,300 L674,139 L703,300 L703,114 L726,300 L744,169 L781,300 L792,109 L831,300 L830,60 L862,300 L851,130 L875,300 L902,129 L938,300 L933,133 L966,300 L978,98 L1018,300 L996,98 L1021,300 L1052,165 L1081,300 L1082,120 L1108,300 L1124,135 L1155,300 L1156,174 L1179,300 L1201,159 L1232,300 L1242,97 L1264,300 L1287,107 L1319,300 L1309,75 L1333,300 L1356,131 L1392,300 L1385,146 L1415,300 L1426,140 L1458,300 Z" />
        </svg>

        <div className="hero-inner">
          <h1 className="serif">Jaga yang hijau.<br />Pantau yang menyala.</h1>
          <p className="hero-lead">
            Platform data kebakaran hutan dan lahan: titik panas satelit, luas terbakar,
            cuaca, sampai tabel yang siap dipakai model dan dashboard.
          </p>
          <div className="hero-cta">
            <a className="btn btn-primary" href="#peta">Lihat peta risiko</a>
            <a className="btn btn-ghost" href="/catalog">Jelajahi katalog</a>
          </div>
          <div className="hero-number">
            <b className="mono">{stats.hotspot_total_label || dash}</b>
            <span>titik panas terdeteksi pada {periodLabel}</span>
          </div>
        </div>
      </section>

      <div className="stats">
        <div className="stat"><div className="kicker">Terkonfirmasi scar</div><div className="mono num">{stats.confirmed_ratio_label || dash}</div><div className="sub">kuat + sedang, {stats.confirmed_total_label || dash} titik</div></div>
        <div className="stat"><div className="kicker">Luas terbakar</div><div className="mono num">{stats.scar_area_label || dash} km²</div><div className="sub">{periodLabel}, MCD64A1</div></div>
        <div className="stat"><div className="kicker">Wilayah</div><div className="mono num">{stats.province_count_label || dash}</div><div className="sub">provinsi, FIRMS</div></div>
        <div className="stat"><div className="kicker">Data siap model</div><div className="mono num">{stats.cell_days_label || dash}</div><div className="sub">sel-hari Gold {periodLabel}, 0,25 derajat</div></div>
      </div>

      <div className="shell">
        <p className="footnote" style={{ marginTop: 16 }}>
          Angka bersifat indikatif dari periode {periodLabel}, bukan peringatan resmi.
        </p>
      </div>

      {!data.catalog_present && (
        <div className="shell">
          <div className="notice">
            <strong>Katalog belum ada.</strong> Jalankan <code>task gold-catalog</code>, lalu muat ulang halaman ini.
          </div>
        </div>
      )}

      <section className="section" id="peta">
        <div className="split">
          <div>
            <div className="kicker">Peta interaktif</div>
            <h2 className="serif">Sebaran titik panas per provinsi.</h2>
            <p className="lead">
              Filter waktu dan provinsi, lapisan hotspot per tingkat bukti, serta luas terbakar
              bulanan. Setiap sel menampilkan jumlah deteksi dan tier keyakinannya.
            </p>
            <a className="link-arrow" href="/catalog" style={{ marginTop: 24 }}>Buka data di katalog →</a>
          </div>
          <div className="map-preview">
            <svg viewBox="0 0 600 420" fill="none" stroke="#2C5240" strokeWidth="1.2" aria-hidden="true">
              <path d="M-10 300C90 240 140 330 240 270S400 180 610 240" />
              <path d="M-10 250C100 190 150 280 250 220S400 130 610 190" />
              <path d="M-10 200C110 140 160 230 260 170S400 80 610 140" />
              <path d="M-10 350C80 300 150 380 230 320S410 240 610 300" />
              <path d="M-10 160C120 100 170 190 270 130S400 40 610 100" />
            </svg>
            <span className="map-dot a" /><span className="map-dot b" /><span className="map-dot c" /><span className="map-dot d" />
            <div className="map-legend">
              <span><i style={{ background: "#FF5A2B" }} />tinggi</span>
              <span><i className="ring" />sedang</span>
              <span><i className="small" style={{ background: "#FFB02E" }} />rendah</span>
            </div>
            <div className="map-caption mono">Pratinjau tampilan peta; buka menu Peta untuk data aktual</div>
          </div>
        </div>
      </section>

      <section className="section" id="tingkat">
        <div className="kicker">Tingkat bukti</div>
        <h2 className="serif">Empat tingkat bukti scar.</h2>
        <div className="levels">
          <div className="level" style={{ "--tone": "#EAF3EC" }}>
            <h3>Kuat</h3><span className="count mono">{levels.kuat?.count_label || dash} titik ({levels.kuat?.pct_label || dash})</span>
            <p>Scar terdeteksi dalam 3 hari dari titik panas. Bukti paling meyakinkan.</p>
          </div>
          <div className="level" style={{ "--tone": "#A9C6B6" }}>
            <h3>Sedang</h3><span className="count mono">{levels.sedang?.count_label || dash} titik ({levels.sedang?.pct_label || dash})</span>
            <p>Scar muncul 4 sampai 7 hari kemudian. Masih kuat, tetapi ada jeda.</p>
          </div>
          <div className="level" style={{ "--tone": "#6F8E7E" }}>
            <h3>Lemah</h3><span className="count mono">{levels.lemah?.count_label || dash} titik ({levels.lemah?.pct_label || dash})</span>
            <p>Jarak 8 sampai 14 hari. Bisa api membara, bisa juga peristiwa lain.</p>
          </div>
          <div className="level" style={{ "--tone": "#46604F" }}>
            <h3>Kandidat</h3><span className="count mono">{levels.kandidat?.count_label || dash} titik ({levels.kandidat?.pct_label || dash})</span>
            <p>Tidak ada scar dalam 14 hari. Belum bisa dipastikan terbakar.</p>
          </div>
        </div>
        <p className="footnote">Tingkat ini menunjukkan kekuatan bukti scar, bukan tingkat bahaya.</p>
      </section>

      <section className="section" id="sumber">
        <h2 className="serif">Sumber data dan jadwal pembaruannya.</h2>
        <div className="tiles">
          <a className="tile" href="/lineage"><div><h3>FIRMS</h3><p>Titik panas VIIRS dan MODIS, dipantau tiap 10 menit, dialirkan lewat antrean event.</p></div><div className="tag">Stream / near real time</div></a>
          <a className="tile" href="/lineage"><div><h3>MCD64A1</h3><p>Luas terbakar bulanan 500 meter, dipakai sebagai bukti scar untuk melabeli titik panas.</p></div><div className="tag">Batch / bulanan</div></a>
          <a className="tile" href="/lineage"><div><h3>Open-Meteo</h3><p>Cuaca dan kualitas udara per provinsi, menjadi fitur harian untuk model risiko.</p></div><div className="tag">Batch / harian</div></a>
        </div>
      </section>

      {user && services.length > 0 && (
        <section className="section" id="layanan">
          <div className="kicker">Layanan internal</div>
          <h2 className="serif">Masuk sekali, buka layanan lain.</h2>
          <div className="tiles">
            {services.map((service) => (
              <a className="tile" href={service.url} key={service.name}>
                <div><h3>{service.name}</h3><p>{service.note}</p></div>
                <div className="tag">Buka {service.name} →</div>
              </a>
            ))}
          </div>
          <p className="footnote">Prefect hanya terbuka untuk admin. Semua dashboard analitik tersedia dari dashboard React aplikasi.</p>
        </section>
      )}

      <section className="closing" id="masuk">
        <div className="closing-box">
          <div>
            <h2 className="serif">Masuk untuk melihat data dan laporan.</h2>
            <p>Akses dibedakan per peran: viewer untuk membaca, operator untuk menjalankan job, admin untuk mengelola layanan.</p>
            <p className="footnote" style={{ marginTop: 12 }}>Tombol masuk akan mengarahkan ke halaman login SSO.</p>
          </div>
          <div className="hero-cta">
            <a className="btn btn-primary" href={dashboardUrl}>Buka dashboard</a>
            <a className="btn btn-ghost" href="/docs" style={{ borderColor: "#6F9A85" }}>Baca dokumentasi</a>
          </div>
        </div>
      </section>
    </>
  );
}
