import { useEffect, useMemo, useRef, useState } from "react";
import { PetaMap } from "./map/controller";
import { compact, fmtDate, getJson, nf, readInitialState, writeState } from "./api";
import Panel from "./components/Panel";
import Legend from "./components/Legend";

export default function App() {
  const initial = useMemo(readInitialState, []);
  const [applied, setApplied] = useState(initial);
  const [draft, setDraft] = useState(initial);
  const [base, setBase] = useState("satellite");
  const [layers, setLayers] = useState({
    cells: true,
    provinces: true,
    borders: true,
  });
  const [collapsed, setCollapsed] = useState(
    () => window.matchMedia("(max-width: 900px)").matches,
  );
  const [summary, setSummary] = useState([]);
  const [cells, setCells] = useState([]);
  const [provinces, setProvinces] = useState([]);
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

  // Tinggi header dipakai untuk menghitung tinggi peta.
  useEffect(() => {
    const setTop = () => {
      const header = document.querySelector(".site-header");
      if (!header) return;
      document.documentElement.style.setProperty(
        "--peta-top",
        `${header.offsetHeight}px`,
      );
    };
    setTop();
    const onResize = () => {
      setTop();
      ctrl.current?.resize();
    };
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
    let alive = true;
    setLoading(true);
    setError("");
    const summaryUrl = `/hotspots/summary?start=${encodeURIComponent(
      applied.start,
    )}&end=${encodeURIComponent(applied.end)}`;
    let cellUrl = `/cells/hotspots?date=${encodeURIComponent(
      applied.end,
    )}&limit=1000`;
    if (applied.province) {
      cellUrl += `&province=${encodeURIComponent(applied.province)}`;
    }

    Promise.all([getJson(summaryUrl), getJson(cellUrl).catch(() => ({ rows: [] }))])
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
    const parts = [`${fmtDate(applied.start)} – ${fmtDate(applied.end)}`];
    if (applied.province) parts.push(applied.province);
    else parts.push(`${nf.format(summary.length)} provinsi berdata`);
    if (cells.length) {
      parts.push(`${nf.format(cells.length)} sel pada ${fmtDate(applied.end)}`);
    }
    return parts.join(" · ");
  }, [applied, summary.length, cells.length]);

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

  return (
    <div
      className={`peta-shell${collapsed ? " is-collapsed" : ""}`}
      id="peta-shell"
      data-base={base}
    >
      <div
        className="peta-map"
        id="peta-map"
        ref={mapRef}
        role="application"
        aria-label="Peta sebaran hotspot"
      />

      <Panel
        draft={draft}
        onDraft={setDraft}
        onApply={apply}
        provinces={provinces}
        layers={layers}
        onLayer={setLayers}
        base={base}
        onBase={setBase}
        onCollapse={() => setCollapsed(true)}
        onFit={() => ctrl.current?.fitIndonesia()}
        stats={stats}
        coverage={coverage}
        loading={loading}
      />

      <button
        className="peta-reopen"
        type="button"
        onClick={() => setCollapsed(false)}
      >
        Filter
      </button>

      <Legend />

      <div className="peta-hint">
        Klik provinsi/sel untuk memfilter · klik peta kosong untuk reset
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
