import { useEffect, useMemo, useState } from "react";
import { getJson, nf, shiftDays, sum } from "./lib";
import Kpis from "./components/Kpis";
import MapPanel from "./components/MapPanel";
import TrendPanel from "./components/TrendPanel";
import RankPanel from "./components/RankPanel";
import DonutPanel from "./components/DonutPanel";
import DetailTab from "./components/DetailTab";

const FALLBACK_RANGE = { start: "2026-12-06", end: "2026-12-12", province: "" };

function readRangeFromUrl() {
  const query = new URLSearchParams(window.location.search);
  return {
    start: query.get("start") || "",
    end: query.get("end") || "",
    province: query.get("province") || "",
  };
}

function openPicker(event) {
  const input = event.currentTarget;
  if (input && typeof input.showPicker === "function") {
    try {
      input.showPicker();
    } catch {
      /* picker tidak tersedia */
    }
  }
}

function readTheme() {
  try {
    const saved = localStorage.getItem("jagahutan-theme");
    return saved === "light" ? "light" : "dark";
  } catch {
    return "dark";
  }
}

export default function App() {
  const [theme, setTheme] = useState(readTheme);
  const [tab, setTab] = useState("sebaran");
  const [applied, setApplied] = useState(readRangeFromUrl);
  const [draft, setDraft] = useState(readRangeFromUrl);
  const [provinces, setProvinces] = useState([]);
  const [summary, setSummary] = useState([]);
  const [daily, setDaily] = useState([]);
  const [monthly, setMonthly] = useState([]);
  const [cells, setCells] = useState([]);
  const [predictions, setPredictions] = useState({ rows: [], total: 0 });
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    document.documentElement.dataset.theme = theme;
    try {
      localStorage.setItem("jagahutan-theme", theme);
    } catch {
      /* diabaikan */
    }
  }, [theme]);

  useEffect(() => {
    getJson("/meta/provinces")
      .then((data) => setProvinces(data.provinces || []))
      .catch(() => {});
  }, []);

  // Rentang awal mengikuti URL, atau tanggal terakhir yang ada di Gold.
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
        const end = last || FALLBACK_RANGE.end;
        const next = { start: shiftDays(end, -6), end, province: "" };
        setApplied(next);
        setDraft(next);
      })
      .catch(() => {
        if (!alive) return;
        setApplied(FALLBACK_RANGE);
        setDraft(FALLBACK_RANGE);
      });
    return () => {
      alive = false;
    };
  }, []);

  useEffect(() => {
    if (!applied.start || !applied.end) return;
    let alive = true;
    setLoading(true);
    setError("");

    const query = new URLSearchParams({
      start: applied.start,
      end: applied.end,
    });
    if (applied.province) query.set("province", applied.province);

    const cellQuery = new URLSearchParams({
      start: applied.start,
      end: applied.end,
      limit: "1000",
      min_hotspot: "1",
    });
    if (applied.province) cellQuery.set("province", applied.province);

    const predQuery = new URLSearchParams({
      date: applied.end,
      horizon_days: "2",
      limit: "1000",
    });
    if (applied.province) predQuery.set("province", applied.province);

    Promise.all([
      getJson(`/hotspots/summary?${query.toString()}`),
      getJson(`/hotspots/daily/total?${query.toString()}&limit=1000`),
      getJson("/burn-scar/monthly?limit=1000"),
      getJson(`/cells/hotspots?${cellQuery.toString()}`).catch(() => ({ rows: [] })),
      getJson(`/predictions/daily?${predQuery.toString()}`).catch(() => ({ rows: [], total: 0 })),
    ])
      .then(([summaryData, dailyData, monthlyData, cellData, predData]) => {
        if (!alive) return;
        setSummary(summaryData.rows || []);
        setDaily(dailyData.rows || []);
        setMonthly(monthlyData.rows || []);
        setCells(cellData.rows || []);
        setPredictions({
          rows: predData.rows || [],
          total: predData.total ?? predData.count ?? (predData.rows || []).length,
          tierCounts: predData.tier_counts || null,
          modelVersion: predData.model_version || "",
        });
      })
      .catch((err) => {
        if (!alive) return;
        setSummary([]);
        setDaily([]);
        setMonthly([]);
        setCells([]);
        setPredictions({ rows: [], total: 0, tierCounts: null, modelVersion: "" });
        setError(err.message);
      })
      .finally(() => {
        if (alive) setLoading(false);
      });

    return () => {
      alive = false;
    };
  }, [applied]);

  const totalHotspot = sum(summary, "hotspot_count");

  const topItems = useMemo(
    () =>
      [...summary]
        .filter((row) => Number(row.hotspot_count) > 0)
        .sort((a, b) => b.hotspot_count - a.hotspot_count)
        .slice(0, 10)
        .map((row) => ({
          name: row.province,
          value: row.hotspot_count,
          share: totalHotspot ? (row.hotspot_count / totalHotspot) * 100 : 0,
        })),
    [summary, totalHotspot],
  );

  const topShare = topItems[0]?.share || 0;

  const scarItems = useMemo(() => {
    const startMonth = applied.start.slice(0, 7);
    const endMonth = applied.end.slice(0, 7);
    const byProvince = new Map();
    monthly
      .filter((row) => row.burn_month >= startMonth && row.burn_month <= endMonth)
      .forEach((row) => {
        byProvince.set(
          row.province,
          (byProvince.get(row.province) || 0) + (Number(row.scar_area_km2) || 0),
        );
      });
    const total = [...byProvince.values()].reduce((acc, value) => acc + value, 0);
    return [...byProvince.entries()]
      .sort((a, b) => b[1] - a[1])
      .slice(0, 5)
      .map(([name, value]) => ({ name, value, share: total ? (value / total) * 100 : 0 }));
  }, [monthly, applied.start, applied.end]);

  const donutValues = useMemo(
    () => ({
      kuat: sum(summary, "hotspot_kuat"),
      sedang: sum(summary, "hotspot_sedang"),
      lemah: sum(summary, "hotspot_lemah"),
      kandidat: sum(summary, "hotspot_kandidat"),
    }),
    [summary],
  );

  const donutTotal = Object.values(donutValues).reduce((acc, value) => acc + value, 0);

  const apply = (event) => {
    event.preventDefault();
    if (!draft.start || !draft.end) return;
    if (draft.start > draft.end) {
      setError("Tanggal mulai harus sebelum tanggal selesai.");
      return;
    }
    setApplied({ ...draft });
    const query = new URLSearchParams({ start: draft.start, end: draft.end });
    if (draft.province) query.set("province", draft.province);
    window.history.replaceState(null, "", `?${query.toString()}`);
  };

  return (
    <div className="dash-workspace">
      <div className="shell dash-wrap">
        <div className="dash-controlbar">
          <div className="dash-tabbar">
            <div className="dash-tabs" role="tablist" aria-label="Bagian dashboard">
              <button
                className="dash-tab"
                type="button"
                role="tab"
                aria-selected={tab === "sebaran"}
                onClick={() => setTab("sebaran")}
              >
                Ringkasan visual
              </button>
              <button
                className="dash-tab"
                type="button"
                role="tab"
                aria-selected={tab === "tren"}
                onClick={() => setTab("tren")}
              >
                Detail &amp; prediksi
              </button>
            </div>
            <button
              className="theme-toggle"
              type="button"
              aria-pressed={theme === "light"}
              aria-label="Ganti tema"
              onClick={() => setTheme(theme === "light" ? "dark" : "light")}
            >
              <svg className="theme-icon sun" width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" aria-hidden="true">
                <circle cx="12" cy="12" r="4" />
                <path d="M12 2v2M12 20v2M2 12h2M20 12h2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M19.1 4.9l-1.4 1.4M6.3 17.7l-1.4 1.4" />
              </svg>
              <svg className="theme-icon moon" width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
                <path d="M21 12.8A9 9 0 1 1 11.2 3 7 7 0 0 0 21 12.8z" />
              </svg>
              <span className="theme-label">{theme === "light" ? "Gelap" : "Terang"}</span>
            </button>
          </div>

          <form className="dash-toolbar dash-form-row" onSubmit={apply} aria-label="Filter data">
            <label className="dash-field">
              Mulai
              <input
                type="date"
                value={draft.start}
                onClick={openPicker}
                onChange={(event) => setDraft({ ...draft, start: event.target.value })}
              />
            </label>
            <label className="dash-field">
              Selesai
              <input
                type="date"
                value={draft.end}
                onClick={openPicker}
                onChange={(event) => setDraft({ ...draft, end: event.target.value })}
              />
            </label>
            <label className="dash-field">
              Provinsi
              <select
                value={draft.province}
                onChange={(event) => setDraft({ ...draft, province: event.target.value })}
              >
                <option value="">Semua provinsi</option>
                {provinces.map((name) => (
                  <option key={name} value={name}>
                    {name}
                  </option>
                ))}
              </select>
            </label>
            <button className="btn btn-primary" type="submit" disabled={loading}>
              {loading ? "Memuat…" : "Terapkan"}
            </button>
          </form>
        </div>

        {error && (
          <div className="notice dash-error" role="alert">
            {error}
          </div>
        )}

        {tab === "sebaran" ? (
          <section className="dash-tabpanel" role="tabpanel">
            <Kpis summary={summary} daily={daily} monthly={monthly} start={applied.start} end={applied.end} />

            <div className="dash-grid">
              <MapPanel cells={cells} summary={summary} start={applied.start} end={applied.end} />
              <TrendPanel daily={daily} />
              <RankPanel
                kicker="Provinsi"
                title="Top 10 provinsi penyumbang hotspot"
                sub="Peringkat pangsa dari total hotspot"
                items={topItems}
                note={
                  topItems.length
                    ? `Top 10 = ${nf.format(
                        Math.round(topItems.reduce((acc, item) => acc + item.share, 0)),
                      )}% · ${Math.max(0, summary.length - 10)} provinsi sisanya`
                    : "Belum ada data pada rentang ini."
                }
              />
              <DonutPanel
                values={donutValues}
                note={donutTotal ? `Kandidat ${((donutValues.kandidat / donutTotal) * 100).toFixed(1)}% dari total` : "—"}
              />
              <RankPanel
                kicker="Luas terbakar"
                title="Top 5 provinsi luas terbakar"
                sub="Luas scar · km²"
                items={scarItems}
                decimals={1}
                gold
                note={
                  scarItems.length
                    ? `${nf.format(
                        Math.round(scarItems.reduce((acc, item) => acc + item.value, 0) * 10) / 10,
                      )} km² · ${scarItems.length} provinsi teratas`
                    : "Belum ada data scar pada rentang ini."
                }
              />
            </div>
          </section>
        ) : (
          <section className="dash-tabpanel" role="tabpanel">
            <DetailTab
              daily={daily}
              predictions={predictions}
              modelVersion={predictions.modelVersion}
              start={applied.start}
              end={applied.end}
            />
          </section>
        )}

        <p className="panel-note" style={{ marginTop: 14 }}>
          {topShare ? `Provinsi teratas menyumbang ${topShare.toFixed(1)}% hotspot. ` : ""}
          Data bersifat indikatif, bukan peringatan resmi.
        </p>
      </div>
    </div>
  );
}
