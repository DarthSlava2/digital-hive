"use client";

import { useCallback, useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { useAuth } from "@/components/auth-provider";

type Listing = { id: number; title: string; description?: string; status?: string; moderation_status?: string; moderation_comment?: string | null; owner?: { full_name?: string }; owner_name?: string; created_at?: string };
type Application = { id: number; listing_id?: number; listing_title?: string; renter_name?: string; renter_email?: string; status: string; created_at?: string };
type Report = { id: number; reason: string; description: string; status: string; target_user_id?: number; listing_id?: number | null; reporter?: { full_name?: string }; admin_note?: string | null };
type AdminUser = { id: number; email: string; full_name?: string; name?: string; role: string; is_blocked?: boolean; block_reason?: string | null; created_at?: string };
type Tab = "listings" | "applications" | "reports" | "users";
type Data = { listings: Listing[]; applications: Application[]; reports: Report[]; users: AdminUser[] };

const emptyData: Data = { listings: [], applications: [], reports: [], users: [] };
const tabs: { id: Tab; label: string }[] = [
  { id: "listings", label: "Объявления" },
  { id: "applications", label: "Заявки" },
  { id: "reports", label: "Жалобы" },
  { id: "users", label: "Пользователи" },
];

export default function AdminPage() {
  const { user, loading: authLoading, request } = useAuth();
  const router = useRouter();
  const [data, setData] = useState<Data>(emptyData);
  const [tab, setTab] = useState<Tab>("listings");
  const [loading, setLoading] = useState(true);
  const [busyId, setBusyId] = useState<number | null>(null);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  useEffect(() => {
    if (!authLoading && user?.role !== "admin") router.replace(user ? "/" : "/login");
  }, [authLoading, user, router]);

  const load = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const [listings, applications, reports, users] = await Promise.all([
        request("/api/admin/listings"), request("/api/admin/applications"),
        request("/api/admin/reports"), request("/api/admin/users"),
      ]);
      const responses = [listings, applications, reports, users];
      if (responses.some((response) => !response.ok)) throw new Error("Не удалось загрузить данные админ-панели. Проверьте доступ и повторите попытку.");
      const [listingRows, applicationRows, reportRows, userRows] = await Promise.all(responses.map((response) => response.json() as Promise<unknown>));
      setData({ listings: listingRows as Listing[], applications: applicationRows as Application[], reports: reportRows as Report[], users: userRows as AdminUser[] });
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Ошибка загрузки данных.");
    } finally {
      setLoading(false);
    }
  }, [request]);

  useEffect(() => { if (user?.role === "admin") void load(); }, [user?.role, load]);

  async function moderate(path: string, body: Record<string, unknown>, success: string, id: number) {
    setBusyId(id);
    setError("");
    setNotice("");
    try {
      const response = await request(path, { method: "PATCH", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
      if (!response.ok) throw new Error("Не удалось выполнить действие. Обновите данные и попробуйте снова.");
      setNotice(success);
      await load();
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Ошибка модерации.");
    } finally {
      setBusyId(null);
    }
  }

  if (authLoading || user?.role !== "admin") return <div className="workspace"><p role="status">Проверяем права доступа…</p></div>;

  const pending = data.listings.filter((item) => (item.status ?? item.moderation_status) === "pending").length;
  const openReports = data.reports.filter((item) => item.status === "open").length;
  const newApplications = data.applications.filter((item) => item.status === "new").length;

  return <div className="workspace admin-workspace">
    <header className="analytics-heading admin-heading"><div><p className="eyebrow">УПРАВЛЕНИЕ ПЛАТФОРМОЙ</p><h1>Админ-панель</h1></div><button className="secondary-button" type="button" onClick={() => void load()} disabled={loading}>Обновить</button></header>
    {error && <div className="notice notice-error" role="alert"><span>{error}</span><button type="button" onClick={() => void load()}>Повторить</button></div>}
    {notice && <p className="notice admin-success" role="status">{notice}</p>}
    <section className="admin-kpis" aria-label="Ключевые показатели">
      <article><span>На модерации</span><strong>{loading ? "—" : pending}</strong></article>
      <article><span>Новые заявки</span><strong>{loading ? "—" : newApplications}</strong></article>
      <article><span>Открытые жалобы</span><strong>{loading ? "—" : openReports}</strong></article>
      <article><span>Пользователи</span><strong>{loading ? "—" : data.users.length}</strong></article>
    </section>
    <div className="admin-tabs" role="tablist" aria-label="Разделы админ-панели">
      {tabs.map((item) => <button type="button" role="tab" aria-selected={tab === item.id} className={tab === item.id ? "admin-tab-active" : ""} key={item.id} onClick={() => setTab(item.id)}>{item.label}{item.id === "listings" && pending > 0 && <span>{pending}</span>}{item.id === "reports" && openReports > 0 && <span>{openReports}</span>}</button>)}
    </div>
    <section className="admin-table" aria-live="polite">
      {loading ? <p className="admin-empty">Загружаем данные…</p> : error ? <p className="admin-empty">Данные пока недоступны.</p> : <>
        {tab === "listings" && (data.listings.length ? data.listings.map((item) => <article className="admin-row" key={item.id}><div className="admin-row-main"><strong>{item.title}</strong><span>{item.owner?.full_name ?? item.owner_name ?? "Владелец не указан"} · {item.status ?? item.moderation_status ?? "Статус неизвестен"}</span>{item.description && <p>{item.description}</p>}</div><div className="admin-actions"><button className="primary-button" disabled={busyId === item.id} onClick={() => void moderate(`/api/admin/listings/${item.id}`, { status: "approved" }, "Объявление опубликовано.", item.id)}>Одобрить</button><button className="secondary-button" disabled={busyId === item.id} onClick={() => void moderate(`/api/admin/listings/${item.id}`, { status: "rejected", moderation_comment: "Отклонено модератором" }, "Объявление отклонено.", item.id)}>Отклонить</button></div></article>) : <p className="admin-empty">Объявлений нет.</p>)}
        {tab === "applications" && (data.applications.length ? data.applications.map((item) => <article className="admin-row" key={item.id}><div className="admin-row-main"><strong>{item.listing_title ?? `Заявка № ${item.id}`}</strong><span>{item.renter_name ?? "Арендатор не указан"}{item.renter_email ? ` · ${item.renter_email}` : ""} · {item.status}</span></div><div className="admin-actions">{item.status === "new" && <button className="secondary-button" disabled={busyId === item.id} onClick={() => void moderate(`/api/admin/applications/${item.id}`, { status: "processed" }, "Заявка отмечена обработанной.", item.id)}>Обработано</button>}</div></article>) : <p className="admin-empty">Заявок пока нет.</p>)}
        {tab === "reports" && (data.reports.length ? data.reports.map((item) => <article className="admin-row" key={item.id}><div className="admin-row-main"><strong>{item.reason} · {item.status}</strong><span>Жалоба № {item.id}{item.target_user_id ? ` · пользователь ${item.target_user_id}` : ""}{item.listing_id ? ` · объявление ${item.listing_id}` : ""}</span><p>{item.description}</p></div><div className="admin-actions">{item.status === "open" && <button className="secondary-button" disabled={busyId === item.id} onClick={() => void moderate(`/api/admin/reports/${item.id}`, { status: "resolved" }, "Жалоба закрыта.", item.id)}>Закрыть жалобу</button>}</div></article>) : <p className="admin-empty">Жалоб нет.</p>)}
        {tab === "users" && (data.users.length ? data.users.map((item) => <article className="admin-row" key={item.id}><div className="admin-row-main"><strong>{item.full_name ?? item.name ?? `Пользователь № ${item.id}`}</strong><span>{item.email} · {item.role}{item.is_blocked ? " · аккаунт заблокирован" : ""}</span>{item.block_reason && <p>{item.block_reason}</p>}</div><div className="admin-actions">{item.role !== "admin" && <button className="secondary-button" disabled={busyId === item.id} onClick={() => void moderate(`/api/admin/users/${item.id}/block`, { is_blocked: !item.is_blocked, block_reason: item.is_blocked ? null : "Блокировка модератором" }, item.is_blocked ? "Аккаунт разблокирован." : "Аккаунт заблокирован.", item.id)}>{item.is_blocked ? "Разблокировать" : "Заблокировать"}</button>}</div></article>) : <p className="admin-empty">Пользователей нет.</p>)}
      </>}
    </section>
  </div>;
}
