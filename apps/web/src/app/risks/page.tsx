"use client";

import { useCallback, useEffect, useState } from "react";

type Apiary = { id: number; name: string; region: string; lat: number; lon: number };
type Weather = {
  apiary_id: number; apiary_name: string; coordinates: { lat: number; lon: number }; timezone: string;
  current: { time: string; temperature_2m: number; relative_humidity_2m: number; apparent_temperature: number; is_day: number; precipitation: number; weather_code: number; wind_speed_10m: number; wind_direction_10m: number };
  daily: { date: string; weather_code: number; temperature_2m_max: number; temperature_2m_min: number; precipitation_probability_max: number }[];
};

const API_BASE = (process.env.NEXT_PUBLIC_API_BASE_URL ?? "").replace(/\/$/, "");
const weatherLabels: Record<number, string> = { 0: "Ясно", 1: "Преимущественно ясно", 2: "Переменная облачность", 3: "Пасмурно", 45: "Туман", 48: "Изморозь", 51: "Лёгкая морось", 53: "Морось", 55: "Сильная морось", 61: "Небольшой дождь", 63: "Дождь", 65: "Сильный дождь", 71: "Небольшой снег", 73: "Снег", 75: "Сильный снег", 80: "Ливень", 81: "Сильный ливень", 82: "Очень сильный ливень", 95: "Гроза", 96: "Гроза с градом", 99: "Сильная гроза с градом" };

async function request<T>(path: string): Promise<T> {
  const response = await fetch(`${API_BASE}${path}`, { cache: "no-store" });
  if (!response.ok) throw new Error(`HTTP ${response.status}`);
  return response.json() as Promise<T>;
}

function weatherDescription(code: number) { return weatherLabels[code] ?? "Переменная погода"; }

export default function RisksPage() {
  const [apiaries, setApiaries] = useState<Apiary[]>([]);
  const [apiaryId, setApiaryId] = useState("");
  const [weather, setWeather] = useState<Weather | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const loadWeather = useCallback(async (id: string) => {
    if (!id) { setWeather(null); setLoading(false); return; }
    setLoading(true);
    setError("");
    try { setWeather(await request<Weather>(`/api/apiaries/${id}/weather`)); }
    catch { setWeather(null); setError("Не удалось загрузить погоду. Проверьте соединение с API и повторите попытку."); }
    finally { setLoading(false); }
  }, []);

  useEffect(() => {
    if (!API_BASE) { setError("Не задан адрес API."); setLoading(false); return; }
    let cancelled = false;
    request<Apiary[]>("/api/apiaries").then((items) => {
      if (cancelled) return;
      setApiaries(items);
      const first = items[0];
      if (first) { setApiaryId(String(first.id)); void loadWeather(String(first.id)); }
      else setLoading(false);
    }).catch(() => { if (!cancelled) { setError("Не удалось загрузить список пасек."); setLoading(false); } });
    return () => { cancelled = true; };
  }, [loadWeather]);

  const selectedApiary = apiaries.find((item) => String(item.id) === apiaryId);
  const current = weather?.current;

  return <div className="workspace risks-workspace">
    <header className="page-heading">
      <div><p className="eyebrow">ПАСЕКА / ВНЕШНИЕ УСЛОВИЯ</p><h1>Погода</h1></div>
      <button className="refresh-button" type="button" onClick={() => void loadWeather(apiaryId)} disabled={loading || !apiaryId}><span aria-hidden="true">↻</span>Обновить</button>
    </header>

    <div className="selectors risks-selectors"><label>Пасека<select value={apiaryId} disabled={!apiaries.length || loading} onChange={(event) => { setApiaryId(event.target.value); void loadWeather(event.target.value); }}>
      {apiaries.map((apiary) => <option key={apiary.id} value={apiary.id}>{apiary.name} · {apiary.region}</option>)}
      {!apiaries.length && <option value="">{loading ? "Загрузка…" : "Нет доступных пасек"}</option>}
    </select></label>
      {selectedApiary && <span className="hive-caption">{selectedApiary.lat.toFixed(3)}, {selectedApiary.lon.toFixed(3)}</span>}
    </div>

    {error && <div className="notice notice-error" role="alert"><div>{error}</div><button type="button" onClick={() => void loadWeather(apiaryId)}>Повторить</button></div>}
    {loading && <section className="empty-state" aria-live="polite"><span className="loading-mark" /><p>Загружаем прогноз…</p></section>}
    {!loading && !error && !apiaries.length && <section className="empty-state"><h2>Пока нет пасек</h2><p>Добавьте пасеку с координатами, чтобы получить прогноз погоды.</p></section>}
    {!loading && !error && current && weather && <>
      <section className="weather-current" aria-labelledby="weather-title">
        <div className="weather-current-main"><p className="section-kicker">СЕЙЧАС · {weather.apiary_name}</p><h2 id="weather-title">{current.temperature_2m}°</h2><p>{weatherDescription(current.weather_code)}</p></div>
        <div className="weather-details">
          <div><span>Ощущается</span><strong>{current.apparent_temperature} °C</strong></div>
          <div><span>Влажность</span><strong>{current.relative_humidity_2m} %</strong></div>
          <div><span>Ветер</span><strong>{current.wind_speed_10m} км/ч</strong></div>
          <div><span>Осадки</span><strong>{current.precipitation} мм</strong></div>
        </div>
        <div className="weather-observed">Обновлено: {new Intl.DateTimeFormat("ru-RU", { dateStyle: "medium", timeStyle: "short", timeZone: weather.timezone }).format(new Date(current.time))}</div>
      </section>
      <section className="weather-forecast" aria-labelledby="forecast-title">
        <div className="section-heading"><h2 id="forecast-title">Прогноз на 5 дней</h2><span>{weather.timezone}</span></div>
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
