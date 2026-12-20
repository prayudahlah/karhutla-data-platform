import { useEffect, useMemo, useRef, useState } from "react";
import { PetaMap } from "./map/controller";
import {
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
import ProvinceDetailCard from "./components/ProvinceDetailCard";

export default function App() {
  const initial = useMemo(readInitialState, []);
  const [applied, setApplied] = useState(initial);
  const [debounced, setDebounced] = useState(initial);
  const [latestEnd, setLatestEnd] = useState("");
  const [base, setBase] = useState("satellite");
  const [metric, setMetric] = useState("hotspot");
  const [layers, setLayers] = useState({
    cells: true,
    borders: true,
    weatherFx: true,
  });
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
  const [airError, setAirError] = useState("");
  const [weatherError, setWeatherError] = useState("");
  const [selectedProvince, setSelectedProvince] = useState("");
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
        setSelectedProvince(name || "");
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

  // Ambil tanggal terbaru dari /health; bila URL belum membawa rentang, pakai 7 hari terakhir.
  useEffect(() => {
    let alive = true;
    getJson("/health")
      .then((data) => {
        if (!alive) return;
        const end = data.latest_date || "";
        if (!end) throw new Error("tanggal data terbaru tidak tersedia");
        setLatestEnd(end);
        if (!applied.start || !applied.end) {
          const next = {
            start: shiftDays(end, -6),
            end,
            province: applied.province,
          };
          setApplied(next);
          setDebounced(next);
        }
      })
      .catch(() => {
        if (!alive) return;
        if (!applied.start || !applied.end) {
          setNotice("Gagal mengambil rentang data terbaru. Pilih tanggal secara manual.");
          setLoading(false);
        }
      });
    return () => {
      alive = false;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const rangeInvalid = Boolean(
    applied.start && applied.end && applied.start > applied.end,
  );

  // Filter tanggal/provinsi diterapkan otomatis dengan debounce singkat.
  useEffect(() => {
    if (!applied.start || !applied.end || rangeInvalid) return;
    setNotice("");
    const timer = setTimeout(() => setDebounced({ ...applied }), 300);
    return () => clearTimeout(timer);
  }, [applied, rangeInvalid]);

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

  // Ambil data setiap filter berubah (setelah debounce).
  useEffect(() => {
    if (
      !debounced.start ||
      !debounced.end ||
      debounced.start > debounced.end
    ) {
      setLoading(false);
      return;
    }
    let alive = true;
    setLoading(true);
    setError("");
    const summaryUrl = `/hotspots/summary?start=${encodeURIComponent(
      debounced.start,
    )}&end=${encodeURIComponent(debounced.end)}`;
    const cellQuery = new URLSearchParams({
      start: debounced.start,
      end: debounced.end,
      limit: "1000",
      min_hotspot: "1",
    });
    if (debounced.province) cellQuery.set("province", debounced.province);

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
  }, [debounced]);

  // Kualitas udara: ringkasan agregat per provinsi untuk rentang terpilih.
  useEffect(() => {
    if (!debounced.start || !debounced.end || debounced.start > debounced.end) {
      setAir({});
      setAirError("");
      return;
    }
    let alive = true;
    setAirError("");
    const query = new URLSearchParams({
      start: debounced.start,
      end: debounced.end,
    });
    const number = (value) => {
      if (value === null || value === undefined || value === "") return null;
      const parsed = Number(value);
      return Number.isFinite(parsed) ? parsed : null;
    };
    getJson(`/air-quality/summary?${query.toString()}`)
      .then((data) => {
        if (!alive) return;
        const map = {};
        for (const row of data.rows || []) {
          if (!row.province) continue;
          map[row.province] = {
            value: number(row.pm25_mean),
            max: number(row.pm25_max),
            days: Number(row.days) || 0,
          };
        }
        setAir(map);
      })
      .catch(() => {
        if (!alive) return;
        setAir({});
        setAirError("Gagal memuat data kualitas udara.");
      });
    return () => {
      alive = false;
    };
  }, [debounced.start, debounced.end]);

  // Cuaca: ringkasan agregat per provinsi untuk rentang terpilih.
  useEffect(() => {
    if (!debounced.start || !debounced.end || debounced.start > debounced.end) {
      setWeather({});
      setWeatherError("");
      return;
    }
    let alive = true;
    setWeatherError("");
    const query = new URLSearchParams({
      start: debounced.start,
      end: debounced.end,
    });
    const number = (value) => {
      if (value === null || value === undefined || value === "") return null;
      const parsed = Number(value);
      return Number.isFinite(parsed) ? parsed : null;
    };
    getJson(`/weather/summary?${query.toString()}`)
      .then((data) => {
        if (!alive) return;
        const map = {};
        for (const row of data.rows || []) {
          if (!row.province) continue;
          map[row.province] = {
            value: number(row.temp_max_mean),
            max: number(row.temp_max_max),
            rh: number(row.rh_min_mean),
            rain: number(row.precip_mean),
            rainTotal: number(row.precip_sum),
            windMax: number(row.wind_speed_max),
            vpdMax: number(row.vpd_max),
            days: Number(row.days) || 0,
            completeDays: Number(row.weather_complete_days) || 0,
          };
        }
        setWeather(map);
      })
      .catch(() => {
        if (!alive) return;
        setWeather({});
        setWeatherError("Gagal memuat data cuaca.");
      });
    return () => {
      alive = false;
    };
  }, [debounced.start, debounced.end]);

  useEffect(() => {
    if (!ready) return;
    ctrl.current?.setSummary(summary, {
      start: debounced.start,
      end: debounced.end,
    });
  }, [summary, ready, debounced.start, debounced.end]);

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
    ctrl.current?.setProvince(debounced.province);
  }, [debounced.province, ready]);

  useEffect(() => {
    writeState(debounced);
  }, [debounced]);

  const stats = useMemo(() => {
    const chosen = debounced.province
      ? summary.filter((row) => row.province === debounced.province)
      : summary;
    const total = chosen.reduce(
      (acc, row) => acc + (Number(row.hotspot_count) || 0),
      0,
    );
    const frp = chosen.reduce((acc, row) => acc + (Number(row.frp_sum) || 0), 0);
    return {
      total,
      frp,
      provinces: debounced.province ? chosen.length : summary.length,
    };
  }, [summary, debounced.province]);

  const coverage = useMemo(() => {
    if (!debounced.start || !debounced.end) return "Menyiapkan rentang terbaru…";
    const parts = [`${fmtDate(debounced.start)} – ${fmtDate(debounced.end)}`];
    if (debounced.province) parts.push(debounced.province);
    else parts.push(`${nf.format(summary.length)} provinsi berdata`);
    if (cells.length) parts.push(`${nf.format(cells.length)} sel`);
    return parts.join(" · ");
  }, [debounced, summary.length, cells.length]);

  const layerNote = useMemo(() => {
    let base = "";
    if (metric === "air") {
      if (airError) base = airError;
      else {
        const rows = Object.values(air).filter((row) =>
          Number.isFinite(Number(row.value)),
        );
        if (!rows.length) base = "PM2.5 belum tersedia untuk rentang ini.";
        else {
          const mean =
            rows.reduce((acc, row) => acc + Number(row.value), 0) / rows.length;
          base = `Rata-rata PM2.5 ${nf1.format(mean)} µg/m³ dari ${rows.length} provinsi.`;
        }
      }
    } else if (metric === "weather") {
      if (weatherError) base = weatherError;
      else {
        const rows = Object.values(weather).filter((row) =>
          Number.isFinite(Number(row.value)),
        );
        if (!rows.length) base = "Cuaca belum tersedia untuk rentang ini.";
        else {
          const mean =
            rows.reduce((acc, row) => acc + Number(row.value), 0) / rows.length;
          base = `Suhu maksimum rata-rata ${nf1.format(mean)} °C dari ${rows.length} provinsi.`;
        }
      }
    }
    if (metric !== "hotspot" && layers.cells) {
      base = `${base} Overlay sel hotspot 0,25° juga aktif.`.trim();
    }
    return base;
  }, [metric, air, weather, airError, weatherError, layers.cells]);

  const activeLayerError =
    metric === "air" ? airError : metric === "weather" ? weatherError : "";
  const status = error
    ? `Gagal memuat data: ${error}`
    : rangeInvalid
      ? "Tanggal mulai harus sebelum tanggal selesai."
      : activeLayerError
        ? activeLayerError
        : notice
          ? notice
          : !loading && !summary.length
            ? `Tidak ada data untuk rentang ${fmtDate(debounced.start)} – ${fmtDate(debounced.end)}.`
            : metric === "hotspot" && !loading && !cells.length
              ? `Tidak ada sel hotspot pada ${fmtDate(debounced.end)}. Pilih tanggal lain.`
              : "";

  const updateFilters = (next) => {
    setApplied(next);
    setNotice("");
    if (next.province && next.province !== applied.province) {
      setSelectedProvince(next.province);
    }
  };

  const selectMetric = (name) => {
    setMetric(name);
    if (name !== "hotspot") {
      setLayers((current) =>
        current.cells ? { ...current, cells: false } : current,
      );
    }
  };

  const resetFilters = () => {
    const end = latestEnd || debounced.end || applied.end || "";
    const next = { start: end ? shiftDays(end, -6) : "", end, province: "" };
    setApplied(next);
    setDebounced(next);
    setNotice("");
    setSelectedProvince("");
  };

  const filterToProvince = (provinceName) => {
    setApplied({ ...applied, province: provinceName });
    setNotice("");
  };

  const selectedHotspot = useMemo(
    () => summary.find((row) => row.province === selectedProvince) || null,
    [summary, selectedProvince],
  );
  const selectedAir = selectedProvince ? air[selectedProvince] || null : null;
  const selectedWeather = selectedProvince
    ? weather[selectedProvince] || null
    : null;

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
        onFilters={updateFilters}
        rangeInvalid={rangeInvalid}
        onReset={resetFilters}
        provinces={provinces}
        layers={layers}
        onLayer={previewLayer}
        metric={metric}
        onMetric={selectMetric}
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

      <Legend metric={metric} showCells={layers.cells} />
      <ProvinceDetailCard
        province={selectedProvince}
        range={{ start: debounced.start, end: debounced.end }}
        hotspot={selectedHotspot}
        air={selectedAir}
        weather={selectedWeather}
        filterActive={debounced.province === selectedProvince}
        onFilter={filterToProvince}
        onClose={() => setSelectedProvince("")}
      />

      <div className="peta-hint">
        Klik provinsi atau marker untuk melihat detail · klik area kosong untuk menutup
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
