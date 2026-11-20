"use client";

import { useCallback, useEffect, useMemo, useState } from "react";

type Apiary = { id: number; name: string; region: string };
type Hive = { id: number; apiary_id: number; number: number };
type TaskItem = { id: number; hive_id: number; title: string; due_at: string; remind_at: string | null; assignee: string | null; done: boolean; photo_report_url?: string | null };

const API_BASE = (process.env.NEXT_PUBLIC_API_BASE_URL || "http://127.0.0.1:8000").replace(/\/$/, "");
const LOCAL_DEMO = process.env.NODE_ENV === "development";
const monthFormatter = new Intl.DateTimeFormat("ru-RU", { month: "long", year: "numeric" });
const dateFormatter = new Intl.DateTimeFormat("ru-RU", { weekday: "long", day: "numeric", month: "long" });
const timeFormatter = new Intl.DateTimeFormat("ru-RU", { hour: "2-digit", minute: "2-digit" });

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const headers = new Headers(init?.headers);
  if (LOCAL_DEMO) headers.set("X-Demo-Seed", "true");
  const response = await fetch(`${API_BASE}${path}`, { cache: "no-store", ...init, headers });
  if (!response.ok) throw new Error(`HTTP ${response.status}`);
  return response.json() as Promise<T>;
}

function dateKey(date: Date) {
  return `${date.getFullYear()}-${String(date.getMonth() + 1).padStart(2, "0")}-${String(date.getDate()).padStart(2, "0")}`;
}

