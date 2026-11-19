"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useState } from "react";
import { UserRound } from "lucide-react";
import { useAuth } from "@/components/auth-provider";
import { useApiaries } from "@/components/apiary-provider";

const API = (process.env.NEXT_PUBLIC_API_BASE_URL || "http://127.0.0.1:8000").replace(/\/$/, "");
const WORKER_PORTAL = process.env.NEXT_PUBLIC_WORKER_PORTAL_URL || "http://localhost:3002";
const LOCAL_DEMO = process.env.NODE_ENV === "development";
const avatarUrl = (url: string) => url.startsWith("http") ? url : `${API}${url.startsWith("/") ? "" : "/"}${url}`;
const navigation = [
  { label: "Мониторинг", href: "/", icon: "◉" },
  { label: "Аналитика", href: "/analytics", icon: "⌁" },
  { label: "Тревоги", href: "/alerts", icon: "△" },
  { label: "Задачи", href: "/tasks", icon: "▤" },
  { label: "Журнал", href: "/journal", icon: "≡" },
  { label: "Схема пасеки", href: "/apiary", icon: "⌗" },
  { label: "Внешние риски", href: "/risks", icon: "◇" },
  { label: "Объявления", href: "/rentals", icon: "⌂" },
  { label: "Арендованная пасека", href: "/rented-apiaries", icon: "▣" },
  { label: "Работники", href: "/workers", icon: "♙" },
];
const workerNavigation = [
  { label: "Мой кабинет", href: WORKER_PORTAL, icon: "◉" },
  { label: "Задачи", href: WORKER_PORTAL, icon: "▤" },
  { label: "Схема пасеки", href: WORKER_PORTAL, icon: "⌗" },
];
const services: { label: string; href: string }[] = [
  { label: "Твой улей", href: "/rentals" },
  { label: "Этикетки", href: "/label" },
  { label: "ВСД Меркурий", href: "/mercury" },
];
type AlertItem = { id: number; hive_id: number; ts: string; message: string; resolved: boolean };

