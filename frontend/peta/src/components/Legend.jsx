export default function Legend() {
  return (
    <div className="peta-legend" aria-label="Legenda tier">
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
      <em>Radius ∝ jumlah hotspot</em>
    </div>
  );
}
