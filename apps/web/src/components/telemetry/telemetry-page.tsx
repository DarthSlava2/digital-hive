"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import { useSearchParams } from "next/navigation";
import { Download } from "lucide-react";

type Apiary = { id: number; name: string; region: string };
type Hive = { id: number; apiary_id: number; number: number };
type Reading = { ts: string; temp_in: number; temp_out: number; humidity: number; co2_ppm: number; weight_kg: number; sound_db: number; sound_freq_hz: number; tilt_deg: number; lid_open: boolean };
type Point = Reading & { count?: number };
type Alert = { id: number; hive_id: number; ts: string; kind: string; severity: "info" | "warn" | "critical"; message: string; advice: string | null; resolved: boolean };
type Period = "24h" | "7d" | "30d";
type Props = { mode: "alerts" | "analytics"; initialHiveId?: string; initialResolved?: boolean };
const API = (process.env.NEXT_PUBLIC_API_BASE_URL || "http://127.0.0.1:8000").replace(/\/$/, "");
const LOCAL_DEMO = process.env.NODE_ENV === "development";
const periods: { id: Period; label: string; hours: number; bucket: "hour" | "day" }[] = [{ id: "24h", label: "24 часа", hours: 24, bucket: "hour" }, { id: "7d", label: "7 дней", hours: 168, bucket: "hour" }, { id: "30d", label: "30 дней", hours: 720, bucket: "day" }];
const metrics = [{ key: "temp_in", label: "Температура", unit: "°C", color: "#e65c35" }, { key: "humidity", label: "Влажность", unit: "%", color: "#3888a6" }, { key: "weight_kg", label: "Масса", unit: "кг", color: "#64874f" }, { key: "co2_ppm", label: "CO₂", unit: "ppm", color: "#ae7d24" }] as const;
const kinds: Record<string, string> = { overheat: "Перегрев", humidity: "Влажность", co2: "Уровень CO₂", swarm: "Возможное роение", stress: "Стресс пчёл", lid_open: "Открыта крышка", fall: "Наклон или падение", weight_drop: "Снижение массы", pesticide: "Риск пестицидов" };
async function get<T>(path: string): Promise<T> { const res = await fetch(`${API}${path}`, { cache: "no-store", headers: LOCAL_DEMO ? { "X-Demo-Seed": "true" } : undefined }); if (!res.ok) throw new Error(`HTTP ${res.status}`); return res.json() as Promise<T>; }
const date = (value: string) => new Intl.DateTimeFormat("ru-RU", { dateStyle: "medium", timeStyle: "short" }).format(new Date(value));
function exportCsv(points: Point[], hiveId: string) {
  const rows = [["Дата", "Температура, °C", "Влажность, %", "CO2, ppm", "Масса, кг", "Частота, Гц", "Наклон, °", "Крышка"], ...points.map((point) => [point.ts, point.temp_in, point.humidity, point.co2_ppm, point.weight_kg, point.sound_freq_hz, point.tilt_deg, point.lid_open ? "Открыта" : "Закрыта"])];
  const blob = new Blob(["\uFEFF" + rows.map((row) => row.map((value) => `"${String(value).replaceAll('"', '""')}"`).join(";")).join("\r\n")], { type: "text/csv;charset=utf-8" });
  const url = URL.createObjectURL(blob), link = document.createElement("a"); link.href = url; link.download = `ulyi-${hiveId}-analitika.csv`; link.click(); URL.revokeObjectURL(url);
}

function Chart({ points, metric, period }: { points: Point[]; metric: typeof metrics[number]; period: Period }) {
  const values = points.map((point) => point[metric.key]);
  const min = Math.min(...values), max = Math.max(...values), span = max - min || Math.max(Math.abs(max) * 0.08, 1);
  const path = values.map((value, index) => `${index ? "L" : "M"}${12 + index / Math.max(values.length - 1, 1) * 376},${94 - (value - min) / span * 76}`).join(" ");
  const label = (point: Point) => new Intl.DateTimeFormat("ru-RU", period === "24h" ? { hour: "2-digit", minute: "2-digit" } : { day: "numeric", month: "short" }).format(new Date(point.ts));
  return <article className="chart-panel"><div className="chart-title"><h3>{metric.label}</h3><span>{values.at(-1)} {metric.unit}</span></div><svg className="history-chart" viewBox="0 0 400 112" role="img" aria-label={`${metric.label}: от ${min} до ${max} ${metric.unit}`}>{[18, 56, 94].map((y) => <line key={y} x1="12" x2="388" y1={y} y2={y} className="chart-gridline" />)}<path d={path} fill="none" stroke={metric.color} strokeWidth="2.5" strokeLinejoin="round" strokeLinecap="round" />{values.length === 1 && <circle cx="12" cy={94 - (values[0] - min) / span * 76} r="4" fill={metric.color} />}</svg><div className="chart-axis"><span>{label(points[0])}</span><span>{label(points[points.length - 1])}</span></div><div className="chart-range"><span>Мин. <strong>{min} {metric.unit}</strong></span><span>Макс. <strong>{max} {metric.unit}</strong></span></div></article>;
}

