"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";

type Apiary = { id: number; name: string; region: string; lat: number; lon: number };
type Hive = { id: number; apiary_id: number; number: number };
type Reading = {
  ts: string; temp_in: number; temp_out: number; humidity: number; co2_ppm: number;
  weight_kg: number; sound_db: number; sound_freq_hz: number; tilt_deg: number; lid_open: boolean;
};
type Summary = { hive_id: number; index: number; status: "ok" | "warn" | "critical"; latest: Reading };
type LoadState = "loading" | "ready" | "empty" | "error";

const API_BASE = (process.env.NEXT_PUBLIC_API_BASE_URL ?? "").replace(/\/$/, "");

async function getJson<T>(path: string): Promise<T> {
  const response = await fetch(`${API_BASE}${path}`, { cache: "no-store" });
  if (!response.ok) throw new Error(`HTTP ${response.status}`);
  return response.json() as Promise<T>;
}

function formatDate(value: string) {
  return new Intl.DateTimeFormat("ru-RU", { dateStyle: "medium", timeStyle: "short" }).format(new Date(value));
}

function freshness(value: string) {
  const minutes = Math.max(0, Math.floor((Date.now() - new Date(value).getTime()) / 60000));
  if (minutes < 1) return "только что";
  if (minutes < 60) return `${minutes} мин. назад`;
  const hours = Math.floor(minutes / 60);
  if (hours < 24) return `${hours} ч. назад`;
  return `${Math.floor(hours / 24)} дн. назад`;
}

function Gauge({ value }: { value: number | null }) {
  const progress = value === null ? 0 : Math.max(0, Math.min(5, value)) / 5;
  const circumference = 2 * Math.PI * 72;
  const arc = circumference * 0.75;
  return (
    <div className="gauge-wrap" role="img" aria-label={value === null ? "Индекс состояния пока недоступен" : `Индекс состояния ${value.toFixed(1)} из 5`}>
      <svg className="gauge" viewBox="0 0 180 150" aria-hidden="true">
        <circle className="gauge-track" cx="90" cy="78" r="72" strokeDasharray={`${arc} ${circumference}`} transform="rotate(135 90 78)" />
        <circle className="gauge-value" cx="90" cy="78" r="72" strokeDasharray={`${arc * progress} ${circumference}`} transform="rotate(135 90 78)" />
      </svg>
      <div className="gauge-reading"><strong>{value === null ? "—" : value.toFixed(1)}</strong><span>/ 5</span></div>
    </div>
  );
}

