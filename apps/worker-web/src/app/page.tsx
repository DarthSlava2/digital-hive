"use client";

import { FormEvent, useEffect, useState } from "react";
import { AlertTriangle, Bell, Check, CheckCircle2, ClipboardCheck, Copy, Map, Settings, UserRound, Wallet, X } from "lucide-react";

const API = (process.env.NEXT_PUBLIC_API_BASE_URL || "http://127.0.0.1:8000").replace(/\/$/, "");
const TOKEN_KEY = "digital-hive-worker-token";
type Task = { id: number; hive_id: number; title: string; description: string; due_at: string; status: "new" | "in_progress" | "done"; done: boolean; photo_report_url?: string | null };
type Dashboard = { worker: { full_name: string; position: string }; apiary: { id: number; name: string; region: string } | null; hives: { id: number; number: number; scheme_x: number; scheme_y: number }[]; readings: { hive_id: number; number: number; temp_in: number; humidity: number; weight_kg: number; co2_ppm: number; lid_open: boolean; ts: string }[]; alerts: { id: number; hive_id: number; message: string }[]; tasks: Task[]; shifts: { id: number; amount: number; worked_at: string; ended_at: string | null; status: string }[]; payments: { id: number; amount: number; status: string; note: string; created_at: string }[] };
type Mode = "register" | "login" | "code" | "dashboard";
const avatarUrl = (url: string) => url.startsWith("http") ? url : `${API}${url}`;
function urlBase64ToUint8Array(value: string) { const padding = "=".repeat((4 - value.length % 4) % 4); const raw = atob((value + padding).replace(/-/g, "+").replace(/_/g, "/")); return Uint8Array.from(raw, (char) => char.charCodeAt(0)); }

