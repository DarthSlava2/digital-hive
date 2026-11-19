"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";

type Apiary = { id: number; name: string; region: string; lat: number; lon: number };
type Hive = { id: number; apiary_id: number; number: number };
type HiveMedia = { id: number; url: string; title: string; captured_at: string };
type HiveProfile = { audio: HiveMedia[] };
type Reading = {
  ts: string; temp_in: number; temp_out: number; humidity: number; co2_ppm: number;
  weight_kg: number; sound_db: number; sound_freq_hz: number; tilt_deg: number; lid_open: boolean;
};
type Summary = { hive_id: number; index: number; status: "ok" | "warn" | "critical"; latest: Reading };
type AlertItem = {
  id: number; hive_id: number; ts: string; kind: string; severity: "info" | "warn" | "critical";
  message: string; advice: string | null; resolved: boolean;
};
type TaskItem = { id: number; hive_id: number; title: string; due_at: string; done: boolean };
type HistoryPoint = Reading & { count?: number };
type LoadState = "loading" | "ready" | "empty" | "error";
type Period = "24h" | "7d" | "30d";

const API_BASE = (process.env.NEXT_PUBLIC_API_BASE_URL || "http://127.0.0.1:8000").replace(/\/$/, "");
const LOCAL_DEMO = process.env.NODE_ENV === "development";

