"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { useAuth } from "@/components/auth-provider";

type Apiary = { id: number; name: string; region: string };
type Hive = { id: number; number: number };
type Listing = { id: number; apiary_id: number; apiary_name?: string; region?: string; latitude?: number; longitude?: number; hive_id: number; hive_number?: number; title: string; description: string; price_rub: number; status?: "draft" | "pending" | "approved" | "rejected" };
type RentalOrder = { id: number; listing_id: number; status: string; created_at: string; listing: { title: string; apiary_name: string; region: string; hive_number: number; price_rub: number } };

const API_BASE = (process.env.NEXT_PUBLIC_API_BASE_URL || "http://127.0.0.1:8000").replace(/\/$/, "");
const statusLabels: Record<NonNullable<Listing["status"]>, string> = { draft: "Черновик", pending: "На проверке", approved: "Одобрено", rejected: "Отклонено" };
const orderStatusLabels: Record<string, string> = { new: "Новая", paid: "Оплачена", active: "Активна", finished: "Завершена" };

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${API_BASE}${path}`, { cache: "no-store", ...init });
  if (!response.ok) throw new Error(`HTTP ${response.status}`);
  return response.json() as Promise<T>;
}

export default function RentalsPage() {
  const { user, loading: authLoading, request: authRequest } = useAuth();
  const [apiaries, setApiaries] = useState<Apiary[]>([]);
  const [hives, setHives] = useState<Hive[]>([]);
  const [apiaryId, setApiaryId] = useState("");
  const [hiveId, setHiveId] = useState("");
  const [listings, setListings] = useState<Listing[]>([]);
  const [moderation, setModeration] = useState<Listing[]>([]);
  const [moderatorToken, setModeratorToken] = useState("");
  const [title, setTitle] = useState("");
  const [description, setDescription] = useState("");
  const [price, setPrice] = useState("");
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [selectedListing, setSelectedListing] = useState<Listing | null>(null);
  const [renterName, setRenterName] = useState("");
  const [renterEmail, setRenterEmail] = useState("");
  const [emailCode, setEmailCode] = useState("");
  const [orders, setOrders] = useState<RentalOrder[]>([]);
  const [codeRequested, setCodeRequested] = useState(false);
  const [cabinetLoading, setCabinetLoading] = useState(false);

  const loadPublic = useCallback(async () => {
    try { setListings(await request<Listing[]>("/api/rentals/listings")); }
    catch { setError("Не удалось загрузить объявления."); }
    finally { setLoading(false); }
  }, []);

  useEffect(() => {
    let cancelled = false;
    request<Apiary[]>("/api/apiaries").then(async (items) => {
      if (cancelled) return;
      setApiaries(items);
      if (items[0]) {
        setApiaryId(String(items[0].id));
        const nextHives = await request<Hive[]>(`/api/apiaries/${items[0].id}/hives`);
        if (!cancelled) { setHives(nextHives); if (nextHives[0]) setHiveId(String(nextHives[0].id)); }
      }
      await loadPublic();
    }).catch(() => { if (!cancelled) { setError("Не удалось загрузить пасеки."); setLoading(false); } });
    return () => { cancelled = true; };
  }, [loadPublic]);

  async function selectApiary(id: string) {
    setApiaryId(id); setHives([]); setHiveId("");
    try { const items = await request<Hive[]>(`/api/apiaries/${id}/hives`); setHives(items); if (items[0]) setHiveId(String(items[0].id)); }
    catch { setError("Не удалось загрузить ульи выбранной пасеки."); }
  }

  async function createDraft(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault(); setSaving(true); setError(""); setNotice("");
    try {
      const response = await authRequest("/api/rentals/listings", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ apiary_id: Number(apiaryId), hive_id: Number(hiveId), title: title.trim(), description: description.trim(), price_rub: Number(price) }) });
      if (!response.ok) throw new Error(`HTTP ${response.status}`);
      const created = await response.json() as Listing;
      setTitle(""); setDescription(""); setPrice(""); setNotice(`Черновик № ${created.id} создан. Для отправки на модерацию используйте доверенный клиент API.`);
    } catch { setError("Не удалось создать черновик. Проверьте пасеку, улей и цену."); }
    finally { setSaving(false); }
  }

  async function loadModeration() {
    setError("");
    try { setModeration(await request<Listing[]>("/api/rentals/listings?status=pending", { headers: { "X-Moderator-Token": moderatorToken } })); }
    catch { setError("Нет доступа к очереди модерации: проверьте токен и настройки API."); }
  }

  async function decide(listing: Listing, status: "approved" | "rejected") {
    try {
      await request<Listing>(`/api/rentals/listings/${listing.id}/moderate`, { method: "POST", headers: { "Content-Type": "application/json", "X-Moderator-Token": moderatorToken }, body: JSON.stringify({ status }) });
      await loadModeration(); await loadPublic();
    } catch { setError("Не удалось сохранить решение модератора."); }
  }

  async function showListing(id: number) {
    setError(""); setNotice("");
    try { setSelectedListing(await request<Listing>(`/api/rentals/listings/${id}`)); }
    catch { setError("Не удалось загрузить карточку объявления."); }
  }

  useEffect(() => {
    const listingId = Number(new URLSearchParams(window.location.search).get("listingId"));
    if (Number.isInteger(listingId) && listingId > 0) void showListing(listingId);
  // QR links open a listing once when the page is mounted.
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  async function orderRental(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!selectedListing) return;
    setSaving(true); setError(""); setNotice("");
    try {
      const order = await request<{ id: number }>(`/api/rentals/listings/${selectedListing.id}/orders`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ renter_name: renterName.trim(), renter_email: renterEmail.trim() }) });
      setNotice(`Заявка № ${order.id} отправлена. Код доступа направлен на ${renterEmail.trim()}.`);
      setSelectedListing(null); setRenterName(""); setEmailCode(""); setCodeRequested(false);
    } catch { setError("Не удалось оформить заявку. Проверьте имя и попробуйте снова."); }
    finally { setSaving(false); }
  }

  return <div className="workspace rentals-workspace">
    <header className="page-heading"><div><p className="eyebrow">ТВОЙ УЛЕЙ / ОБЪЯВЛЕНИЯ</p><h1>Аренда ульев</h1></div></header>
    {error && <div className="notice notice-error" role="alert">{error}</div>}
    {notice && <div className="notice" role="status">{notice}</div>}
    <section className="rentals-compose" aria-labelledby="rental-form-title">
      <div className="section-heading"><div><h2 id="rental-form-title">Новое объявление</h2><span>Будет создан черновик, публичная публикация требует одобрения</span></div></div>
      {authLoading ? <p className="analytics-message">Проверяем аккаунт…</p> : !user ? <p><Link className="primary-button" href="/login?next=%2Frentals">Войти для публикации объявления</Link></p> : !apiaries.length ? <p className="analytics-message">Для объявления нужны зарегистрированная пасека и улей.</p> : <>
        <div className="selectors rentals-selectors"><label>Пасека<select value={apiaryId} onChange={(event) => void selectApiary(event.target.value)}>{apiaries.map((item) => <option key={item.id} value={item.id}>{item.name} · {item.region}</option>)}</select></label><label>Улей<select value={hiveId} onChange={(event) => setHiveId(event.target.value)} disabled={!hives.length}>{hives.map((item) => <option key={item.id} value={item.id}>Улей № {item.number}</option>)}{!hives.length && <option value="">Нет ульев</option>}</select></label></div>
        <form className="rental-form" onSubmit={createDraft}><label>Заголовок<input required minLength={1} maxLength={160} value={title} onChange={(event) => setTitle(event.target.value)} /></label><label>Описание<textarea maxLength={4000} rows={3} value={description} onChange={(event) => setDescription(event.target.value)} /></label><label>Цена, ₽ за сезон<input required type="number" min="0" step="1" value={price} onChange={(event) => setPrice(event.target.value)} /></label><button className="primary-button" type="submit" disabled={saving || !hiveId || !title.trim() || price === ""}>{saving ? "Сохраняем…" : "Создать черновик"}</button></form>
      </>}
    </section>
    <section className="rentals-public" aria-labelledby="public-listings-title"><div className="section-heading"><div><h2 id="public-listings-title">Доступные объявления</h2><span>{listings.length} опубликовано</span></div><button className="refresh-button" type="button" onClick={() => void loadPublic()}>Обновить</button></div>
      {loading ? <p className="analytics-message">Загружаем объявления…</p> : listings.length === 0 ? <div className="empty-state"><h2>Объявлений пока нет</h2><p>Одобренные предложения появятся здесь после проверки модератором.</p></div> : <div className="rental-list">{listings.map((listing) => <article className="rental-item" key={listing.id}><div className="rental-item-heading"><div><span className="rental-location">{listing.apiary_name || `Пасека № ${listing.apiary_id}`} · улей № {listing.hive_number ?? listing.hive_id}{listing.region ? ` · ${listing.region}` : ""}</span><h3>{listing.title}</h3></div><strong>{new Intl.NumberFormat("ru-RU").format(listing.price_rub)} ₽<small> / сезон</small></strong></div><p>{listing.description || "Описание не указано."}</p><button className="secondary-button" type="button" onClick={() => void showListing(listing.id)}>Подробнее и арендовать</button></article>)}</div>}
    </section>
    {selectedListing && <section className="rental-detail" aria-labelledby="rental-detail-title"><div className="section-heading"><h2 id="rental-detail-title">{selectedListing.title}</h2><button className="refresh-button" type="button" onClick={() => setSelectedListing(null)} aria-label="Закрыть карточку">Закрыть</button></div><p className="rental-location">{selectedListing.apiary_name} · {selectedListing.region} · улей № {selectedListing.hive_number}</p><p>{selectedListing.description || "Описание не указано."}</p><p className="rental-price">{new Intl.NumberFormat("ru-RU").format(selectedListing.price_rub)} ₽ за сезон</p>{selectedListing.latitude !== undefined && selectedListing.longitude !== undefined && <p>Координаты пасеки: {selectedListing.latitude.toFixed(4)}, {selectedListing.longitude.toFixed(4)}</p>}<form className="rental-order-form" onSubmit={orderRental}><label>Ваше имя<input required minLength={1} maxLength={120} value={renterName} onChange={(event) => setRenterName(event.target.value)} /></label><label>Email для доступа к заказам<input required type="email" maxLength={254} value={renterEmail} onChange={(event) => setRenterEmail(event.target.value)} /></label><button className="primary-button" type="submit" disabled={saving || !renterName.trim() || !renterEmail.trim()}>{saving ? "Отправляем…" : "Оформить аренду"}</button></form></section>}
    <section id="renter-cabinet" className="rentals-public renter-cabinet" aria-labelledby="renter-cabinet-title"><div className="section-heading"><div><h2 id="renter-cabinet-title">Мои аренды</h2><span>Получите код доступа на email, указанный при заказе</span></div></div><form className="renter-access-form" onSubmit={async (event) => { event.preventDefault(); setError(""); setNotice(""); setCabinetLoading(true); try { await request<{ status: string }>("/api/rentals/email/request-code", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ email: renterEmail.trim() }) }); setCodeRequested(true); setNotice("Код отправлен на указанный адрес."); } catch { setError("Не удалось отправить код. Проверьте адрес и попробуйте позже."); } finally { setCabinetLoading(false); } }}><label>Email<input required type="email" maxLength={254} value={renterEmail} onChange={(event) => { setRenterEmail(event.target.value); setCodeRequested(false); }} /></label><button className="secondary-button" type="submit" disabled={cabinetLoading || !renterEmail.trim()}>{cabinetLoading ? "Отправляем…" : codeRequested ? "Отправить код повторно" : "Получить код"}</button></form>{codeRequested && <form className="renter-access-form renter-verify-form" onSubmit={async (event) => { event.preventDefault(); setError(""); setNotice(""); setCabinetLoading(true); try { const auth = await request<{ access_token: string }>("/api/rentals/email/verify", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ email: renterEmail.trim(), code: emailCode.trim() }) }); sessionStorage.setItem("rental_access_token", auth.access_token); const result = await request<RentalOrder[]>("/api/rentals/orders", { headers: { Authorization: `Bearer ${auth.access_token}` } }); setOrders(result); setNotice("Email подтверждён."); } catch { setError("Не удалось подтвердить email или загрузить аренды. Проверьте код и попробуйте снова."); } finally { setCabinetLoading(false); } }}><label>Код из письма<input required inputMode="numeric" autoComplete="one-time-code" minLength={6} maxLength={6} value={emailCode} onChange={(event) => setEmailCode(event.target.value.replace(/\D/g, ""))} /></label><button className="secondary-button" type="submit" disabled={cabinetLoading || emailCode.length !== 6}>{cabinetLoading ? "Проверяем…" : "Показать аренды"}</button></form>}{orders.length > 0 ? <div className="rental-list">{orders.map((order) => <article className="rental-item" key={order.id}><div className="rental-item-heading"><div><span className="rental-location">{order.listing.apiary_name} · {order.listing.region} · улей № {order.listing.hive_number}</span><h3>{order.listing.title}</h3></div><strong>{new Intl.NumberFormat("ru-RU").format(order.listing.price_rub)} ₽<small> / сезон</small></strong></div><p>Заказ № {order.id} · {new Date(order.created_at).toLocaleDateString("ru-RU")} · <span className="rental-status">{orderStatusLabels[order.status] || order.status}</span></p><Link className="secondary-button" href={`/label?rentalId=${order.id}&name=${encodeURIComponent(renterEmail.split("@")[0])}`}>Создать этикетку</Link></article>)}</div> : <p className="analytics-message">{notice === "Email подтверждён." ? "Заказов для этого адреса пока нет." : "Здесь появятся заказы, оформленные с этим email."}</p>}</section>
    <details className="moderation-section"><summary>Модерация объявлений</summary><p>Доступ требует токена RENTAL_MODERATOR_TOKEN, заданного в окружении API.</p><div className="moderation-controls"><label>Токен модератора<input type="password" autoComplete="off" value={moderatorToken} onChange={(event) => setModeratorToken(event.target.value)} /></label><button className="secondary-button" type="button" onClick={() => void loadModeration()} disabled={!moderatorToken}>Загрузить очередь</button></div>{moderation.map((listing) => <article className="rental-item" key={listing.id}><h3>{listing.title}</h3><p>{listing.description}</p><div className="moderation-controls"><button className="secondary-button" type="button" onClick={() => void decide(listing, "rejected")}>Отклонить</button><button className="primary-button" type="button" onClick={() => void decide(listing, "approved")}>Одобрить</button></div></article>)}</details>
  </div>;
}