export default function Home() {
  const [apiaries, setApiaries] = useState<Apiary[]>([]);
  const [hives, setHives] = useState<Hive[]>([]);
  const [apiaryId, setApiaryId] = useState("");
  const [hiveId, setHiveId] = useState("");
  const [summary, setSummary] = useState<Summary | null>(null);
  const [latest, setLatest] = useState<Reading | null>(null);
  const [state, setState] = useState<LoadState>("loading");
  const [error, setError] = useState("");
  const [refreshing, setRefreshing] = useState(false);
  const selection = useRef({ apiaryId, hiveId });

  const load = useCallback(async (selectedApiary = selection.current.apiaryId, selectedHive = selection.current.hiveId) => {
    setRefreshing(true);
    setError("");
    setSummary(null);
    setLatest(null);
    try {
      if (!API_BASE) throw new Error("Не задан NEXT_PUBLIC_API_BASE_URL");
      const apiaryData = await getJson<Apiary[]>("/api/apiaries");
      setApiaries(apiaryData);
      if (!apiaryData.length) {
        setApiaryId(""); setHives([]); setHiveId(""); setState("empty"); return;
      }
      const nextApiaryId = apiaryData.some((item) => String(item.id) === selectedApiary)
        ? selectedApiary : String(apiaryData[0].id);
      setApiaryId(nextApiaryId);
      const hiveData = await getJson<Hive[]>(`/api/apiaries/${nextApiaryId}/hives`);
      setHives(hiveData);
      if (!hiveData.length) {
        setHiveId(""); setState("empty"); return;
      }
      const nextHiveId = hiveData.some((item) => String(item.id) === selectedHive)
        ? selectedHive : String(hiveData[0].id);
      setHiveId(nextHiveId);
      const [summaryResult, latestResult] = await Promise.allSettled([
        getJson<Summary>(`/api/hives/${nextHiveId}/summary`),
        getJson<Reading>(`/api/hives/${nextHiveId}/latest`),
      ]);
      if (summaryResult.status === "fulfilled") setSummary(summaryResult.value);
      if (latestResult.status === "fulfilled") setLatest(latestResult.value);
      if (summaryResult.status === "rejected" && latestResult.status === "rejected") {
        const message = String(summaryResult.reason);
        if (message.includes("404")) { setState("empty"); return; }
        throw summaryResult.reason;
      }
      setState("ready");
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Не удалось загрузить данные");
      setState("error");
    } finally {
      setRefreshing(false);
    }
  }, []);

  useEffect(() => { void load("", ""); }, []);

  useEffect(() => { selection.current = { apiaryId, hiveId }; }, [apiaryId, hiveId]);

  const activeHive = useMemo(() => hives.find((hive) => String(hive.id) === hiveId), [hives, hiveId]);
  const reading = latest ?? summary?.latest ?? null;
  const statusLabel = summary?.status === "ok" ? "Стабильно" : summary?.status === "warn" ? "Есть отклонения" : summary?.status === "critical" ? "Требует внимания" : "Нет оценки";

  const metrics = reading ? [
    { label: "Температура в гнезде", value: `${reading.temp_in} °C`, detail: `Снаружи ${reading.temp_out} °C` },
    { label: "Влажность", value: `${reading.humidity} %`, detail: "Относительная" },
    { label: "Углекислый газ", value: `${reading.co2_ppm} ppm`, detail: "CO₂" },
    { label: "Масса улья", value: `${reading.weight_kg} кг`, detail: "Последнее измерение" },
    { label: "Звук", value: `${reading.sound_db} дБ`, detail: `${reading.sound_freq_hz} Гц` },
    { label: "Наклон", value: `${reading.tilt_deg}°`, detail: reading.lid_open ? "Крышка открыта" : "Крышка закрыта" },
  ] : [];

  return (
    <div className="workspace">
      <header className="page-heading">
        <div><p className="eyebrow">ПАСЕКА / ОБЗОР УЛЬЯ</p><h1>Мониторинг</h1></div>
        <button className="refresh-button" type="button" onClick={() => void load()} disabled={refreshing} aria-label="Обновить данные">
          <span aria-hidden="true">↻</span> {refreshing ? "Обновление…" : "Обновить"}
        </button>
      </header>

      {!API_BASE && <div className="notice notice-warning" role="status">Укажите адрес API в `NEXT_PUBLIC_API_BASE_URL` и перезапустите приложение.</div>}
      {state === "error" && <div className="notice notice-error" role="alert"><div><strong>Не удалось получить данные</strong><p>{error}. Проверьте адрес API и доступность сервера.</p></div><button type="button" onClick={() => void load()}>Повторить</button></div>}

      <div className="selectors">
        <label>Пасека<select value={apiaryId} disabled={!apiaries.length || refreshing} onChange={(event) => void load(event.target.value, "")}>
          {apiaries.map((apiary) => <option key={apiary.id} value={apiary.id}>{apiary.name} · {apiary.region}</option>)}
          {!apiaries.length && <option value="">{state === "loading" ? "Загрузка…" : "Нет доступных пасек"}</option>}
        </select></label>
        <label>Улей<select value={hiveId} disabled={!hives.length || refreshing} onChange={(event) => void load(apiaryId, event.target.value)}>
          {hives.map((hive) => <option key={hive.id} value={hive.id}>Улей № {hive.number}</option>)}
          {!hives.length && <option value="">Выберите пасеку с ульями</option>}
        </select></label>
        {activeHive && <span className="hive-caption">ID {activeHive.id}</span>}
      </div>

      {state === "loading" && <section className="empty-state" aria-live="polite"><span className="loading-mark" /><p>Загружаем данные пасеки…</p></section>}
      {state === "empty" && <section className="empty-state"><span className="empty-icon" aria-hidden="true">⌂</span><h2>{apiaries.length === 0 ? "Пока нет пасек" : hives.length === 0 ? "В этой пасеке нет ульев" : "Показания ещё не поступали"}</h2><p>{apiaries.length === 0 ? "Когда пасека будет добавлена в систему, её обзор появится здесь." : hives.length === 0 ? "Выберите другую пасеку или добавьте улей через API." : "Улей выбран, но API пока не вернул измерения. Обновите экран позже."}</p><button className="secondary-button" type="button" onClick={() => void load()}>Обновить данные</button></section>}

      {state === "ready" && <>
        <section className="hive-overview" aria-labelledby="hive-title">
          <div className="hive-identity"><p className="section-kicker">ТЕКУЩЕЕ СОСТОЯНИЕ</p><h2 id="hive-title">Улей № {activeHive?.number}</h2><p>{apiaries.find((item) => String(item.id) === apiaryId)?.name}</p>
            <span className={`status-pill status-${summary?.status ?? "unknown"}`}><span />{statusLabel}</span>
          </div>
          <div className="index-block"><Gauge value={summary?.index ?? null} /><div><span className="index-label">Индекс состояния</span><span className="index-range">от 0 до 5</span></div></div>
          <div className="freshness"><span className="freshness-dot" /><div><strong>{reading ? freshness(reading.ts) : "Нет показаний"}</strong><span>{reading ? `Измерено ${formatDate(reading.ts)}` : "Свежесть неизвестна"}</span></div></div>
        </section>

        {reading && <section className="metrics-section" aria-labelledby="metrics-title"><div className="section-heading"><h2 id="metrics-title">Последние показатели</h2><span>{metrics.length} параметров</span></div><div className="metric-grid">
          {metrics.map((metric) => <article className="metric" key={metric.label}><span className="metric-label">{metric.label}</span><strong>{metric.value}</strong><span className="metric-detail">{metric.detail}</span></article>)}
        </div></section>}

        <section className="events-section" aria-labelledby="events-title"><div className="section-heading"><h2 id="events-title">События и состояние</h2><span>По данным API</span></div>
          {summary ? <div className="event-row"><span className={`event-mark event-${summary.status}`} aria-hidden="true">{summary.status === "ok" ? "✓" : "!"}</span><div><strong>{statusLabel}</strong><p>{summary.status === "ok" ? "API не сообщает об отклонениях по текущей оценке." : "Текущая оценка API указывает на отклонения. Проверьте показатели улья."}</p></div><time dateTime={reading?.ts}>{reading ? formatDate(reading.ts) : ""}</time></div>
            : <p className="event-unavailable">Сводная оценка пока недоступна. Ниже показано последнее чтение без интерпретации состояния.</p>}
        </section>
      </>}
    </div>
  );
}