async function getJson<T>(path: string): Promise<T> {
  const response = await fetch(`${API_BASE}${path}`, { cache: "no-store", headers: LOCAL_DEMO ? { "X-Demo-Seed": "true" } : undefined });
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

const periodOptions: { id: Period; label: string; hours: number; bucket: "hour" | "day" }[] = [
  { id: "24h", label: "24 часа", hours: 24, bucket: "hour" },
  { id: "7d", label: "7 дней", hours: 24 * 7, bucket: "hour" },
  { id: "30d", label: "30 дней", hours: 24 * 30, bucket: "day" },
];

const chartMetrics = [
  { key: "temp_in", label: "Температура", unit: "°C", color: "#e8460a" },
  { key: "humidity", label: "Влажность", unit: "%", color: "#f0783f" },
  { key: "weight_kg", label: "Масса", unit: "кг", color: "#b93608" },
  { key: "co2_ppm", label: "CO₂", unit: "ppm", color: "#ffad7a" },
] as const;

function demoTrend(reading: Reading): HistoryPoint[] {
  const offsets = [-6, -3, 1, -2, 4, -1, 2, 0];
  return offsets.map((offset, index) => ({
    ...reading,
    ts: new Date(Date.now() - (offsets.length - index - 1) * 3_600_000).toISOString(),
    temp_in: Number((reading.temp_in + offset * 0.16).toFixed(1)),
    humidity: Number(Math.max(20, Math.min(95, reading.humidity + offset * 0.7)).toFixed(1)),
    weight_kg: Number((reading.weight_kg + offset * 0.035).toFixed(2)),
    co2_ppm: Math.max(300, Math.round(reading.co2_ppm + offset * 85)),
    sound_db: Number((reading.sound_db + offset * 0.3).toFixed(1)),
    count: 0,
  }));
}

const alertKindLabels: Record<string, string> = {
  overheat: "Перегрев", humidity: "Влажность", co2: "Уровень CO₂", swarm: "Возможное роение",
  stress: "Стресс пчёл", lid_open: "Открыта крышка", fall: "Наклон или падение", weight_drop: "Снижение массы", pesticide: "Риск пестицидов",
};

function HistoryChart({ points, metric, period }: {
  points: HistoryPoint[];
  metric: (typeof chartMetrics)[number];
  period: Period;
}) {
  const values = points.map((point) => point[metric.key]);
  const minValue = Math.min(...values);
  const maxValue = Math.max(...values);
  const span = maxValue - minValue || Math.max(Math.abs(maxValue) * 0.08, 1);
  const coordinates = values.map((value, index) => ({
    x: 12 + (index / Math.max(values.length - 1, 1)) * 376,
    y: 94 - ((value - minValue) / span) * 76,
  }));
  const path = coordinates.map((point, index) => `${index ? "L" : "M"}${point.x},${point.y}`).join(" ");
  const dateLabel = (point: HistoryPoint) => new Intl.DateTimeFormat("ru-RU", period === "24h"
    ? { hour: "2-digit", minute: "2-digit" }
    : { day: "numeric", month: "short" }).format(new Date(point.ts));
  const first = points[0];
  const last = points[points.length - 1];

  return <article className="chart-panel">
    <div className="chart-title"><h3>{metric.label}</h3><span>{values[values.length - 1]} {metric.unit}</span></div>
    <svg className="history-chart" viewBox="0 0 400 112" role="img" aria-label={`${metric.label}: от ${minValue} до ${maxValue} ${metric.unit}`}>
      {[18, 56, 94].map((y) => <line key={y} x1="12" x2="388" y1={y} y2={y} className="chart-gridline" />)}
      <path d={path} fill="none" stroke={metric.color} strokeWidth="2.5" strokeLinejoin="round" strokeLinecap="round" />
      {coordinates.length === 1 && <circle cx={coordinates[0].x} cy={coordinates[0].y} r="4" fill={metric.color} />}
    </svg>
    <div className="chart-axis"><span>{first ? dateLabel(first) : ""}</span><span>{last ? dateLabel(last) : ""}</span></div>
    <div className="chart-range"><span>Мин. <strong>{minValue} {metric.unit}</strong></span><span>Макс. <strong>{maxValue} {metric.unit}</strong></span></div>
  </article>;
}

function StateChart({ points }: { points: HistoryPoint[] }) {
  const count = points.filter((point) => point.lid_open || point.tilt_deg > 15 || point.sound_db > 65).length;
  return <article className="state-chart-panel">
    <div className="chart-title"><h3>Состояние улья</h3><span>{count} измерений с отклонениями</span></div>
    <div className="state-bars" role="img" aria-label={`Состояние по ${points.length} измерениям`}>
      {points.map((point, index) => {
        const alert = point.lid_open || point.tilt_deg > 15 || point.sound_db > 65;
        return <span key={`${point.ts}-${index}`} className={alert ? "state-bar state-bar-alert" : "state-bar"} title={`${formatDate(point.ts)}: ${alert ? "есть отклонение" : "без критичных отклонений"}`} />;
      })}
    </div>
    <div className="state-legend"><span><i />Без критичных отклонений</span><span><i />Требует проверки</span></div>
  </article>;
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
  const [apiarySummaries, setApiarySummaries] = useState<Summary[]>([]);
  const [apiaryAlerts, setApiaryAlerts] = useState<AlertItem[]>([]);
  const [apiaryId, setApiaryId] = useState("");
  const [hiveId, setHiveId] = useState("");
  const [summary, setSummary] = useState<Summary | null>(null);
  const [latest, setLatest] = useState<Reading | null>(null);
  const [hiveAudio, setHiveAudio] = useState<HiveMedia[]>([]);
  const [period, setPeriod] = useState<Period>("24h");
  const [history, setHistory] = useState<HistoryPoint[]>([]);
  const [historyState, setHistoryState] = useState<"loading" | "ready" | "empty" | "error">("loading");
  const [alerts, setAlerts] = useState<AlertItem[]>([]);
  const [upcomingTasks, setUpcomingTasks] = useState<TaskItem[]>([]);
  const [alertsState, setAlertsState] = useState<"loading" | "ready" | "error">("loading");
  const [showResolved, setShowResolved] = useState(false);
  const [alertAction, setAlertAction] = useState<number | null>(null);
  const [alertError, setAlertError] = useState("");
  const [state, setState] = useState<LoadState>("loading");
  const [error, setError] = useState("");
  const [refreshing, setRefreshing] = useState(false);
  const selection = useRef({ apiaryId, hiveId });

  useEffect(() => {
    const section = new URLSearchParams(window.location.search).get("section");
    if (section) document.getElementById(section)?.scrollIntoView({ behavior: "smooth", block: "start" });
  }, []);

  const load = useCallback(async (selectedApiary = selection.current.apiaryId, selectedHive = selection.current.hiveId) => {
    setRefreshing(true);
    setError("");
    setSummary(null);
    setLatest(null);
    try {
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

  useEffect(() => {
    const stored = localStorage.getItem("digital-hive-selected-apiary") || "";
    void load(stored, "");
    const changed = (event: Event) => { void load(String((event as CustomEvent<number>).detail), ""); };
    window.addEventListener("digital-hive-apiary-change", changed);
    return () => window.removeEventListener("digital-hive-apiary-change", changed);
  }, [load]);

  useEffect(() => { selection.current = { apiaryId, hiveId }; }, [apiaryId, hiveId]);

  useEffect(() => {
    if (!hiveId || state !== "ready") { setHiveAudio([]); return; }
    let cancelled = false;
    getJson<HiveProfile>(`/api/hives/${hiveId}/profile`).then((profile) => {
      if (!cancelled) setHiveAudio(profile.audio);
    }).catch(() => { if (!cancelled) setHiveAudio([]); });
    return () => { cancelled = true; };
  }, [hiveId, state]);

  useEffect(() => {
    if (!hiveId || state !== "ready") return;
    const selectedPeriod = periodOptions.find((item) => item.id === period)!;
    const end = new Date();
    const start = new Date(end.getTime() - selectedPeriod.hours * 60 * 60 * 1000);
    const params = new URLSearchParams({ from: start.toISOString(), to: end.toISOString(), bucket: selectedPeriod.bucket });
    let cancelled = false;
    setHistoryState("loading");
    getJson<HistoryPoint[]>(`/api/hives/${hiveId}/readings?${params}`)
      .then((data) => {
        if (cancelled) return;
        setHistory(data);
        setHistoryState(data.length ? "ready" : "empty");
      })
      .catch(() => { if (!cancelled) setHistoryState("error"); });
    return () => { cancelled = true; };
  }, [hiveId, period, state]);

  useEffect(() => {
    if (!hiveId || state !== "ready") return;
    let cancelled = false;
    setAlertsState("loading");
    const params = new URLSearchParams({ hive_id: hiveId });
    if (!showResolved) params.set("resolved", "false");
    getJson<AlertItem[]>(`/api/alerts?${params}`)
      .then((data) => { if (!cancelled) { setAlerts(data); setAlertsState("ready"); } })
      .catch(() => { if (!cancelled) setAlertsState("error"); });
    return () => { cancelled = true; };
  }, [hiveId, showResolved, state]);

  useEffect(() => {
    if (!apiaryId || !hives.length) return;
    let cancelled = false;
    Promise.all(hives.map((hive) => getJson<TaskItem[]>(`/api/tasks?hive_id=${hive.id}`)))
      .then((lists) => {
        if (cancelled) return;
        setUpcomingTasks(lists.flat().filter((task) => !task.done && new Date(task.due_at) >= new Date()).sort((a, b) => a.due_at.localeCompare(b.due_at)).slice(0, 5));
      }).catch(() => { if (!cancelled) setUpcomingTasks([]); });
    return () => { cancelled = true; };
  }, [apiaryId, hives]);

  useEffect(() => {
    if (!hives.length) { setApiarySummaries([]); return; }
    let cancelled = false;
    Promise.all(hives.map((hive) => getJson<Summary>(`/api/hives/${hive.id}/summary`).catch(() => null)))
      .then((items) => { if (!cancelled) setApiarySummaries(items.filter((item): item is Summary => item !== null)); });
    return () => { cancelled = true; };
  }, [hives]);
  useEffect(() => {
    if (!hives.length) { setApiaryAlerts([]); return; }
    let cancelled = false;
    Promise.all(hives.map((hive) => getJson<AlertItem[]>(`/api/alerts?hive_id=${hive.id}`)))
      .then((lists) => { if (!cancelled) setApiaryAlerts(lists.flat()); })
      .catch(() => { if (!cancelled) setApiaryAlerts([]); });
    return () => { cancelled = true; };
  }, [hives]);

  async function alertRequest(alertId: number, action: "resolve" | "advice") {
    setAlertAction(alertId);
    setAlertError("");
    try {
      const response = await fetch(`${API_BASE}/api/alerts/${alertId}/${action}`, { method: "POST", cache: "no-store", headers: LOCAL_DEMO ? { "X-Demo-Seed": "true" } : undefined });
      if (!response.ok) throw new Error(`HTTP ${response.status}`);
      const updated = await response.json() as AlertItem;
      setAlerts((current) => showResolved || !updated.resolved ? current.map((alert) => alert.id === alertId ? updated : alert) : current.filter((alert) => alert.id !== alertId));
    } catch (cause) {
      setAlertError(cause instanceof Error ? `Не удалось выполнить действие (${cause.message}).` : "Не удалось выполнить действие.");
    } finally {
      setAlertAction(null);
    }
  }

  const activeHive = useMemo(() => hives.find((hive) => String(hive.id) === hiveId), [hives, hiveId]);
  const reading = latest ?? summary?.latest ?? null;
  const displayedHistory = history.length > 1 ? history : reading ? demoTrend(reading) : [];
  const showingDemoTrend = history.length < 2 && displayedHistory.length > 0;
  const statusLabel = summary?.status === "ok" ? "Стабильно" : summary?.status === "warn" ? "Есть отклонения" : summary?.status === "critical" ? "Требует внимания" : "Нет оценки";

  return (
    <div className="workspace">
      <header className="page-heading">
        <div><p className="eyebrow">ПАСЕКА / ОБЗОР УЛЬЯ</p><h1>Мониторинг</h1></div>
        <button className="refresh-button" type="button" onClick={() => void load()} disabled={refreshing} aria-label="Обновить данные">
          <span aria-hidden="true">↻</span> {refreshing ? "Обновление…" : "Обновить"}
        </button>
      </header>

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

      {state === "ready" && <div className="monitoring-stack">
        <section id="analytics" className="analytics-section monitoring-analytics" aria-labelledby="analytics-title">
          <div className="section-heading analytics-heading"><div><h2 id="analytics-title">Аналитика телеметрии</h2><p>Динамика показателей выбранного улья</p></div>
            <div className="period-control" role="group" aria-label="Период аналитики">{periodOptions.map((option) => <button key={option.id} type="button" className={period === option.id ? "period-active" : ""} aria-pressed={period === option.id} onClick={() => setPeriod(option.id)}>{option.label}</button>)}</div>
          </div>
          {historyState === "loading" && <p className="analytics-message" aria-live="polite">Загружаем историю показаний…</p>}
          {historyState === "error" && !displayedHistory.length && <p className="analytics-message analytics-error" role="status">Не удалось загрузить историю телеметрии.</p>}
          {!displayedHistory.length && historyState === "empty" && <p className="analytics-message">За выбранный период показаний нет.</p>}
          {displayedHistory.length > 0 && <>
            {showingDemoTrend && <p className="chart-demo-note">Демонстрационная динамика на основе последнего замера. Это не история измерений.</p>}
            <div className="chart-grid">{chartMetrics.map((metric) => <HistoryChart key={metric.key} points={displayedHistory} metric={metric} period={period} />)}</div>
            <StateChart points={displayedHistory} />
          </>}
        </section>

        <section className="hive-overview" aria-labelledby="hive-title">
          <div className="hive-identity"><p className="section-kicker">ТЕКУЩЕЕ СОСТОЯНИЕ</p><h2 id="hive-title">Улей № {activeHive?.number}</h2><p>{apiaries.find((item) => String(item.id) === apiaryId)?.name}</p>
            <span className={`status-pill status-${summary?.status ?? "unknown"}`}><span />{statusLabel}</span>
          </div>
          <div className="index-block"><Gauge value={summary?.index ?? null} /><div><span className="index-label">Индекс состояния</span><span className="index-range">от 0 до 5</span></div></div>
          <div className="freshness"><span className="freshness-dot" /><div><strong>{reading ? freshness(reading.ts) : "Нет показаний"}</strong><span>{reading ? `Измерено ${formatDate(reading.ts)}` : "Свежесть неизвестна"}</span></div></div>
        </section>

        <section className="apiary-kpis" aria-label="Сводные показатели пасеки"><article><span>Всего ульев</span><strong>{hives.length}</strong></article><article><span>Сбор мёда</span><strong>{apiarySummaries.reduce((sum, item) => sum + (item.latest?.weight_kg ?? 0), 0).toFixed(1)} кг</strong></article><article><span>Осмотры за 7 дней</span><strong>{apiaryAlerts.filter((item) => item.kind === "inspection" && Date.now() - new Date(item.ts).getTime() < 7 * 86400000).length}</strong></article><article><span>Тревоги</span><strong>{apiaryAlerts.filter((item) => !item.resolved).length}</strong></article><article><span>Риск роения</span><strong>{apiarySummaries.filter((item) => item.status === "critical" && item.latest.sound_freq_hz >= 400 && item.latest.sound_freq_hz <= 500).length}</strong></article><article><span>Активные датчики</span><strong>{apiarySummaries.length}</strong></article></section>
        <section className="hive-comparison" aria-labelledby="hive-comparison-title"><div className="section-heading"><div><h2 id="hive-comparison-title">Показатели по ульям</h2><p>Последние измерения отдельно для каждого улья пасеки</p></div></div>{apiarySummaries.length ? <div className="hive-comparison-grid">{apiarySummaries.map((item) => <article className="hive-comparison-item" key={item.hive_id}><div className="hive-comparison-heading"><strong>Улей № {hives.find((hive) => hive.id === item.hive_id)?.number ?? item.hive_id}</strong><span className={`status-pill status-${item.status}`}><span />{item.status === "ok" ? "Норма" : item.status === "warn" ? "Внимание" : "Тревога"}</span></div><dl>{chartMetrics.map((metric) => <div key={metric.key}><dt>{metric.label}</dt><dd>{item.latest[metric.key]} {metric.unit}</dd></div>)}<div><dt>Звук</dt><dd>{item.latest.sound_freq_hz} Гц · {item.latest.sound_db} дБ</dd></div><div><dt>Наклон</dt><dd>{item.latest.tilt_deg}°{item.latest.lid_open ? " · крышка открыта" : ""}</dd></div></dl></article>)}</div> : <p className="analytics-message">Показания по ульям пока недоступны.</p>}</section>
        <section className="events-section" aria-labelledby="events-title"><div className="section-heading"><h2 id="events-title">Текущая оценка</h2><span>По данным API</span></div>
          {summary ? <div className="event-row"><span className={`event-mark event-${summary.status}`} aria-hidden="true">{summary.status === "ok" ? "✓" : "!"}</span><div><strong>{statusLabel}</strong><p>{summary.status === "ok" ? "API не сообщает об отклонениях по текущей оценке." : "Текущая оценка API указывает на отклонения. Проверьте показатели улья."}</p></div><time dateTime={reading?.ts}>{reading ? formatDate(reading.ts) : ""}</time></div>
            : <p className="event-unavailable">Сводная оценка пока недоступна. Ниже показано последнее чтение без интерпретации состояния.</p>}
        </section>

        <section className="events-section" aria-labelledby="upcoming-title"><div className="section-heading"><h2 id="upcoming-title">Ближайшие события</h2><a className="text-action" href="/tasks">К календарю</a></div>
          {upcomingTasks.length ? <div className="upcoming-list">{upcomingTasks.map((task) => <article key={task.id}><time dateTime={task.due_at}>{new Intl.DateTimeFormat("ru-RU", { weekday: "short", day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" }).format(new Date(task.due_at))}</time><strong>{task.title}</strong><span>Улей № {hives.find((hive) => hive.id === task.hive_id)?.number ?? task.hive_id}</span></article>)}</div> : <p className="event-unavailable">Предстоящих задач нет.</p>}
        </section>

        <section className="events-section" aria-labelledby="sounds-title"><div className="section-heading"><h2 id="sounds-title">Звуки в ульях</h2><span>{reading ? `${reading.sound_freq_hz} Гц · ${reading.sound_db} дБ` : "Нет замеров"}</span></div>
          {reading ? <div className="sound-player"><span className="sound-wave" aria-hidden="true">▂ ▄ ▆ ▃ ▅ ▂ ▄ ▆ ▃</span><p>Последний замер: {reading.sound_freq_hz} Гц, {reading.sound_db} дБ.</p>{hiveAudio.map((item) => <div key={item.id}><span>{item.title || "Аудиозапись"}</span><audio controls preload="none" src={item.url}>Аудиоплеер не поддерживается браузером.</audio></div>)}{hiveAudio.length === 0 && <p>Сохранённых аудиозаписей нет.</p>}</div> : <p className="event-unavailable">Звуковые замеры пока недоступны.</p>}
        </section>

        <section id="alerts" className="alerts-section" aria-labelledby="alerts-title">
          <div className="section-heading alerts-heading"><div><h2 id="alerts-title">Лента тревог</h2><span>{alertsState === "ready" ? `${alerts.length} ${alerts.length === 1 ? "событие" : "событий"}` : ""}</span></div>
            <div className="alert-filter" role="group" aria-label="Фильтр тревог"><button type="button" className={!showResolved ? "filter-active" : ""} aria-pressed={!showResolved} onClick={() => setShowResolved(false)}>Активные</button><button type="button" className={showResolved ? "filter-active" : ""} aria-pressed={showResolved} onClick={() => setShowResolved(true)}>Все</button></div>
          </div>
          {alertError && <p className="alert-action-error" role="alert">{alertError}</p>}
          {alertsState === "loading" && <p className="analytics-message" aria-live="polite">Загружаем тревоги…</p>}
          {alertsState === "error" && <p className="analytics-message analytics-error" role="status">Не удалось загрузить ленту тревог.</p>}
          {alertsState === "ready" && alerts.length === 0 && <p className="analytics-message">{showResolved ? "Для этого улья тревог пока нет." : "Активных тревог нет."}</p>}
          {alertsState === "ready" && alerts.length > 0 && <div className="alert-list">{alerts.map((alert) => <article key={alert.id} className={`alert-item alert-${alert.severity}${alert.resolved ? " alert-resolved" : ""}`}>
            <span className="alert-severity-mark" aria-hidden="true">{alert.severity === "critical" ? "!" : alert.severity === "warn" ? "•" : "i"}</span>
            <div className="alert-content"><div className="alert-meta"><strong>{alertKindLabels[alert.kind] ?? alert.kind}</strong><span className={`severity-label severity-${alert.severity}`}>{alert.severity === "critical" ? "Критично" : alert.severity === "warn" ? "Предупреждение" : "Информация"}</span>{alert.resolved && <span className="resolved-label">Решено</span>}</div>
              <p>{alert.message}</p>{alert.advice && <p className="alert-advice"><strong>Совет:</strong> {alert.advice}</p>}<time dateTime={alert.ts}>{formatDate(alert.ts)}</time>
            </div>
            {!alert.resolved && <div className="alert-actions"><button type="button" className="advice-button" disabled={alertAction !== null} onClick={() => void alertRequest(alert.id, "advice")}>{alertAction === alert.id ? "Запрос…" : alert.advice ? "Обновить совет" : "Получить совет"}</button><button type="button" className="resolve-button" disabled={alertAction !== null} onClick={() => void alertRequest(alert.id, "resolve")}>Решено</button></div>}
          </article>)}</div>}
        </section>
      </div>}
    </div>
  );
}
