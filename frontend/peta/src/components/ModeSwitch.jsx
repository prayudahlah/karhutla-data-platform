const MODES = [
  { key: "analitik", label: "Analitik" },
  { key: "prediksi", label: "Prediksi" },
];

export default function ModeSwitch({ mode, onMode }) {
  return (
    <div className="peta-mode-switch" role="tablist" aria-label="Mode halaman peta">
      {MODES.map((item) => (
        <button
          key={item.key}
          type="button"
          role="tab"
          aria-selected={mode === item.key}
          className={mode === item.key ? "is-active" : ""}
          onClick={() => onMode(item.key)}
        >
          {item.label}
        </button>
      ))}
    </div>
  );
}