export function Sidebar() {
  const { user, loading, request, token } = useAuth();
  const { apiaries: activeApiaries, selectedId, select } = useApiaries();
  const pathname = usePathname();
  const [alerts, setAlerts] = useState<AlertItem[]>([]);
  const [readIds, setReadIds] = useState<number[]>([]);
  const [apiaries, setApiaries] = useState<{ id: number; name: string; region: string }[]>([]);
  const [apiaryId, setApiaryId] = useState("");
  const [loadError, setLoadError] = useState(false);
  const [open, setOpen] = useState(false);
  const [filter, setFilter] = useState<"unread" | "read" | "all">("unread");
  const [hive, setHive] = useState("all");
  const [date, setDate] = useState("");
  const [globalSearchOpen, setGlobalSearchOpen] = useState(false);
  const [searchText, setSearchText] = useState("");
  const [adminCount, setAdminCount] = useState(0);
  const [messageCount, setMessageCount] = useState(0);
  const [accountNotifications, setAccountNotifications] = useState<{ id: number; title: string; body: string; href: string; read_at?: string | null; created_at: string }[]>([]);
  const markNotificationRead = (item: { id: number; read_at?: string | null }) => { if (item.read_at) return; setAccountNotifications((current) => current.map((row) => row.id === item.id ? { ...row, read_at: new Date().toISOString() } : row)); setMessageCount((count) => Math.max(0, count - 1)); void request(`/api/notifications/${item.id}`, { method: "PATCH", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ read: true }) }); };

  useEffect(() => {
    if (!open || !user) return;
    const root = document.querySelector(".notification-list");
    if (!root) return;
    const observer = new IntersectionObserver((entries) => {
      for (const entry of entries) {
        if (!entry.isIntersecting || entry.intersectionRatio < 0.6) continue;
        const element = entry.target as HTMLElement;
        const id = Number(element.dataset.notificationId ?? element.dataset.alertId);
        if (element.dataset.notificationId) {
          const item = accountNotifications.find((row) => row.id === id);
          if (item) markNotificationRead(item);
        } else if (!readIds.includes(id)) {
          const next = [...readIds, id];
          setReadIds(next);
          localStorage.setItem("digital-hive-read-alerts", JSON.stringify(next));
        }
      }
    }, { root, threshold: 0.6 });
    root.querySelectorAll("[data-notification-id], [data-alert-id]").forEach((node) => observer.observe(node));
    return () => observer.disconnect();
  }, [open, user, accountNotifications, readIds]);

  useEffect(() => {
    let cancelled = false;
    Promise.all([
      fetch(`${API}/api/alerts`, { cache: "no-store", headers: LOCAL_DEMO ? { "X-Demo-Seed": "true" } : undefined }).then((response) => { if (!response.ok) throw new Error(); return response.json() as Promise<AlertItem[]>; }),
      fetch(`${API}/api/apiaries`, { cache: "no-store", headers: LOCAL_DEMO ? { "X-Demo-Seed": "true" } : undefined }).then((response) => { if (!response.ok) throw new Error(); return response.json() as Promise<{ id: number; name: string; region: string }[]>; }),
    ]).then(([alertItems, apiaryItems]) => {
      if (cancelled) return;
      setAlerts(alertItems); setApiaries(apiaryItems);
      setApiaryId((current) => apiaryItems.some((item) => String(item.id) === current) ? current : String(apiaryItems[0]?.id ?? ""));
      try { setReadIds(JSON.parse(localStorage.getItem("digital-hive-read-alerts") || "[]") as number[]); } catch { setReadIds([]); }
      setLoadError(false);
    }).catch(() => { if (!cancelled) setLoadError(true); });
    return () => { cancelled = true; };
  }, []);

  useEffect(() => {
    if (user?.role !== "admin") { setAdminCount(0); return; }
    let cancelled = false;
    Promise.all([
      fetch(`${API}/api/admin/listings?status=pending`, { credentials: "include", cache: "no-store" }).then((res) => res.ok ? res.json() as Promise<unknown[]> : []),
      fetch(`${API}/api/admin/reports?status=open`, { credentials: "include", cache: "no-store" }).then((res) => res.ok ? res.json() as Promise<unknown[]> : []),
    ]).then(([listings, reports]) => { if (!cancelled) setAdminCount(listings.length + reports.length); }).catch(() => { if (!cancelled) setAdminCount(0); });
    return () => { cancelled = true; };
  }, [user?.role]);

  useEffect(() => {
    if (!user) { setMessageCount(0); return; }
    let cancelled = false;
    const load = () => request("/api/notifications").then((res) => res.ok ? res.json() as Promise<{ unread_count: number; items: typeof accountNotifications }> : null).then((value) => { if (!cancelled && value) { setMessageCount(value.unread_count); setAccountNotifications(value.items); } }).catch(() => undefined);
    void load();
    const timer = window.setInterval(() => void load(), 15000);
    return () => { cancelled = true; window.clearInterval(timer); };
  }, [request, user]);

  useEffect(() => {
    if (!user || !token) return;
    let socket: WebSocket | null = null;
    let timer: number | undefined;
    let closed = false;
    const connect = () => {
      socket = new WebSocket(`${API.replace(/^http/, "ws")}/api/messages/ws?token=${encodeURIComponent(token)}`);
      socket.onmessage = (event) => {
        try {
          const payload = JSON.parse(event.data) as { type?: string; notification?: { id: number; title: string; body: string; href: string; created_at: string } };
          if (payload.type === "notification" && payload.notification) {
            setAccountNotifications((items) => [payload.notification!, ...items.filter((item) => item.id !== payload.notification!.id)].slice(0, 100));
            setMessageCount((count) => count + 1);
          }
        } catch { /* ignore malformed event */ }
      };
      socket.onclose = () => { if (!closed) timer = window.setTimeout(connect, 2500); };
      socket.onerror = () => socket?.close();
    };
    connect();
    return () => { closed = true; if (timer) window.clearTimeout(timer); socket?.close(); };
  }, [token, user]);


  const visibleAlerts = alerts.filter((item) =>
    (filter === "all" || (filter === "read") === readIds.includes(item.id)) &&
    apiaries.some((apiary) => apiary.id === Number(apiaryId)) &&
    (hive === "all" || String(item.hive_id) === hive) &&
    (!date || item.ts.slice(0, 10) === date),
  );

  return (
    <>
      <aside className="sidebar">
        <Link className="brand" href="/" aria-label="Цифровой улей — мониторинг">
          <span className="brand-icon" aria-hidden="true">⌬</span>
          <span className="brand-name">Цифровой<span> улей</span></span>
        </Link>
        {user ? <Link className={`sidebar-account-link${pathname === "/profile" ? " sidebar-account-link-active" : ""}`} href="/profile" aria-label="Мой профиль">
          <span className="account-link-avatar">{user.avatar_url ? <img src={avatarUrl(user.avatar_url)} alt="" /> : <span className="account-avatar">{(user.name || user.email).slice(0, 1).toLocaleUpperCase("ru-RU")}</span>}</span>
          <span className="sidebar-account-copy"><strong>Мой профиль</strong><span>{user.name || user.email}</span></span>
          <UserRound className="sidebar-account-icon" size={17} aria-hidden="true" />
        </Link> : <Link className="sidebar-account-link sidebar-account-login" href="/login"><span className="account-link-avatar"><UserRound size={18} aria-hidden="true" /></span><strong>Войти</strong></Link>}
        <button className="sidebar-utility" type="button" aria-expanded={open} onClick={() => setOpen((value) => !value)}>
          <span aria-hidden="true">♧</span> Уведомления <span className="unread-count">{alerts.filter((item) => !readIds.includes(item.id)).length + messageCount}</span>
        </button>
        {open && <div className="notification-backdrop" role="presentation" onMouseDown={(event) => { if (event.target === event.currentTarget) setOpen(false); }}><section className="notification-popover" role="dialog" aria-modal="true" aria-label="Уведомления">
          <div className="notification-heading"><strong>Уведомления</strong><button type="button" aria-label="Закрыть уведомления" onClick={() => setOpen(false)}>×</button></div>
          <div className="notification-tabs" role="group" aria-label="Статус уведомлений">
            {([["unread", "Не прочитанные"], ["read", "Прочитанные"], ["all", "Все"]] as const).map(([key, label]) => <button key={key} type="button" className={filter === key ? "notification-tab-active" : ""} aria-pressed={filter === key} onClick={() => setFilter(key)}>{label}</button>)}
          </div>
          <div className="notification-filters">
            <label>Улей<select value={hive} onChange={(event) => setHive(event.target.value)}><option value="all">Все ульи</option>{Array.from(new Set(alerts.map((item) => item.hive_id))).map((id) => <option key={id} value={id}>Улей № {id}</option>)}</select></label>
            <label>Дата<input type="date" value={date} onChange={(event) => setDate(event.target.value)} /></label>
          </div>
          <div className="notification-list">{user && accountNotifications.filter((item) => filter === "all" || (filter === "read") === Boolean(item.read_at)).map((item) => <Link key={`account-${item.id}`} data-notification-id={item.id} href={item.href} className={item.read_at ? "notification-read" : "notification-unread"} onMouseEnter={() => markNotificationRead(item)} onFocus={() => markNotificationRead(item)} onClick={() => { markNotificationRead(item); setOpen(false); }}><strong>{item.title}</strong><span>{item.body}</span><time>{new Intl.DateTimeFormat("ru-RU", { dateStyle: "short", timeStyle: "short" }).format(new Date(item.created_at))}</time></Link>)}{loadError ? <p role="status">Не удалось загрузить уведомления.</p> : visibleAlerts.length ? visibleAlerts.map((item) => <Link key={item.id} data-alert-id={item.id} href={`/alerts?hive_id=${item.hive_id}&resolved=${item.resolved}`} onMouseEnter={() => { const next = Array.from(new Set([...readIds, item.id])); setReadIds(next); localStorage.setItem("digital-hive-read-alerts", JSON.stringify(next)); }} onFocus={() => { const next = Array.from(new Set([...readIds, item.id])); setReadIds(next); localStorage.setItem("digital-hive-read-alerts", JSON.stringify(next)); }} onClick={() => { const next = Array.from(new Set([...readIds, item.id])); setReadIds(next); localStorage.setItem("digital-hive-read-alerts", JSON.stringify(next)); setOpen(false); }}><strong>Улей № {item.hive_id}</strong><span>{item.message}</span><time>{new Intl.DateTimeFormat("ru-RU", { dateStyle: "short", timeStyle: "short" }).format(new Date(item.ts))}</time></Link>) : !accountNotifications.length && !visibleAlerts.length && <p>Уведомлений нет</p>}</div>
        </section></div>}
        <button className="sidebar-utility" type="button" aria-expanded={globalSearchOpen} onClick={() => setGlobalSearchOpen((value) => !value)}><span aria-hidden="true">⌕</span> Поиск</button>
        {globalSearchOpen && <div className="global-search"><label>Поиск по страницам<input autoFocus type="search" value={searchText} onChange={(event) => setSearchText(event.target.value)} placeholder="Раздел или сервис" /></label><div>{[...navigation.map(({ label, href }) => ({ label, href })), ...services].filter((item) => !searchText || item.label.toLocaleLowerCase("ru-RU").includes(searchText.toLocaleLowerCase("ru-RU"))).map((item) => <Link key={item.href} href={item.href} onClick={() => setGlobalSearchOpen(false)}>{item.label}</Link>)}</div></div>}
        <label className="apiary-select">ПАСЕКА<select value={selectedId ?? ""} onChange={(event) => select(Number(event.target.value))} disabled={!activeApiaries.length}><option value="">Нет пасек</option>{activeApiaries.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}</select><Link href="/apiaries">Управление пасеками</Link></label>
        <div className="nav-caption">ПАСЕКА</div>
        {user && <Link className={`nav-link${pathname.startsWith("/messages") ? " nav-link-active" : ""}`} href="/messages" aria-current={pathname.startsWith("/messages") ? "page" : undefined} title="Сообщения"><span className="nav-icon" aria-hidden="true">✉</span><span>Сообщения</span>{messageCount > 0 && <span className="unread-count">{messageCount}</span>}</Link>}
        <nav className="navigation" aria-label="Основная навигация">
          {(user?.role === "worker" ? workerNavigation : navigation).map((item) => {
            const itemPath = item.href.split("#")[0];
            const active = pathname === itemPath || (itemPath !== "/" && pathname.startsWith(`${itemPath}/`));
            return <Link className={`nav-link${active ? " nav-link-active" : ""}`} href={item.href} key={item.href} aria-current={active ? "page" : undefined} title={item.label}><span className="nav-icon" aria-hidden="true">{item.icon}</span><span>{item.label}</span></Link>;
          })}
          {user?.role === "admin" && <Link className={`nav-link${pathname === "/admin" || pathname.startsWith("/admin/") ? " nav-link-active" : ""}`} href="/admin" aria-current={pathname === "/admin" ? "page" : undefined} title="Админ-панель"><span className="nav-icon" aria-hidden="true">⚙</span><span>Админ-панель</span>{adminCount > 0 && <span className="unread-count">{adminCount}</span>}</Link>}
        </nav>
        {!user && <a className="worker-login-link" href={WORKER_PORTAL}>Вход работника</a>}
        <Link className="new-entry-button" href="/journal"><span aria-hidden="true">+</span> Новая запись</Link>
        <div className="sidebar-footer"><span className="footer-dot" /><span>Платформа готова</span></div>
      </aside>
      <header className="service-header" aria-label="Сервисы">
      </header>
    </>
  );
}