export default function TasksPage() {
  const [apiaries, setApiaries] = useState<Apiary[]>([]);
  const [hives, setHives] = useState<Hive[]>([]);
  const [apiaryId, setApiaryId] = useState("");
  const [hiveId, setHiveId] = useState("");
  const [tasks, setTasks] = useState<TaskItem[]>([]);
  const [month, setMonth] = useState(() => new Date(new Date().getFullYear(), new Date().getMonth(), 1));
  const [selectedDate, setSelectedDate] = useState(() => dateKey(new Date()));
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [dialogOpen, setDialogOpen] = useState(false);
  const [saving, setSaving] = useState(false);
  const [title, setTitle] = useState("");
  const [dueTime, setDueTime] = useState("09:00");
  const [allDay, setAllDay] = useState(false);
  const [endTime, setEndTime] = useState("10:00");
  const [reminderMinutes, setReminderMinutes] = useState("30");
  const [secondReminderMinutes, setSecondReminderMinutes] = useState("");
  const [assignee, setAssignee] = useState("");

  const loadTasks = useCallback(async (id = hiveId, visibleMonth = month) => {
    if (!id) { setTasks([]); setLoading(false); return; }
    setLoading(true);
    setError("");
    const from = new Date(visibleMonth.getFullYear(), visibleMonth.getMonth(), 1);
    const to = new Date(visibleMonth.getFullYear(), visibleMonth.getMonth() + 1, 1);
    const params = new URLSearchParams({ hive_id: id, from: from.toISOString(), to: to.toISOString() });
    try { setTasks(await request<TaskItem[]>(`/api/tasks?${params}`)); }
    catch { setError("Не удалось загрузить задачи. Проверьте соединение с API."); }
    finally { setLoading(false); }
  }, [hiveId, month]);

  useEffect(() => {
    let cancelled = false;
    request<Apiary[]>("/api/apiaries").then(async (items) => {
      if (cancelled) return;
      setApiaries(items);
      const first = items[0];
      if (!first) { setLoading(false); return; }
      setApiaryId(String(first.id));
      const hiveItems = await request<Hive[]>(`/api/apiaries/${first.id}/hives`);
      if (cancelled) return;
      setHives(hiveItems);
      if (hiveItems[0]) setHiveId(String(hiveItems[0].id));
      else setLoading(false);
    }).catch(() => { if (!cancelled) { setError("Не удалось загрузить пасеки."); setLoading(false); } });
    return () => { cancelled = true; };
  }, []);

  useEffect(() => { if (hiveId) void loadTasks(hiveId, month); }, [hiveId, month, loadTasks]);

  const calendarDays = useMemo(() => {
    const first = new Date(month.getFullYear(), month.getMonth(), 1);
    const offset = (first.getDay() + 6) % 7;
    const count = new Date(month.getFullYear(), month.getMonth() + 1, 0).getDate();
    const cellCount = Math.ceil((offset + count) / 7) * 7;
    return Array.from({ length: cellCount }, (_, index) => {
      const date = new Date(month.getFullYear(), month.getMonth(), index - offset + 1);
      return { date, key: dateKey(date), inMonth: date.getMonth() === month.getMonth() };
    });
  }, [month]);

  const tasksByDay = useMemo(() => tasks.reduce<Record<string, TaskItem[]>>((groups, task) => {
    const key = dateKey(new Date(task.due_at));
    (groups[key] ??= []).push(task);
    return groups;
  }, {}), [tasks]);
  const selectedTasks = tasksByDay[selectedDate] ?? [];
  const hourlyTasks = useMemo(() => Array.from({ length: 18 }, (_, index) => ({ hour: index + 6, tasks: selectedTasks.filter((task) => new Date(task.due_at).getHours() === index + 6) })), [selectedTasks]);
  const activeHive = hives.find((item) => String(item.id) === hiveId);
  const today = dateKey(new Date());

  async function changeApiary(id: string) {
    setApiaryId(id);
    setHiveId("");
    setTasks([]);
    setLoading(true);
    try {
      const data = await request<Hive[]>(`/api/apiaries/${id}/hives`);
      setHives(data);
      if (data[0]) setHiveId(String(data[0].id));
      else setLoading(false);
    } catch { setError("Не удалось загрузить ульи этой пасеки."); setLoading(false); }
  }

  async function createTask(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!hiveId) return;
    setSaving(true);
    setError("");
    try {
      const dueAt = new Date(`${selectedDate}T${allDay ? "06:00" : dueTime}`);
      await request<TaskItem>("/api/tasks", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({
        hive_id: Number(hiveId), title: title.trim(), due_at: dueAt.toISOString(), remind_at: reminderMinutes ? new Date(dueAt.getTime() - Number(reminderMinutes) * 60000).toISOString() : secondReminderMinutes ? new Date(dueAt.getTime() - Number(secondReminderMinutes) * 60000).toISOString() : null, assignee: assignee.trim() || null,
      }) });
      setDialogOpen(false); setTitle(""); setAssignee("");
      await loadTasks();
    } catch { setError("Не удалось создать задачу."); }
    finally { setSaving(false); }
  }

  async function completeTask(task: TaskItem) {
    try {
      const updated = await request<TaskItem>(`/api/tasks/${task.id}/complete`, { method: "POST" });
      setTasks((current) => current.map((item) => item.id === task.id ? updated : item));
    } catch { setError("Не удалось отметить задачу выполненной."); }
  }

  return <div className="workspace tasks-workspace">
    <header className="page-heading"><div><p className="eyebrow">ПАСЕКА / ПЛАНИРОВАНИЕ</p><h1>Задачи</h1></div><button className="refresh-button" type="button" onClick={() => setDialogOpen(true)} disabled={!hiveId}><span aria-hidden="true">+</span> Новая задача</button></header>
    <div className="selectors task-selectors">
      <label>Пасека<select value={apiaryId} onChange={(event) => void changeApiary(event.target.value)} disabled={!apiaries.length}>{apiaries.map((item) => <option key={item.id} value={item.id}>{item.name} · {item.region}</option>)}{!apiaries.length && <option value="">Нет доступных пасек</option>}</select></label>
      <label>Улей<select value={hiveId} onChange={(event) => setHiveId(event.target.value)} disabled={!hives.length}>{hives.map((item) => <option key={item.id} value={item.id}>Улей № {item.number}</option>)}{!hives.length && <option value="">Нет ульев</option>}</select></label>
      {activeHive && <span className="hive-caption">ID {activeHive.id}</span>}
    </div>
    {error && <div className="notice notice-error" role="alert">{error}</div>}
    <section className="calendar-section" aria-label="Календарь задач">
      <div className="calendar-toolbar"><button className="calendar-arrow" type="button" aria-label="Предыдущий месяц" onClick={() => setMonth((value) => new Date(value.getFullYear(), value.getMonth() - 1, 1))}>‹</button><h2>{monthFormatter.format(month)}</h2><button className="calendar-arrow" type="button" aria-label="Следующий месяц" onClick={() => setMonth((value) => new Date(value.getFullYear(), value.getMonth() + 1, 1))}>›</button><button className="calendar-today" type="button" onClick={() => { const now = new Date(); setMonth(new Date(now.getFullYear(), now.getMonth(), 1)); setSelectedDate(dateKey(now)); }}>Сегодня</button><button className="primary-button calendar-add" type="button" onClick={() => setDialogOpen(true)} disabled={!hiveId}>+ Новое событие</button></div>
      <div className="calendar-grid" role="grid" aria-label={monthFormatter.format(month)}>
        {["Пн", "Вт", "Ср", "Чт", "Пт", "Сб", "Вс"].map((day) => <div className="calendar-weekday" role="columnheader" key={day}>{day}</div>)}
        {calendarDays.map(({ date, key, inMonth }) => <button key={key} type="button" role="gridcell" aria-label={`${dateFormatter.format(date)}${(tasksByDay[key]?.length ?? 0) ? `, задач: ${tasksByDay[key].length}` : ""}`} aria-pressed={selectedDate === key} className={`calendar-day${inMonth ? "" : " calendar-outside"}${today === key ? " calendar-current" : ""}${selectedDate === key ? " calendar-selected" : ""}`} onClick={() => setSelectedDate(key)}><span>{date.getDate()}</span>{tasksByDay[key]?.length ? <i className="calendar-task-dot" aria-hidden="true" /> : null}<small>{tasksByDay[key]?.length ? `${tasksByDay[key].length} задач` : ""}</small></button>)}
      </div>
    </section>
    <section className="day-tasks-section" aria-labelledby="day-tasks-title"><div className="section-heading"><div><h2 id="day-tasks-title">{dateFormatter.format(new Date(`${selectedDate}T12:00:00`))}</h2><span>{selectedTasks.length} задач</span></div><button className="text-action" type="button" onClick={() => setDialogOpen(true)} disabled={!hiveId}>Добавить</button></div>
      {loading ? <p className="analytics-message" aria-live="polite">Загружаем календарь…</p> : <div className="hourly-calendar">{hourlyTasks.map(({ hour, tasks: slot }) => <div className="hour-slot" key={hour}><time>{String(hour).padStart(2, "0")}:00</time><div>{slot.map((task) => <article key={task.id} className={`task-item${task.done ? " task-done" : ""}`}><button className="task-check" type="button" aria-label={task.done ? "Задача выполнена" : "Отметить выполненной"} disabled={task.done} onClick={() => void completeTask(task)}>{task.done ? "✓" : ""}</button><div className="task-copy"><strong>{task.title}</strong>{task.assignee && <span>{task.assignee}</span>}{task.photo_report_url && <a className="task-report-link" href={`${API_BASE}${task.photo_report_url}`} target="_blank" rel="noreferrer"><img src={`${API_BASE}${task.photo_report_url}`} alt={`Фотоотчёт: ${task.title}`} />Фотоотчёт</a>}</div>{task.done && <span className="task-completed-label">Выполнено</span>}</article>)}</div></div>)}</div>}
    </section>
    {dialogOpen && <div className="dialog-backdrop" role="presentation" onMouseDown={(event) => { if (event.target === event.currentTarget && !saving) setDialogOpen(false); }}><section className="task-dialog" role="dialog" aria-modal="true" aria-labelledby="task-dialog-title"><div className="task-dialog-heading"><h2 id="task-dialog-title">Новое событие</h2><button type="button" aria-label="Закрыть" onClick={() => setDialogOpen(false)} disabled={saving}>×</button></div><form onSubmit={createTask}><label>Улей<select value={hiveId} onChange={(event) => setHiveId(event.target.value)}>{hives.map((item) => <option key={item.id} value={item.id}>Улей № {item.number}</option>)}</select></label><label>Описание<input autoFocus required maxLength={200} value={title} onChange={(event) => setTitle(event.target.value)} placeholder="Например, осмотреть рамки" /></label><div className="task-form-row"><label>Дата<input type="date" required value={selectedDate} onChange={(event) => setSelectedDate(event.target.value)} /></label><label>Время начала<input type="time" required value={dueTime} onChange={(event) => setDueTime(event.target.value)} disabled={allDay} /></label></div><div className="task-form-row"><label>Время окончания<input type="time" value={endTime} onChange={(event) => setEndTime(event.target.value)} disabled={allDay} /></label><label>Напоминание за, мин<input type="number" min="0" value={reminderMinutes} onChange={(event) => setReminderMinutes(event.target.value)} /></label></div><label>Второе напоминание за, мин<input type="number" min="0" value={secondReminderMinutes} onChange={(event) => setSecondReminderMinutes(event.target.value)} /></label><label className="all-day-toggle"><input type="checkbox" checked={allDay} onChange={(event) => setAllDay(event.target.checked)} /> Весь день</label><label>Ответственный<input value={assignee} onChange={(event) => setAssignee(event.target.value)} placeholder="Не назначен" /></label><div className="task-dialog-actions"><button className="secondary-button" type="button" onClick={() => setDialogOpen(false)} disabled={saving}>Отмена</button><button className="primary-button" type="submit" disabled={saving || !title.trim()}>{saving ? "Сохраняем…" : "Создать событие"}</button></div></form></section></div>}
  </div>;
}
