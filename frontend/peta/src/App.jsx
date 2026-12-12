import { useEffect, useMemo, useRef, useState } from "react";
import { PetaMap } from "./map/controller";
import {
  DEFAULT_RANGE,
  compact,
  fmtDate,
  getJson,
  nf,
  nf1,
  readInitialState,
  shiftDays,
  writeState,
} from "./api";
import Panel from "./components/Panel";
import Legend from "./components/Legend";
import Nav from "./components/Nav";

export default function App() {
  const initial = useMemo(readInitialState, []);
  const [applied, setApplied] = useState(initial);
  const [draft, setDraft] = useState(initial);
  const [base, setBase] = useState("satellite");
  const [metric, setMetric] = useState("hotspot");
  const [layers, setLayers] = useState({ cells: true, borders: true });
  const [collapsed, setCollapsed] = useState(
    () => window.matchMedia("(max-width: 900px)").matches,
  );
  const [summary, setSummary] = useState([]);
  const [cells, setCells] = useState([]);
  const [provinces, setProvinces] = useState([]);
  const [air, setAir] = useState({});
  const [weather, setWeather] = useState({});
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [ready, setReady] = useState(false);

  const mapRef = useRef(null);
  const ctrl = useRef(null);
  const appliedRef = useRef(applied);

  useEffect(() => {
    appliedRef.current = applied;
  }, [applied]);

  // Inisialisasi peta sekali saja.
  useEffect(() => {
    const controller = new PetaMap(mapRef.current, {
      onSelectProvince: (name) => {
        const next = { ...appliedRef.current, province: name || "" };
        setDraft(next);
        setApplied(next);
        setNotice("");
      },
    });
    ctrl.current = controller;
    let alive = true;
    controller
      .loadProvinces()
      .catch(() => {})
      .finally(() => {
        if (alive) setReady(true);
      });

    return () => {
      alive = false;
      controller.destroy();
      ctrl.current = null;
    };
  }, []);

  // Ambil tanggal terakhir yang tersedia bila URL tidak membawa rentang.
  useEffect(() => {
    if (applied.start && applied.end) return;
    let alive = true;
    getJson("/hotspots/summary")
      .then((data) => {
        if (!alive) return;
        const last = (data.rows || []).reduce(
          (acc, row) => (row.last_date && row.last_date > acc ? row.last_date : acc),
          "",
        );
        const end = last || DEFAULT_RANGE.end;
        const next = {
          start: shiftDays(end, -6),
          end,
          province: applied.province,
        };
        setApplied(next);
        setDraft(next);
      })
      .catch(() => {
        if (!alive) return;
        const next = { ...DEFAULT_RANGE, province: applied.province };
        setApplied(next);
        setDraft(next);
      });
    return () => {
      alive = false;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  // Tinggi peta penuh; header portal disembunyikan oleh peta.css.
  useEffect(() => {
    const onResize = () => ctrl.current?.resize();
    window.addEventListener("resize", onResize);
    return () => window.removeEventListener("resize", onResize);
  }, []);

  useEffect(() => {
    getJson("/meta/provinces")
      .then((data) => setProvinces(data.provinces || []))
      .catch(() => {});
  }, []);

  // Ambil data setiap filter diterapkan.
  useEffect(() => {
    if (!applied.start || !applied.end) return;
    let alive = true;
    setLoading(true);
    setError("");
    const summaryUrl = `/hotspots/summary?start=${encodeURIComponent(
      applied.start,
    )}&end=${encodeURIComponent(applied.end)}`;
    const cellQuery = new URLSearchParams({
      start: applied.start,
      end: applied.end,
      limit: "1000",
      min_hotspot: "1",
    });
    if (applied.province) cellQuery.set("province", applied.province);

    Promise.all([
      getJson(summaryUrl),
      getJson(`/cells/hotspots?${cellQuery.toString()}`).catch(() => ({ rows: [] })),
    ])
      .then(([summaryData, cellData]) => {
        if (!alive) return;
        setSummary(summaryData.rows || []);
        setCells(cellData.rows || []);
      })
      .catch((err) => {
        if (!alive) return;
        setSummary([]);
        setCells([]);
        setError(err.message);
      })
      .finally(() => {
        if (alive) setLoading(false);
      });

    return () => {
      alive = false;
    };
  }, [applied]);

  // Kualitas udara: rata-rata PM2.5 per provinsi pada rentang terpilih.
  useEffect(() => {
    if (metric !== "air" || !applied.start || !applied.end) {
      setAir({});
      return;
    }
    let alive = true;
    const query = new URLSearchParams({
      start: applied.start,
      end: applied.end,
      limit: "1000",
    });
    if (applied.province) query.set("province", applied.province);
    getJson(`/air-quality/daily?${query.toString()}`)
      .then((data) => {
        if (!alive) return;
        const acc = {};
        for (const row of data.rows || []) {
          const value = Number(row.pm25_mean);
          if (!Number.isFinite(value)) continue;
          const name = row.province;
          const entry = acc[name] || { sum: 0, n: 0, max: 0 };
          entry.sum += value;
          entry.n += 1;
          entry.max = Math.max(entry.max, Number(row.pm25_max) || value);
          acc[name] = entry;
        }
        const map = {};
        for (const [name, entry] of Object.entries(acc)) {
          map[name] = {
            value: entry.sum / entry.n,
            max: entry.max,
            days: entry.n,
          };
        }
        setAir(map);
      })
      .catch(() => {
        if (alive) setAir({});
      });
    return () => {
      alive = false;
    };
  }, [metric, applied.start, applied.end, applied.province]);

  // Cuaca: suhu maksimum rata-rata per provinsi pada rentang terpilih.
  useEffect(() => {
    if (metric !== "weather" || !applied.start || !applied.end) {
      setWeather({});
      return;
    }
    let alive = true;
    const query = new URLSearchParams({
      start: applied.start,
      end: applied.end,
      limit: "1000",
    });
    if (applied.province) query.set("province", applied.province);
    getJson(`/weather/daily?${query.toString()}`)
      .then((data) => {
        if (!alive) return;
        const acc = {};
        for (const row of data.rows || []) {
          const temp = Number(row.temp_max);
          if (!Number.isFinite(temp)) continue;
          const name = row.province;
          const entry = acc[name] || { sum: 0, n: 0, rain: 0, rh: 0, rhN: 0 };
          entry.sum += temp;
          entry.n += 1;
          entry.rain += Number(row.precip_sum) || 0;
          if (Number.isFinite(Number(row.rh_min))) {
            entry.rh += Number(row.rh_min);
            entry.rhN += 1;
          }
          acc[name] = entry;
        }
        const map = {};
        for (const [name, entry] of Object.entries(acc)) {
          map[name] = {
            value: entry.sum / entry.n,
            rain: entry.rain / entry.n,
            rh: entry.rhN ? entry.rh / entry.rhN : null,
            days: entry.n,
          };
        }
        setWeather(map);
      })
      .catch(() => {
        if (alive) setWeather({});
      });
    return () => {
      alive = false;
    };
  }, [metric, applied.start, applied.end, applied.province]);

  useEffect(() => {
    if (!ready) return;
    ctrl.current?.setSummary(summary, {
      start: applied.start,
      end: applied.end,
    });
  }, [summary, ready, applied.start, applied.end]);

  useEffect(() => {
    if (!ready) return;
    ctrl.current?.setCells(cells);
  }, [cells, ready]);

  useEffect(() => {
    if (!ready) return;
    ctrl.current?.setBase(base);
  }, [base, ready]);

  useEffect(() => {
    if (!ready) return;
    ctrl.current?.setLayers(layers);
  }, [layers, ready]);

  useEffect(() => {
    if (!ready) return;
    ctrl.current?.setMetric(metric);
  }, [metric, ready]);

  useEffect(() => {
    if (!ready) return;
    ctrl.current?.setAir(air);
  }, [air, ready]);

  useEffect(() => {
    if (!ready) return;
    ctrl.current?.setWeather(weather);
  }, [weather, ready]);

  useEffect(() => {
    if (!ready) return;
    ctrl.current?.setProvince(applied.province);
  }, [applied.province, ready]);

  useEffect(() => {
    writeState(applied);
  }, [applied]);

  const stats = useMemo(() => {
    const chosen = applied.province
      ? summary.filter((row) => row.province === applied.province)
      : summary;
    const total = chosen.reduce(
      (acc, row) => acc + (Number(row.hotspot_count) || 0),
      0,
    );
    const frp = chosen.reduce((acc, row) => acc + (Number(row.frp_sum) || 0), 0);
    return {
      total,
      frp,
      provinces: applied.province ? chosen.length : summary.length,
    };
  }, [summary, applied.province]);

  const coverage = useMemo(() => {
    if (!applied.start || !applied.end) return "Menyiapkan rentang terbaru…";
    const parts = [`${fmtDate(applied.start)} – ${fmtDate(applied.end)}`];
    if (applied.province) parts.push(applied.province);
    else parts.push(`${nf.format(summary.length)} provinsi berdata`);
    if (cells.length) parts.push(`${nf.format(cells.length)} sel`);
    return parts.join(" · ");
  }, [applied, summary.length, cells.length]);

  const layerNote = useMemo(() => {
    if (metric === "air") {
      const rows = Object.values(air);
      if (!rows.length) return "PM2.5 belum tersedia untuk rentang ini.";
      const mean = rows.reduce((acc, row) => acc + row.value, 0) / rows.length;
      return `Rata-rata PM2.5 ${nf1.format(mean)} µg/m³ dari ${rows.length} provinsi.`;
    }
    if (metric === "weather") {
      const rows = Object.values(weather);
      if (!rows.length) return "Cuaca belum tersedia untuk rentang ini.";
      const mean = rows.reduce((acc, row) => acc + row.value, 0) / rows.length;
      return `Suhu maksimum rata-rata ${nf1.format(mean)} °C dari ${rows.length} provinsi.`;
    }
    return "";
  }, [metric, air, weather]);

  const status =
    error
      ? `Gagal memuat data: ${error}`
      : notice
        ? notice
        : !loading && !summary.length
          ? `Tidak ada data untuk rentang ${fmtDate(applied.start)} – ${fmtDate(applied.end)}.`
          : !loading && !cells.length
            ? `Tidak ada sel hotspot pada ${fmtDate(applied.end)}. Pilih tanggal lain.`
            : "";

  const apply = () => {
    if (!draft.start || !draft.end) return;
    if (draft.start > draft.end) {
      setNotice("Tanggal mulai harus sebelum tanggal selesai.");
      return;
    }
    setNotice("");
    setApplied({ ...draft });
  };

  const toggleMetric = (name) => {
    setMetric((current) => (current === name ? "hotspot" : name));
  };

  const previewLayer = (next) => {
    setLayers((current) => ({ ...current, ...next }));
  };

  return (
    <div
      className={`peta-shell${collapsed ? " is-collapsed" : ""}`}
      id="peta-shell"
      data-base={base}
      data-metric={metric}
    >
      <div
        className="peta-map"
        id="peta-map"
        ref={mapRef}
        role="application"
        aria-label="Peta sebaran hotspot"
      />

      <Nav />

      <Panel
        applied={applied}
        draft={draft}
        onDraft={setDraft}
        onApply={apply}
        provinces={provinces}
        layers={layers}
        onLayer={previewLayer}
        metric={metric}
        onMetric={toggleMetric}
        base={base}
        onBase={setBase}
        onCollapse={() => setCollapsed(true)}
        onFit={() => ctrl.current?.fitIndonesia()}
        stats={stats}
        coverage={coverage}
        loading={loading}
        note={layerNote}
      />

      <button
        className="peta-reopen"
        type="button"
        onClick={() => setCollapsed(false)}
      >
        <span aria-hidden="true">☰</span> Filter
      </button>

      <Legend metric={metric} />

      <div className="peta-hint">
        Klik provinsi atau sel untuk memfilter · klik area kosong untuk reset
      </div>
      <div
        className="peta-status"
        role="status"
        aria-live="polite"
        hidden={!status}
      >
        {status}
      </div>
    </div>
  );
}
