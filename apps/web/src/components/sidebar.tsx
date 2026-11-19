"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useState } from "react";
import { useAuth } from "@/components/auth-provider";
import { useApiaries } from "@/components/apiary-provider";

const API = (process.env.NEXT_PUBLIC_API_BASE_URL || "http://127.0.0.1:8000").replace(/\/$/, "");
const LOCAL_DEMO = process.env.NODE_ENV === "development";
const navigation = [
  { label: "Мониторинг", href: "/", icon: "◉" },
  { label: "Аналитика", href: "/analytics", icon: "⌁" },
  { label: "Тревоги", href: "/alerts", icon: "△" },
  { label: "Задачи", href: "/tasks", icon: "▤" },
  { label: "Журнал", href: "/journal", icon: "≡" },
  { label: "Схема пасеки", href: "/apiary", icon: "⌗" },
  { label: "Внешние риски", href: "/risks", icon: "◇" },
  { label: "Объявления", href: "/rentals", icon: "⌂" },
  { label: "Мои аренды", href: "/rentals#renter-cabinet", icon: "▣" },
];
const services: { label: string; href: string }[] = [
  { label: "Твой улей", href: "/rentals" },
  { label: "Этикетки", href: "/label" },
  { label: "ВСД Меркурий", href: "/mercury" },
];
type AlertItem = { id: number; hive_id: number; ts: string; message: string; resolved: boolean };

export function Sidebar() {
  const { user, loading } = useAuth();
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
        <button className="sidebar-utility" type="button" aria-expanded={open} onClick={() => setOpen((value) => !value)}>
          <span aria-hidden="true">♧</span> Уведомления <span className="unread-count">{alerts.filter((item) => !readIds.includes(item.id)).length}</span>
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
          <div className="notification-list">{loadError ? <p role="status">Не удалось загрузить уведомления.</p> : visibleAlerts.length ? visibleAlerts.map((item) => <Link key={item.id} href={`/alerts?hive_id=${item.hive_id}&resolved=${item.resolved}`} onClick={() => { const next = Array.from(new Set([...readIds, item.id])); setReadIds(next); localStorage.setItem("digital-hive-read-alerts", JSON.stringify(next)); setOpen(false); }}><strong>Улей № {item.hive_id}</strong><span>{item.message}</span><time>{new Intl.DateTimeFormat("ru-RU", { dateStyle: "short", timeStyle: "short" }).format(new Date(item.ts))}</time></Link>) : <p>Уведомлений нет</p>}</div>
        </section></div>}
        <button className="sidebar-utility" type="button" aria-expanded={globalSearchOpen} onClick={() => setGlobalSearchOpen((value) => !value)}><span aria-hidden="true">⌕</span> Поиск</button>
        {globalSearchOpen && <div className="global-search"><label>Поиск по страницам<input autoFocus type="search" value={searchText} onChange={(event) => setSearchText(event.target.value)} placeholder="Раздел или сервис" /></label><div>{[...navigation.map(({ label, href }) => ({ label, href })), ...services].filter((item) => !searchText || item.label.toLocaleLowerCase("ru-RU").includes(searchText.toLocaleLowerCase("ru-RU"))).map((item) => <Link key={item.href} href={item.href} onClick={() => setGlobalSearchOpen(false)}>{item.label}</Link>)}</div></div>}
        <label className="apiary-select">ПАСЕКА<select value={selectedId ?? ""} onChange={(event) => select(Number(event.target.value))} disabled={!activeApiaries.length}><option value="">Нет пасек</option>{activeApiaries.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}</select><Link href="/apiaries">Управление пасеками</Link></label>
        <div className="nav-caption">ПАСЕКА</div>
        <nav className="navigation" aria-label="Основная навигация">
          {navigation.map((item) => {
            const itemPath = item.href.split("#")[0];
            const active = pathname === itemPath || (itemPath !== "/" && pathname.startsWith(`${itemPath}/`));
            return <Link className={`nav-link${active ? " nav-link-active" : ""}`} href={item.href} key={item.href} aria-current={active ? "page" : undefined} title={item.label}><span className="nav-icon" aria-hidden="true">{item.icon}</span><span>{item.label}</span></Link>;
          })}
          {user?.role === "admin" && <Link className={`nav-link${pathname === "/admin" || pathname.startsWith("/admin/") ? " nav-link-active" : ""}`} href="/admin" aria-current={pathname === "/admin" ? "page" : undefined} title="Админ-панель"><span className="nav-icon" aria-hidden="true">⚙</span><span>Админ-панель</span>{adminCount > 0 && <span className="unread-count">{adminCount}</span>}</Link>}
        </nav>
        <Link className="new-entry-button" href="/journal"><span aria-hidden="true">+</span> Новая запись</Link>
        <Link className="account-link" href={user ? "/profile" : "/login"} aria-label={user ? "Профиль" : "Войти"}>{user?.avatar_url ? <img src={user.avatar_url} alt="" /> : <span className="account-avatar">{user ? (user.name || user.email).slice(0, 1).toUpperCase() : "↗"}</span>}<span>{loading ? "Аккаунт…" : user?.name || user?.email || "Войти"}</span></Link>
        <div className="sidebar-footer"><span className="footer-dot" /><span>Платформа готова</span></div>
      </aside>
      <header className="service-header" aria-label="Сервисы">
      </header>
    </>
  );
}
