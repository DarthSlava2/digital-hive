"use client";

import { useCallback, useEffect, useState } from "react";
import dynamic from "next/dynamic";

type Apiary = { id: number; name: string; region: string; lat: number; lon: number };
type Weather = {
  apiary_id: number; apiary_name: string; coordinates: { lat: number; lon: number }; timezone: string; stale?: boolean;
  current: { time: string; temperature_2m: number; relative_humidity_2m: number; apparent_temperature: number; is_day: number; precipitation: number; weather_code: number; wind_speed_10m: number; wind_direction_10m: number; pressure_hpa: number; pressure_mmhg: number };
  daily: { date: string; weather_code: number; temperature_2m_max: number; temperature_2m_min: number; precipitation_probability_max: number }[];
};
type PesticideField = {
  id: number; name: string; owner: string; chemical: string; hazard_class: number;
  polygon: number[][]; treated_at: string; safe_after: string; distance_m: number;
  is_active: boolean; risk_level: "critical" | "warning" | "info";
};
type PesticideRisks = {
  apiary_id: number; apiary_name: string; coordinates: { lat: number; lon: number };
  radius_m: number; fields: PesticideField[]; warnings: PesticideField[]; pressure_hpa?: number;
};
const PesticideMap = dynamic(() => import("@/components/pesticide-map"), { ssr: false });

const API_BASE = (process.env.NEXT_PUBLIC_API_BASE_URL || "http://127.0.0.1:8000").replace(/\/$/, "");
const LOCAL_DEMO = process.env.NODE_ENV === "development";
const weatherLabels: Record<number, string> = { 0: "Ясно", 1: "Преимущественно ясно", 2: "Переменная облачность", 3: "Пасмурно", 45: "Туман", 48: "Изморозь", 51: "Лёгкая морось", 53: "Морось", 55: "Сильная морось", 61: "Небольшой дождь", 63: "Дождь", 65: "Сильный дождь", 71: "Небольшой снег", 73: "Снег", 75: "Сильный снег", 80: "Ливень", 81: "Сильный ливень", 82: "Очень сильный ливень", 95: "Гроза", 96: "Гроза с градом", 99: "Сильная гроза с градом" };

async function request<T>(path: string): Promise<T> {
  const response = await fetch(`${API_BASE}${path}`, { cache: "no-store", headers: LOCAL_DEMO ? { "X-Demo-Seed": "true" } : undefined });
  if (!response.ok) throw new Error(`HTTP ${response.status}`);
  return response.json() as Promise<T>;
}

function weatherDescription(code: number) { return weatherLabels[code] ?? "Переменная погода"; }

function projectPoint(point: number[], center: { lat: number; lon: number }) {
  const x = (point[1] - center.lon) * Math.max(Math.cos(center.lat * Math.PI / 180), 0.01) * 111_320;
  const y = (center.lat - point[0]) * 111_320;
  return { x, y };
}

function fieldPath(field: PesticideField, center: { lat: number; lon: number }) {
  const points = field.polygon.map((point) => projectPoint(point, center));
  const extent = 3_450;
  return points.map((point, index) => {
    const x = 50 + point.x / extent * 50;
    const y = 50 + point.y / extent * 50;
    return `${index ? "L" : "M"}${x},${y}`;
  }).join(" ") + " Z";
}

function formatDate(value: string) {
  return new Intl.DateTimeFormat("ru-RU", { dateStyle: "medium", timeStyle: "short" }).format(new Date(value));
}

