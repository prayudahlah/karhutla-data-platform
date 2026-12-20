const AIR_STOPS = ["#3f9e6f", "#8bc34a", "#ffcf33", "#ff8a3d", "#ff4d2e", "#b44bd8"];
const TEMP_STOPS = ["#3b82c4", "#4fb3a5", "#8bc34a", "#ffcf33", "#ff8a3d", "#ff4d2e"];

function TierLegend({ overlay = false }) {
  return (
    <div
      className={`peta-legend${overlay ? " peta-legend-overlay" : ""}`}
      aria-label={overlay ? "Legenda overlay sel hotspot" : "Legenda tier"}
    >
      {overlay ? <strong>Overlay sel hotspot 0,25°</strong> : null}
      <span>
        <i className="t-kuat" />
        Kuat
      </span>
      <span>
        <i className="t-sedang" />
        Sedang
      </span>
      <span>
        <i className="t-lemah" />
        Lemah
      </span>
      <span>
        <i className="t-kandidat" />
        Kandidat
      </span>
      <em>{overlay ? "Warna mengikuti tier bukti scar" : "Radius ∝ jumlah hotspot"}</em>
    </div>
  );
}

export default function Legend({ metric, showCells }) {
  let main;
  if (metric === "air") {
    main = (
      <div className="peta-legend peta-legend-scale" aria-label="Legenda PM2.5">
        <strong>PM2.5 (µg/m³)</strong>
        <div
          className="peta-scale"
          style={{ background: `linear-gradient(90deg, ${AIR_STOPS.join(",")})` }}
        />
        <div className="peta-scale-labels">
          <span>0</span>
          <span>35</span>
          <span>75</span>
          <span>150+</span>
        </div>
      </div>
    );
  } else if (metric === "weather") {
    main = (
      <div className="peta-legend peta-legend-scale" aria-label="Legenda suhu">
        <strong>Suhu maksimum (°C)</strong>
        <div
          className="peta-scale"
          style={{ background: `linear-gradient(90deg, ${TEMP_STOPS.join(",")})` }}
        />
        <div className="peta-scale-labels">
          <span>20</span>
          <span>28</span>
          <span>34</span>
          <span>40+</span>
        </div>
      </div>
    );
  } else {
    main = <TierLegend />;
  }

  return (
    <div className="peta-legend-wrap">
      {main}
      {showCells && metric !== "hotspot" ? <TierLegend overlay /> : null}
    </div>
  );
}
