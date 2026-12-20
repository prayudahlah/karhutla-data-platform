import { weatherIconSvg } from "../categories";

export default function WeatherIcon({ condition, size = 14 }) {
  const key =
    typeof condition === "string"
      ? condition
      : condition?.icon || condition?.key || "cloud";
  return (
    <span
      className="peta-weather-icon"
      aria-hidden="true"
      dangerouslySetInnerHTML={{ __html: weatherIconSvg(key, size) }}
    />
  );
}