export default function RisksPage() {
  const [apiaries, setApiaries] = useState<Apiary[]>([]);
  const [apiaryId, setApiaryId] = useState("");
  const [weather, setWeather] = useState<Weather | null>(null);
  const [risks, setRisks] = useState<PesticideRisks | null>(null);
  const [riskError, setRiskError] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [tab, setTab] = useState<"map" | "weather">("map");

  const loadWeather = useCallback(async (id: string) => {
    if (!id) { setWeather(null); setRisks(null); setLoading(false); return; }
    setLoading(true);
    setError("");
    setRiskError("");
    const [weatherResult, riskResult] = await Promise.allSettled([
      request<Weather>(`/api/apiaries/${id}/weather`),
      request<PesticideRisks>(`/api/apiaries/${id}/risks`),
    ]);
    if (weatherResult.status === "fulfilled") setWeather(weatherResult.value);
    else { setWeather(null); setError("Не удалось загрузить погоду. Проверьте соединение с API и повторите попытку."); }
    if (riskResult.status === "fulfilled") setRisks(riskResult.value);
    else { setRisks(null); setRiskError("Не удалось загрузить данные об обработках."); }
    setLoading(false);
  }, []);

  useEffect(() => {
    let cancelled = false;
    request<Apiary[]>("/api/apiaries").then((items) => {
      if (cancelled) return;
      setApiaries(items);
      const stored = localStorage.getItem("digital-hive-selected-apiary") || "";
      const first = items.find((item) => String(item.id) === stored) || items[0];
      if (first) { setApiaryId(String(first.id)); void loadWeather(String(first.id)); }
      else setLoading(false);
    }).catch(() => { if (!cancelled) { setError("Не удалось загрузить список пасек."); setLoading(false); } });
    const changed = (event: Event) => { const id = String((event as CustomEvent<number>).detail); setApiaryId(id); void loadWeather(id); };
    window.addEventListener("digital-hive-apiary-change", changed);
    return () => { cancelled = true; window.removeEventListener("digital-hive-apiary-change", changed); };
  }, [loadWeather]);

  const selectedApiary = apiaries.find((item) => String(item.id) === apiaryId);
  const current = weather?.current;

  return <div className="workspace risks-workspace">
    <header className="page-heading">
      <div><p className="eyebrow">ПАСЕКА / ВНЕШНИЕ УСЛОВИЯ</p><h1>Погода и обработки</h1></div>
      <button className="refresh-button" type="button" onClick={() => void loadWeather(apiaryId)} disabled={loading || !apiaryId}><span aria-hidden="true">↻</span>Обновить</button>
    </header>

    <div className="selectors risks-selectors"><label>Пасека<select value={apiaryId} disabled={!apiaries.length || loading} onChange={(event) => { setApiaryId(event.target.value); void loadWeather(event.target.value); }}>
      {apiaries.map((apiary) => <option key={apiary.id} value={apiary.id}>{apiary.name} · {apiary.region}</option>)}
      {!apiaries.length && <option value="">{loading ? "Загрузка…" : "Нет доступных пасек"}</option>}
    </select></label>
      {selectedApiary && <span className="hive-caption">{selectedApiary.lat.toFixed(3)}, {selectedApiary.lon.toFixed(3)}</span>}
    </div>

    <div className="risks-tabs" role="tablist" aria-label="Внешние условия"><button type="button" role="tab" aria-selected={tab === "map"} className={tab === "map" ? "risks-tab-active" : ""} onClick={() => setTab("map")}>Карта обработок</button><button type="button" role="tab" aria-selected={tab === "weather"} className={tab === "weather" ? "risks-tab-active" : ""} onClick={() => setTab("weather")}>Погода</button></div>
    {error && <div className="notice notice-error" role="alert"><div>{error}</div><button type="button" onClick={() => void loadWeather(apiaryId)}>Повторить</button></div>}
    {loading && <section className="empty-state" aria-live="polite"><span className="loading-mark" /><p>Загружаем прогноз…</p></section>}
    {riskError && <div className="notice notice-error" role="alert">{riskError}</div>}
    {!loading && !error && !apiaries.length && <section className="empty-state"><h2>Пока нет пасек</h2><p>Добавьте пасеку с координатами, чтобы получить прогноз погоды.</p></section>}
    {!loading && !riskError && risks && tab === "map" && <section className="pesticide-section" aria-labelledby="pesticide-title">
      <div className="section-heading"><div><p className="section-kicker">ВНЕШНИЕ РИСКИ</p><h2 id="pesticide-title">Обработки рядом с пасекой</h2></div><span>Радиус {risks.radius_m / 1000} км</span></div>
      {risks.warnings.length > 0 && <div className="pesticide-alert" role="alert"><strong>Обработка в радиусе 3 км</strong><span>{risks.warnings.length} участок{risks.warnings.length === 1 ? "" : risks.warnings.length < 5 ? "а" : "ов"} с неистёкшим сроком ожидания. Размещение пасеки может быть небезопасно до указанной даты.</span></div>}
      <div className="pesticide-map-layout">
        <PesticideMap coordinates={risks.coordinates} fields={risks.fields} apiaryName={risks.apiary_name} />
        <div className="pesticide-list">
          {risks.fields.length ? risks.fields.map((field) => <article className="pesticide-field" key={field.id}>
            <div className="pesticide-field-heading"><strong>{field.name}</strong><span className={`hazard-badge hazard-${field.risk_level}`}>Класс {field.hazard_class}</span></div>
            <p>{field.chemical} · {field.owner}</p>
            <dl><div><dt>Расстояние</dt><dd>{field.distance_m < 1000 ? `${Math.round(field.distance_m)} м` : `${(field.distance_m / 1000).toFixed(1)} км`}</dd></div><div><dt>Обработано</dt><dd>{formatDate(field.treated_at)}</dd></div><div><dt>Безопасно после</dt><dd>{formatDate(field.safe_after)}</dd></div></dl>
            {field.is_active && <strong className="pesticide-active-note">Срок ожидания не истёк</strong>}
          </article>) : <div className="pesticide-empty">В базе пока нет участков с зарегистрированными обработками в радиусе 3 км.</div>}
        </div>
      </div>
      <p className="pesticide-map-note">Картографические данные OpenStreetMap.</p>
    </section>}
    {!loading && current && weather && tab === "weather" && <>
      <section className="weather-current" aria-labelledby="weather-title">
        <div className="weather-current-main"><p className="section-kicker">СЕЙЧАС · {weather.apiary_name}</p><h2 id="weather-title">{current.temperature_2m}°</h2><p>{weatherDescription(current.weather_code)}</p></div>
        <div className="weather-details">
          <div><span>Ощущается</span><strong>{current.apparent_temperature} °C</strong></div>
          <div><span>Влажность</span><strong>{current.relative_humidity_2m} %</strong></div>
          <div><span>Ветер</span><strong>{current.wind_speed_10m} км/ч</strong></div>
          <div><span>Осадки</span><strong>{current.precipitation} мм</strong></div>
          <div><span>Давление</span><strong>{current.pressure_hpa} гПа · {current.pressure_mmhg} мм рт. ст.</strong></div>
        </div>
        <div className="weather-observed">Обновлено: {new Intl.DateTimeFormat("ru-RU", { dateStyle: "medium", timeStyle: "short", timeZone: weather.timezone }).format(new Date(current.time))}</div>
      </section>
      <section className="weather-forecast" aria-labelledby="forecast-title">
        <div className="section-heading"><h2 id="forecast-title">Прогноз на 10 дней</h2><span>{weather.timezone}</span></div>
        <div className="forecast-list">{weather.daily.map((day) => <article className="forecast-day" key={day.date}>
          <time dateTime={day.date}>{new Intl.DateTimeFormat("ru-RU", { weekday: "short", day: "numeric", month: "short", timeZone: weather.timezone }).format(new Date(`${day.date}T12:00:00`))}</time>
          <span className="forecast-condition">{weatherDescription(day.weather_code)}</span>
          <span className="forecast-temperature"><strong>{Math.round(day.temperature_2m_max)}°</strong><span>{Math.round(day.temperature_2m_min)}°</span></span>
          <span className="forecast-rain">Осадки до {day.precipitation_probability_max}%</span>
        </article>)}</div>
      </section>
    </>}
  </div>;
}
