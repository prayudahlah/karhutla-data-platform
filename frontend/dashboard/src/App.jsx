import { useEffect, useMemo, useRef, useState } from "react";
import { getJson, monthLong, monthSpan, nf, shiftDays, sum } from "./lib";
import { useChartTooltip } from "./chartTooltip";
import Kpis from "./components/Kpis";
import TrendPanel from "./components/TrendPanel";
import RankPanel from "./components/RankPanel";
import TierBreakdown from "./components/TierBreakdown";
import FrpChart from "./components/FrpChart";
import FrpRanking from "./components/FrpRanking";
import PredictionTab from "./components/PredictionTab";
import ProvinceTable from "./components/ProvinceTable";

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

function monthBounds(month) {
  const [year, mon] = String(month || "").split("-").map(Number);
  if (!year || !mon) return { start: "", end: "" };
  const lastDay = new Date(Date.UTC(year, mon, 0)).getUTCDate();
  return {
    start: `${month}-01`,
    end: `${month}-${String(lastDay).padStart(2, "0")}`,
  };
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
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [prediction, setPrediction] = useState(null);
  const [predictionHorizon, setPredictionHorizon] = useState(2);
  const [predictionNonce, setPredictionNonce] = useState(0);
  const [predictionLoading, setPredictionLoading] = useState(true);
  const [predictionError, setPredictionError] = useState("");
  const workspaceRef = useRef(null);
  const tooltipRef = useRef(null);

  useChartTooltip(workspaceRef, tooltipRef);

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

  useEffect(() => {
    let alive = true;
    setPredictionLoading(true);
    setPredictionError("");
    setPrediction(null);
    getJson(`/predictions/daily?horizon_days=${predictionHorizon}&limit=1000`)
      .then((data) => {
        if (alive) setPrediction(data);
      })
      .catch((err) => {
        if (alive) setPredictionError(err.message);
      })
      .finally(() => {
        if (alive) setPredictionLoading(false);
      });
    return () => {
      alive = false;
    };
  }, [predictionHorizon, predictionNonce]);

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

    Promise.all([
      getJson(`/hotspots/summary?${query.toString()}`),
      getJson(`/hotspots/daily/total?${query.toString()}&limit=1000`),
      getJson("/burn-scar/monthly?limit=1000"),
    ])
      .then(([summaryData, dailyData, monthlyData]) => {
        if (!alive) return;
        setSummary(summaryData.rows || []);
        setDaily(dailyData.rows || []);
        setMonthly(monthlyData.rows || []);
      })
      .catch((err) => {
        if (!alive) return;
        setSummary([]);
        setDaily([]);
        setMonthly([]);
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

  const scarMeta = useMemo(() => {
    const months = [
      ...new Set(monthly.map((row) => row.burn_month).filter(Boolean)),
    ].sort();
    const startMonth = applied.start.slice(0, 7);
    const endMonth = applied.end.slice(0, 7);
    const overlap = months.filter(
      (month) => month >= startMonth && month <= endMonth,
    );
    const latest = months[months.length - 1] || "";
    const bounds = latest ? monthBounds(latest) : { start: "", end: "" };
    return {
      months,
      overlap,
      latest,
      latestLabel: latest ? monthLong(latest) : "",
      availableLabel: monthSpan(months),
      periodLabel: monthSpan(overlap),
      latestStart: bounds.start,
      latestEnd: bounds.end,
    };
  }, [monthly, applied.start, applied.end]);

  const showLatestScarMonth = () => {
    if (!scarMeta.latestStart) return;
    const next = {
      ...applied,
      start: scarMeta.latestStart,
      end: scarMeta.latestEnd,
    };
    setApplied(next);
    setDraft(next);
    setError("");
    const query = new URLSearchParams({ start: next.start, end: next.end });
    if (next.province) query.set("province", next.province);
    window.history.replaceState(null, "", `?${query.toString()}`);
  };

  const scarCoverageNote = `Cakupan MCD64A1: ${
    scarMeta.availableLabel || "belum ada"
  } \u00b7 Oktober\u2013November 2026 belum tersedia (F-06).`;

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
    <div className="dash-workspace" ref={workspaceRef}>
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
                aria-selected={tab === "prediksi"}
                onClick={() => setTab("prediksi")}
              >
                Prediksi ML
              </button>
              <button
                className="dash-tab"
                type="button"
                role="tab"
                aria-selected={tab === "data"}
                onClick={() => setTab("data")}
              >
                Data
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

        {tab === "sebaran" && (
          <section className="dash-tabpanel" role="tabpanel">
            <div className="dash-panel-nav">
              <span>Eksplorasi peta hotspot, kualitas udara, cuaca, dan prediksi ada di halaman Peta.</span>
              <a className="dash-panel-link" href="/peta?mode=analitik">Buka Peta Analitik &rarr;</a>
            </div>
            <Kpis summary={summary} daily={daily} monthly={monthly} start={applied.start} end={applied.end} />

            <div className="dash-grid">
              <TrendPanel daily={daily} />
              <RankPanel
                title="Top 10 provinsi penyumbang hotspot"
                items={topItems}
                unit="hotspot"
                note={
                  topItems.length
                    ? `Top 10 = ${nf.format(
                        Math.round(topItems.reduce((acc, item) => acc + item.share, 0)),
                      )}% · ${Math.max(0, summary.length - 10)} provinsi sisanya`
                    : "Belum ada data pada rentang ini."
                }
              />
              <TierBreakdown summary={summary} />
              <RankPanel
                title="Top 5 provinsi luas terbakar (MCD64A1)"
                badge={
                  scarMeta.overlap.length ? scarMeta.periodLabel : "Belum tersedia"
                }
                items={scarItems}
                decimals={1}
                unit="km²"
                gold
                emptyText={
                  scarMeta.latest
                    ? `Data luas terbakar MCD64A1 belum tersedia untuk periode ini. Data terakhir tersedia: ${scarMeta.latestLabel}.`
                    : "Data luas terbakar MCD64A1 belum tersedia."
                }
                note={
                  scarItems.length
                    ? `${nf.format(
                        Math.round(scarItems.reduce((acc, item) => acc + item.value, 0) * 10) / 10,
                      )} km² · ${scarItems.length} provinsi teratas · data bulanan (bulan penuh). ${scarCoverageNote}`
                    : `${scarCoverageNote} Data bulanan ditampilkan per bulan penuh.`
                }
                footer={
                  !scarItems.length && scarMeta.latest ? (
                    <button
                      className="scar-action"
                      type="button"
                      onClick={showLatestScarMonth}
                    >
                      Lihat {scarMeta.latestLabel}
                    </button>
                  ) : null
                }
              />
              <FrpChart daily={daily} />
              <FrpRanking summary={summary} />
            </div>
          </section>
        )}

        {tab === "prediksi" && (
          <section className="dash-tabpanel" role="tabpanel">
            <div className="dash-panel-nav">
              <span>Peta sebaran risiko ML kini tersedia di halaman Peta mode Prediksi.</span>
              <a className="dash-panel-link" href="/peta?mode=prediksi">Buka Peta Prediksi &rarr;</a>
            </div>
            <PredictionTab
              prediction={prediction}
              loading={predictionLoading}
              error={predictionError}
              horizon={predictionHorizon}
              onHorizon={setPredictionHorizon}
              onRetry={() => setPredictionNonce((value) => value + 1)}
            />
          </section>
        )}

        {tab === "data" && (
          <section className="dash-tabpanel" role="tabpanel">
            <div className="dash-grid">
              <ProvinceTable
                summary={summary}
                monthly={monthly}
                start={applied.start}
                end={applied.end}
              />
            </div>
          </section>
        )}

        <p className="panel-note" style={{ marginTop: 14 }}>
          {tab !== "prediksi" && topShare
            ? `Provinsi teratas menyumbang ${topShare.toFixed(1)}% hotspot. `
            : ""}
          Data bersifat indikatif, bukan peringatan resmi.
        </p>
      </div>

      <div
        id="chart-tooltip"
        className="chart-tooltip"
        role="tooltip"
        aria-hidden="true"
        ref={tooltipRef}
      >
        <div className="tt-kicker" hidden />
        <div className="tt-title" hidden />
        <div className="tt-value" hidden />
        <div className="tt-sub" hidden />
      </div>
    </div>
  );
}