export function TelemetryPage({ mode, initialHiveId = "", initialResolved = false }: Props) {
  const search = useSearchParams();
  const [apiaries, setApiaries] = useState<Apiary[]>([]), [hives, setHives] = useState<Hive[]>([]), [apiaryId, setApiaryId] = useState(""), [hiveId, setHiveId] = useState("");
  const [period, setPeriod] = useState<Period>("24h"), [points, setPoints] = useState<Point[]>([]), [alerts, setAlerts] = useState<Alert[]>([]);
  const [loading, setLoading] = useState(true), [error, setError] = useState(""), [resolved, setResolved] = useState(initialResolved || search.get("resolved") === "true"), [action, setAction] = useState<number | null>(null);
  const loadApiaries = useCallback(async () => {
    setLoading(true);
    try {
      const list = await get<Apiary[]>("/api/apiaries"); setApiaries(list);
      let aid = search.get("apiary_id") || String(list[0]?.id || ""); if (!list.some((item) => String(item.id) === aid)) aid = String(list[0]?.id || ""); setApiaryId(aid);
      const hiveList = aid ? await get<Hive[]>(`/api/apiaries/${aid}/hives`) : []; setHives(hiveList);
      let hid = initialHiveId || search.get("hive_id") || String(hiveList[0]?.id || ""); if (!hiveList.some((item) => String(item.id) === hid)) hid = String(hiveList[0]?.id || ""); setHiveId(hid); setError("");
    } catch { setError("Не удалось загрузить пасеки. Проверьте доступность API."); } finally { setLoading(false); }
  }, [initialHiveId, search]);
  useEffect(() => { void loadApiaries(); }, [loadApiaries]);
  async function changeApiary(id: string) { setApiaryId(id); setHiveId(""); try { const list = await get<Hive[]>(`/api/apiaries/${id}/hives`); setHives(list); setHiveId(String(list[0]?.id || "")); } catch { setError("Не удалось загрузить ульи."); } }
  useEffect(() => {
    if (!hiveId) return; let cancelled = false;
    const run = async () => { try {
      if (mode === "analytics") { const selected = periods.find((item) => item.id === period)!; const end = new Date(), start = new Date(end.getTime() - selected.hours * 3600000); const params = new URLSearchParams({ from: start.toISOString(), to: end.toISOString(), bucket: selected.bucket }); const data = await get<Point[]>(`/api/hives/${hiveId}/readings?${params}`); if (!cancelled) setPoints(data); }
      else { const params = new URLSearchParams({ hive_id: hiveId }); if (!resolved) params.set("resolved", "false"); const data = await get<Alert[]>(`/api/alerts?${params}`); if (!cancelled) setAlerts(data); }
      if (!cancelled) setError("");
    } catch { if (!cancelled) setError(mode === "analytics" ? "Не удалось загрузить историю телеметрии." : "Не удалось загрузить тревоги."); } };
    void run(); return () => { cancelled = true; };
  }, [hiveId, period, resolved, mode]);
  async function doAction(id: number, actionName: "resolve" | "advice") { setAction(id); try { const response = await fetch(`${API}/api/alerts/${id}/${actionName}`, { method: "POST", cache: "no-store", headers: LOCAL_DEMO ? { "X-Demo-Seed": "true" } : undefined }); if (!response.ok) throw new Error(); const updated = await response.json() as Alert; setAlerts((current) => resolved || !updated.resolved ? current.map((item) => item.id === id ? updated : item) : current.filter((item) => item.id !== id)); setError(""); } catch { setError("Не удалось выполнить действие с тревогой."); } finally { setAction(null); } }
  const activeHive = useMemo(() => hives.find((hive) => String(hive.id) === hiveId), [hives, hiveId]);
  return <div className="workspace"><header className="page-heading"><div><p className="eyebrow">ПАСЕКА / {mode === "alerts" ? "СОБЫТИЯ" : "ПОКАЗАТЕЛИ"}</p><h1>{mode === "alerts" ? "Тревоги" : "Аналитика"}</h1></div><button className="refresh-button" onClick={() => void loadApiaries()} disabled={loading}><span aria-hidden="true">↻</span> Обновить</button></header>
    <div className="selectors"><label>Пасека<select value={apiaryId} onChange={(event) => void changeApiary(event.target.value)} disabled={!apiaries.length}>{apiaries.map((apiary) => <option key={apiary.id} value={apiary.id}>{apiary.name} · {apiary.region}</option>)}{!apiaries.length && <option value="">Нет доступных пасек</option>}</select></label><label>Улей<select value={hiveId} onChange={(event) => setHiveId(event.target.value)} disabled={!hives.length}>{hives.map((hive) => <option key={hive.id} value={hive.id}>Улей № {hive.number}</option>)}{!hives.length && <option value="">Нет ульев</option>}</select></label>{activeHive && <span className="hive-caption">ID {activeHive.id}</span>}</div>
    {error && <div className="notice notice-error" role="alert">{error}</div>}{loading && <p className="analytics-message" aria-live="polite">Загружаем данные…</p>}{!loading && !hiveId && !error && <p className="analytics-message">Нет доступных ульев.</p>}
    {mode === "analytics" && hiveId && <section className="analytics-section"><div className="section-heading analytics-heading"><div><h2>Аналитика телеметрии</h2><p>Динамика показателей и состояние улья{points.length ? ` · ${points.length} измерений` : ""}</p></div><div className="analytics-actions"><div className="period-control" role="group" aria-label="Период аналитики">{periods.map((item) => <button key={item.id} className={period === item.id ? "period-active" : ""} aria-pressed={period === item.id} onClick={() => setPeriod(item.id)}>{item.label}</button>)}</div><button className="secondary-button" type="button" disabled={!points.length} onClick={() => exportCsv(points, hiveId)} aria-label="Выгрузить CSV" title="Выгрузить CSV"><Download size={15} /> Выгрузить</button></div></div>{!error && !loading && !points.length ? <p className="analytics-message">За выбранный период показаний нет.</p> : !error && points.length > 0 && <><div className="chart-grid">{metrics.map((metric) => <Chart key={metric.key} points={points} metric={metric} period={period} />)}</div><article className="state-chart-panel"><div className="chart-title"><h3>Состояние улья</h3><span>{points.filter((point) => point.lid_open || point.tilt_deg > 15 || point.sound_db > 65).length} измерений с отклонениями</span></div><div className="state-bars" role="img" aria-label={`Состояние по ${points.length} измерениям`}>{points.map((point, index) => <span key={`${point.ts}-${index}`} className={point.lid_open || point.tilt_deg > 15 || point.sound_db > 65 ? "state-bar state-bar-alert" : "state-bar"} title={`${date(point.ts)}: ${point.lid_open || point.tilt_deg > 15 || point.sound_db > 65 ? "есть отклонение" : "без критичных отклонений"}`} />)}</div><div className="state-legend"><span><i />Без критичных отклонений</span><span><i />Требует проверки</span></div></article></>}</section>}
    {mode === "alerts" && hiveId && <section className="alerts-section"><div className="section-heading alerts-heading"><div><h2>Лента тревог</h2><span>{alerts.length} событий</span></div><div className="alert-filter" role="group" aria-label="Фильтр тревог"><button className={!resolved ? "filter-active" : ""} aria-pressed={!resolved} onClick={() => setResolved(false)}>Активные</button><button className={resolved ? "filter-active" : ""} aria-pressed={resolved} onClick={() => setResolved(true)}>Все</button></div></div>{!error && alerts.length === 0 ? <p className="analytics-message">{resolved ? "Для этого улья тревог пока нет." : "Активных тревог нет."}</p> : <div className="alert-list">{alerts.map((alert) => <article key={alert.id} className={`alert-item alert-${alert.severity}${alert.resolved ? " alert-resolved" : ""}`}><span className="alert-severity-mark" aria-hidden="true">{alert.severity === "critical" ? "!" : alert.severity === "warn" ? "•" : "i"}</span><div className="alert-content"><div className="alert-meta"><strong>{kinds[alert.kind] || alert.kind}</strong><span className={`severity-label severity-${alert.severity}`}>{alert.severity === "critical" ? "Критично" : alert.severity === "warn" ? "Предупреждение" : "Информация"}</span>{alert.resolved && <span className="resolved-label">Решено</span>}</div><p>{alert.message}</p>{alert.advice && <p className="alert-advice"><strong>Совет:</strong> {alert.advice}</p>}<time dateTime={alert.ts}>{date(alert.ts)}</time></div>{!alert.resolved && <div className="alert-actions"><button disabled={action !== null} onClick={() => void doAction(alert.id, "advice")}>{action === alert.id ? "Запрос…" : alert.advice ? "Обновить совет" : "Получить совет"}</button><button className="resolve-button" disabled={action !== null} onClick={() => void doAction(alert.id, "resolve")}>Решено</button></div>}</article>)}</div>}</section>}
  </div>;
}