export default function WorkerPortal() {
  const [mode, setMode] = useState<Mode>("register"), [login, setLogin] = useState(""), [password, setPassword] = useState(""), [fullName, setFullName] = useState("");
  const [token, setToken] = useState(""), [inviteCode, setInviteCode] = useState(""), [data, setData] = useState<Dashboard | null>(null), [notice, setNotice] = useState(""), [busy, setBusy] = useState(false), [copied, setCopied] = useState(false);
  const [settingsOpen, setSettingsOpen] = useState(false), [pushEnabled, setPushEnabled] = useState(false), [profile, setProfile] = useState({ full_name: "", login: "", avatar_url: "", password: "" });
  async function request(path: string, init: RequestInit = {}, auth = true) { const headers = new Headers(init.headers); if (auth && token) headers.set("Authorization", `Bearer ${token}`); return fetch(`${API}${path}`, { ...init, headers, credentials: "include", cache: "no-store" }); }
  async function loadDashboard(accessToken = token) { const headers = new Headers({ Authorization: `Bearer ${accessToken}` }); const response = await fetch(`${API}/api/worker/dashboard`, { headers, cache: "no-store" }); if (!response.ok) { const profileResponse = await fetch(`${API}/api/worker-portal/me`, { headers, cache: "no-store" }); if (profileResponse.ok) { const profile = await profileResponse.json() as { invite_code?: string; connected: boolean }; if (!profile.connected) { setInviteCode(profile.invite_code || ""); setMode("code"); return; } } logout(); setNotice("Не удалось открыть подключённый кабинет. Войдите снова."); return; } setData(await response.json() as Dashboard); setMode("dashboard"); }
  // The portal restores one stored session when the browser opens.
  // eslint-disable-next-line react-hooks/exhaustive-deps
  useEffect(() => { const stored = localStorage.getItem(TOKEN_KEY); if (stored) { setToken(stored); void loadDashboard(stored); } }, []);
  useEffect(() => {
    if (mode !== "dashboard" || !token) return;
    let closed = false, timer: number | undefined;
    const connect = () => {
      const socket = new WebSocket(`${API.replace(/^http/, "ws")}/api/messages/ws?token=${encodeURIComponent(token)}`);
      socket.onmessage = (event) => { try { const payload = JSON.parse(event.data) as { type?: string; notification?: { title: string; body: string }; message?: { conversation_id: number } }; if (payload.type === "notification" && payload.notification) { setNotice(`${payload.notification.title}: ${payload.notification.body}`); void loadDashboard(token); } else if (payload.type === "task_created") void loadDashboard(token); } catch { /* Ignore malformed socket messages. */ } };
      socket.onclose = () => { if (!closed) timer = window.setTimeout(connect, 2500); };
      socket.onerror = () => socket.close();
      return socket;
    };
    const socket = connect();
    return () => { closed = true; if (timer) window.clearTimeout(timer); socket?.close(); };
  }, [mode, token]);
  useEffect(() => {
    if (!token || mode !== "dashboard") return;
    const refresh = () => { if (document.visibilityState === "visible") void loadDashboard(token); };
    const timer = window.setInterval(refresh, 12000);
    window.addEventListener("focus", refresh);
    return () => { window.clearInterval(timer); window.removeEventListener("focus", refresh); };
  }, [mode, token]);
  useEffect(() => { if (!token || mode !== "dashboard") return; void request("/api/worker-portal/me").then((response) => response.ok ? response.json() as Promise<{ full_name: string; login: string; avatar_url?: string }> : null).then((value) => { if (value) setProfile((current) => ({ ...current, full_name: value.full_name, login: value.login, avatar_url: value.avatar_url || "" })); }); }, [token, mode]);
  async function register(event: FormEvent) {
    event.preventDefault(); setBusy(true); setNotice("");
    try {
      const response = await request("/api/worker-portal/register", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ full_name: fullName, login, password }) }, false);
      const result = await response.json().catch(() => null) as { invite_code?: string; access_token?: string; detail?: string | { msg?: string }[] } | null;
      if (response.ok && result?.access_token && result.invite_code) {
        setToken(result.access_token); localStorage.setItem(TOKEN_KEY, result.access_token); setInviteCode(result.invite_code); setMode("code");
        setNotice("Аккаунт создан. Сохраните код подключения.");
      } else if (response.status === 409) setNotice("Этот логин уже зарегистрирован. Войдите или выберите другой логин.");
      else if (typeof result?.detail === "string" && result.detail === "password is too simple") setNotice("Пароль слишком простой. Добавьте заглавную и строчную буквы, цифру и спецсимвол.");
      else if (response.status === 422 && Array.isArray(result?.detail)) setNotice("Проверьте ФИО, логин и пароль: логин от 3 символов, пароль от 8.");
      else setNotice("Сервис не смог создать аккаунт. Повторите попытку позже.");
    } catch { setNotice("Не удалось связаться с сервером. Проверьте, что API запущен, и повторите попытку."); }
    finally { setBusy(false); }
  }
  async function signIn(event: FormEvent) { event.preventDefault(); setBusy(true); setNotice(""); const response = await request("/api/auth/worker", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ login, password }) }, false); const result = await response.json().catch(() => null) as { access_token?: string } | null; if (!response.ok || !result?.access_token) setNotice("Неверный логин или пароль."); else { setToken(result.access_token); localStorage.setItem(TOKEN_KEY, result.access_token); await loadDashboard(result.access_token); } setBusy(false); }
  async function updateTask(task: Task, status: "in_progress" | "done") { const response = await request(`/api/workers/tasks/${task.id}`, { method: "PATCH", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ status }) }); if (response.ok) setData((current) => current ? { ...current, tasks: current.tasks.map((item) => item.id === task.id ? { ...item, status, done: status === "done" } : item) } : current); else setNotice("Не удалось обновить задачу."); }
  async function completeTaskWithPhoto(task: Task, file?: File) { if (!file) return; const form = new FormData(); form.set("file", file); const response = await request(`/api/workers/tasks/${task.id}/complete-with-photo`, { method: "POST", body: form }); if (!response.ok) { setNotice(response.status === 413 ? "Фото должно быть меньше 8 МБ." : "Не удалось прикрепить фотоотчёт."); return; } const updated = await response.json() as Task; setData((current) => current ? { ...current, tasks: current.tasks.map((item) => item.id === task.id ? updated : item) } : current); setNotice("Задание выполнено, фотоотчёт прикреплён."); }
  async function copyCode() { await navigator.clipboard.writeText(inviteCode); setCopied(true); window.setTimeout(() => setCopied(false), 1500); }
  async function enablePush() {
    if (!("serviceWorker" in navigator) || !("PushManager" in window) || !("Notification" in window)) {
      setNotice("Этот браузер не поддерживает push уведомления.");
      return;
    }

    setBusy(true);
    try {
      const permission = await Notification.requestPermission();
      if (permission !== "granted") {
        setNotice("Разрешите уведомления в настройках браузера.");
        return;
      }

      const keyResponse = await fetch(`${API}/api/push/public-key`);
      if (!keyResponse.ok) throw new Error("Не удалось получить настройки push уведомлений.");
      const { public_key: publicKey } = await keyResponse.json() as { public_key: string };
      if (!publicKey) {
        setNotice("Push уведомления не настроены на сервере.");
        return;
      }

      await navigator.serviceWorker.register("/sw.js", { updateViaCache: "none" });
      const registration = await navigator.serviceWorker.ready;
      let subscription = await registration.pushManager.getSubscription();
      if (!subscription) {
        subscription = await registration.pushManager.subscribe({
          userVisibleOnly: true,
          applicationServerKey: urlBase64ToUint8Array(publicKey),
        });
      }

      const response = await request("/api/push/subscriptions", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(subscription.toJSON()),
      });
      if (!response.ok) throw new Error("Не удалось сохранить подписку на push уведомления.");
      setPushEnabled(true);
      setNotice("Push уведомления включены.");
    } catch (error) {
      console.error("Push subscription failed", error);
      setNotice("Не удалось включить push уведомления. Проверьте разрешение браузера и повторите попытку.");
    } finally {
      setBusy(false);
    }
  }
  async function saveProfile(event: FormEvent) { event.preventDefault(); setBusy(true); const response = await request("/api/worker-portal/me", { method: "PATCH", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ ...profile, password: profile.password || null, avatar_url: profile.avatar_url || null }) }); setBusy(false); if (response.ok) { setNotice("Настройки профиля сохранены."); setProfile((value) => ({ ...value, password: "" })); setSettingsOpen(false); await loadDashboard(); } else setNotice("Не удалось сохранить настройки профиля."); }
  async function uploadAvatar(file?: File) { if (!file) return; const form = new FormData(); form.set("file", file); const response = await request("/api/uploads", { method: "POST", body: form }); if (!response.ok) { setNotice("Не удалось загрузить фото."); return; } const result = await response.json() as { url: string }; setProfile((value) => ({ ...value, avatar_url: result.url })); }
  function logout() { localStorage.removeItem(TOKEN_KEY); setToken(""); setData(null); setMode("login"); }
  const date = (value: string) => new Date(value).toLocaleString("ru-RU", { dateStyle: "medium", timeStyle: "short" });

  if (mode === "register" || mode === "login") return <main className="portal-auth"><a className="portal-brand" href="/"><span>Ц</span><strong>Цифровой улей</strong><small>РАБОЧИЙ ПОРТАЛ</small></a><section className="portal-auth-content"><p className="portal-kicker">КАБИНЕТ РАБОТНИКА</p><h1>{mode === "register" ? "Создать аккаунт" : "С возвращением"}</h1><p className="portal-lead">{mode === "register" ? "Зарегистрируйтесь, получите код подключения и передайте его владельцу пасеки." : "Войдите, чтобы посмотреть, подключена ли ваша учётная запись к пасеке."}</p>{notice && <p className="portal-notice" role="alert">{notice}</p>}<form className="portal-form" onSubmit={mode === "register" ? register : signIn}>{mode === "register" && <label>ФИО<input required minLength={3} maxLength={120} value={fullName} onChange={(event) => setFullName(event.target.value)} autoComplete="name" /></label>}<label>Логин<input required minLength={3} maxLength={80} pattern="[a-zA-Z0-9._-]+" value={login} onChange={(event) => setLogin(event.target.value)} autoComplete="username" /></label><label>Пароль<input required minLength={8} maxLength={128} type="password" value={password} onChange={(event) => setPassword(event.target.value)} autoComplete={mode === "register" ? "new-password" : "current-password"} /></label><button className="portal-primary" disabled={busy}>{busy ? "Подождите…" : mode === "register" ? "Зарегистрироваться" : "Войти"}</button></form><button className="portal-mode" type="button" onClick={() => { setMode(mode === "register" ? "login" : "register"); setNotice(""); }}>{mode === "register" ? "Уже зарегистрированы? Войти" : "Нет аккаунта? Зарегистрироваться"}</button></section></main>;

  if (mode === "code") return <main className="portal-auth"><a className="portal-brand" href="/"><span>Ц</span><strong>Цифровой улей</strong><small>РАБОЧИЙ ПОРТАЛ</small></a><section className="portal-auth-content portal-code-content"><p className="portal-kicker">ПОДКЛЮЧЕНИЕ К ПАСЕКЕ</p><h1>{inviteCode ? "Ваш код подключения" : "Проверяем подключение"}</h1><p className="portal-lead">{inviteCode ? "Передайте его владельцу пасеки. После подключения задачи и показатели появятся в этом кабинете." : "Проверяем, подключил ли вас владелец к пасеке."}</p>{inviteCode && <div className="invite-code-box"><span>{inviteCode}</span><button type="button" onClick={() => void copyCode()} aria-label="Скопировать код" title="Скопировать код">{copied ? <Check size={19} /> : <Copy size={19} />}</button></div>}{notice && <p className="portal-notice" role="status">{notice}</p>}{token && <button className="portal-primary portal-check" type="button" disabled={busy} onClick={async () => { setBusy(true); await loadDashboard(); setBusy(false); }}>{busy ? "Проверяем…" : "Проверить подключение"}</button>}<button className="portal-mode" type="button" onClick={() => { logout(); setNotice(""); }}>Выйти из аккаунта</button></section></main>;

  if (!data) return <main className="portal-loading">Загружаем кабинет…</main>;
  return <main className="portal-dashboard"><header className="portal-topbar"><a className="portal-brand" href="/"><span>Ц</span><strong>Цифровой улей</strong><small>РАБОЧИЙ ПОРТАЛ</small></a><div className="portal-user"><span className="portal-user-avatar">{profile.avatar_url ? <img src={avatarUrl(profile.avatar_url)} alt="" /> : <UserRound size={18} />}</span><span>{data.worker.full_name}</span><button type="button" aria-label="Настройки профиля" onClick={() => setSettingsOpen(true)}><Settings size={18} /></button><button type="button" onClick={logout}>Выйти</button></div></header><div className="portal-main"><header className="portal-heading"><div><p className="portal-kicker">{data.apiary?.name} · {data.apiary?.region}</p><h1>Рабочий день</h1><p>{data.worker.position}</p></div><button type="button" className="portal-secondary" onClick={() => void enablePush()}><Bell size={16} />{pushEnabled ? "Уведомления включены" : "Включить уведомления"}</button></header>{notice && <p className="portal-notice" role="status">{notice}</p>}
    <section className="portal-summary"><article><ClipboardCheck /><strong>{data.tasks.filter((task) => !task.done).length}</strong><span>задач осталось</span></article><article><AlertTriangle /><strong>{data.alerts.length}</strong><span>активных тревог</span></article><article><Wallet /><strong>{data.payments.filter((payment) => payment.status === "created").reduce((sum, item) => sum + item.amount, 0).toLocaleString("ru-RU")} ₽</strong><span>ожидает выплаты</span></article></section>
    <section className="portal-grid"><article className="portal-panel"><header><div><p className="portal-kicker">МОЯ РАБОТА</p><h2>Назначенные задачи</h2></div></header>{data.tasks.length ? data.tasks.map((task) => <div className="portal-task" key={task.id}><ClipboardCheck size={19} /><div><strong>{task.title}</strong><span>Улей № {data.hives.find((hive) => hive.id === task.hive_id)?.number || task.hive_id} · до {date(task.due_at)}</span>{task.description && <small>{task.description}</small>}{task.photo_report_url && <a className="portal-report-link" href={avatarUrl(task.photo_report_url)} target="_blank" rel="noreferrer"><img src={avatarUrl(task.photo_report_url)} alt="Фотоотчёт по заданию" />Открыть фотоотчёт</a>}</div>{task.status === "new" && <button className="portal-secondary" onClick={() => void updateTask(task, "in_progress")}>В работу</button>}{task.status === "in_progress" && <div className="portal-report-actions"><label className="portal-report-upload">Фотоотчёт<input type="file" accept="image/jpeg,image/png,image/webp" onChange={(event) => void completeTaskWithPhoto(task, event.target.files?.[0])} /></label><button className="portal-secondary portal-small" onClick={() => void updateTask(task, "done")}>Без фото</button></div>}{task.done && <CheckCircle2 className="portal-done" />}</div>) : <p className="portal-empty">Задач пока нет.</p>}</article><article className="portal-panel"><header><div><p className="portal-kicker">ОРИЕНТИРЫ</p><h2>Схема пасеки</h2></div><Map /></header><div className="portal-map">{data.hives.map((hive) => <span key={hive.id} style={{ left: `${Math.max(5, Math.min(92, hive.scheme_x * 100))}%`, top: `${Math.max(8, Math.min(86, hive.scheme_y * 100))}%` }} title={`Улей № ${hive.number}`}>{hive.number}</span>)}</div></article></section>
    <section className="portal-panel portal-monitor"><header><div><p className="portal-kicker">МОНИТОРИНГ</p><h2>Последние показатели ульев</h2></div></header><div className="portal-reading-grid">{data.readings.map((reading) => <article key={reading.hive_id}><strong>Улей № {reading.number}</strong><span>{reading.temp_in.toFixed(1)} °C · {reading.humidity.toFixed(0)}% · {reading.weight_kg.toFixed(1)} кг</span><small>{reading.lid_open ? "Крышка открыта" : `CO₂ ${reading.co2_ppm.toFixed(0)} ppm`} · {date(reading.ts)}</small></article>)}</div>{data.alerts.length > 0 && <div className="portal-alerts">{data.alerts.map((alert) => <p key={alert.id}><AlertTriangle size={15} />Улей № {data.hives.find((hive) => hive.id === alert.hive_id)?.number || alert.hive_id}: {alert.message}</p>)}</div>}</section>
    <section className="portal-panel"><header><div><p className="portal-kicker">УЧЁТ РАБОТЫ</p><h2>Смены и выплаты</h2></div></header><div className="portal-payments">{data.shifts.map((shift) => <div key={`shift-${shift.id}`}><span>{date(shift.worked_at)}{shift.ended_at ? ` — ${new Date(shift.ended_at).toLocaleTimeString("ru-RU", { hour: "2-digit", minute: "2-digit" })}` : ""}</span><strong>{shift.status === "open" ? "Смена идёт" : shift.status === "closed" ? "Смена закрыта" : "Смена оплачена"}</strong><b>{shift.amount.toLocaleString("ru-RU")} ₽</b></div>)}{data.payments.map((payment) => <div key={`payment-${payment.id}`}><span>{date(payment.created_at)} · {payment.note || "Выплата"}</span><strong>{payment.status === "paid" ? "Выплачено" : "Ожидает выплаты"}</strong><b>{payment.amount.toLocaleString("ru-RU")} ₽</b></div>)}{!data.shifts.length && !data.payments.length && <p className="portal-empty">Смен и выплат пока нет.</p>}</div></section></div>{settingsOpen && <div className="portal-modal-backdrop" role="presentation" onMouseDown={(event) => { if (event.target === event.currentTarget) setSettingsOpen(false); }}><section className="portal-settings" role="dialog" aria-modal="true" aria-labelledby="settings-title"><header><h2 id="settings-title">Настройки профиля</h2><button type="button" aria-label="Закрыть" onClick={() => setSettingsOpen(false)}><X size={18} /></button></header><form className="portal-form" onSubmit={saveProfile}><div className="portal-settings-avatar">{profile.avatar_url ? <img src={avatarUrl(profile.avatar_url)} alt="Фото профиля" /> : <UserRound />}</div><label>Фото профиля<input type="file" accept="image/jpeg,image/png,image/webp" onChange={(event) => void uploadAvatar(event.target.files?.[0])} /></label><label>ФИО<input required minLength={3} maxLength={120} value={profile.full_name} onChange={(event) => setProfile({ ...profile, full_name: event.target.value })} /></label><label>Логин<input required minLength={3} maxLength={80} value={profile.login} onChange={(event) => setProfile({ ...profile, login: event.target.value })} /></label><label>Новый пароль<input type="password" minLength={8} maxLength={128} value={profile.password} onChange={(event) => setProfile({ ...profile, password: event.target.value })} autoComplete="new-password" /></label><button className="portal-primary" disabled={busy}>{busy ? "Сохраняем…" : "Сохранить"}</button></form></section></div>}</main>;
}
