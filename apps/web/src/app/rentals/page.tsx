"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { useAuth } from "@/components/auth-provider";

type Photo = { id: number; url: string; caption?: string | null };
type Listing = { id: number; title: string; description: string; price_rub: number; price_per_day?: number | null; hives_available: number; region?: string; address?: string; rating_avg: number; reviews_count: number; photos: Photo[]; apiary?: { name: string; honey_plants: string[] }; moderation_status?: string; moderation_comment?: string | null };
type Apiary = { id: number; name: string; region: string };
const API = (process.env.NEXT_PUBLIC_API_BASE_URL || "http://127.0.0.1:8000").replace(/\/$/, "");
const RENTAL_COVERS = [
  "https://images.unsplash.com/photo-1473973266408-ed4e27abdd47?w=1100&q=85",
  "https://images.unsplash.com/photo-1587049352851-8d4e89133924?w=1100&q=85",
  "https://images.unsplash.com/photo-1490750967868-88aa4486c946?w=1100&q=85",
];
const FALLBACK_COVER = "https://images.unsplash.com/photo-1587049352851-8d4e89133924?w=1100&q=85";
const labels: Record<string, string> = { pending: "На проверке", approved: "Опубликовано", rejected: "Отклонено", draft: "Черновик" };

async function get<T>(path: string, init?: RequestInit): Promise<T> { const res = await fetch(`${API}${path}`, { cache: "no-store", credentials: "include", ...init }); if (!res.ok) throw new Error(`HTTP ${res.status}`); return res.json() as Promise<T>; }

export default function RentalsPage() {
  const { user, request: authRequest } = useAuth();
  const [listings, setListings] = useState<Listing[]>([]);
  const [mine, setMine] = useState<Listing[]>([]);
  const [apiaries, setApiaries] = useState<Apiary[]>([]);
  const [tab, setTab] = useState<"catalog" | "mine">("catalog");
  const [region, setRegion] = useState("");
  const [query, setQuery] = useState("");
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);
  const [form, setForm] = useState({ apiary_id: "", title: "", description: "", terms: "", price_per_day: "", hives_available: "1" });

  const loadCatalog = useCallback(async () => {
    const params = new URLSearchParams(); if (region) params.set("region", region); if (query) params.set("q", query);
    try { setListings(await get<Listing[]>(`/api/rentals/listings?${params}`)); } catch { setMessage("Не удалось загрузить каталог."); }
  }, [region, query]);
  const loadMine = useCallback(async () => {
    if (!user) return;
    try { setMine(await get<Listing[]>("/api/rentals/listings/my", { headers: { Authorization: `Bearer ${localStorage.getItem("digital-hive-access-token") || ""}` } })); } catch { /* no private listings */ }
  }, [user]);
  useEffect(() => { void loadCatalog(); }, [loadCatalog]);
  useEffect(() => { if (!user) return; void loadMine(); void get<Apiary[]>("/api/apiaries", { headers: { Authorization: `Bearer ${localStorage.getItem("digital-hive-access-token") || ""}` } }).then(setApiaries).catch(() => undefined); }, [user, loadMine]);

  async function uploadFiles(files: FileList | null) {
    if (!files) return [] as string[];
    const urls: string[] = [];
    for (const file of Array.from(files)) { const body = new FormData(); body.set("file", file); const response = await authRequest("/api/uploads", { method: "POST", body }); if (!response.ok) throw new Error("upload failed"); urls.push((await response.json() as { url: string }).url); }
    return urls;
  }
  async function submit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault(); setBusy(true); setMessage("");
    try {
      const files = (event.currentTarget.elements.namedItem("photos") as HTMLInputElement).files;
      const photo_urls = await uploadFiles(files);
      const response = await authRequest("/api/rentals/listings", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ apiary_id: Number(form.apiary_id), title: form.title, description: form.description, terms: form.terms, price_per_day: Number(form.price_per_day), price_rub: Number(form.price_per_day), hives_available: Number(form.hives_available), photo_urls }) });
      if (!response.ok) throw new Error("create failed");
      setMessage("Объявление отправлено на проверку."); setForm({ apiary_id: "", title: "", description: "", terms: "", price_per_day: "", hives_available: "1" }); await loadMine(); setTab("mine");
    } catch { setMessage("Не удалось сохранить объявление. Проверьте данные и фотографии."); } finally { setBusy(false); }
  }

  const shown = tab === "catalog" ? listings : mine;
  return <div className="workspace">
    <header className="rentals-heading"><div><p className="eyebrow">ТВОЙ УЛЕЙ · ПОЛЕВЫЕ ПАСЕКИ</p><h1>Аренда ульев</h1><p>Выберите место на сезон и следите за своей семьёй на пасеке.</p></div><div className="rental-tabs" role="group" aria-label="Раздел аренды"><button type="button" aria-pressed={tab === "catalog"} onClick={() => setTab("catalog")}>Каталог</button><button type="button" aria-pressed={tab === "mine"} onClick={() => setTab("mine")}>Мои объявления</button></div></header>
    {message && <p role="status" className="analytics-message">{message}</p>}
    {tab === "catalog" && <><div className="rentals-filterbar"><label>Регион<input value={region} onChange={e => setRegion(e.target.value)} placeholder="Все регионы" /></label><label>Поиск<input value={query} onChange={e => setQuery(e.target.value)} placeholder="Пасека или медоносы" /></label><span>{listings.length} мест</span></div><section className="rental-list" aria-label="Объявления об аренде">{listings.length === 0 ? <p className="analytics-message">По этим условиям объявлений нет.</p> : listings.map((item, index) => {
      const photo = item.photos[0]?.url;
      const cover = photo ? (photo.startsWith("http") ? photo : `${API}${photo}`) : RENTAL_COVERS[index % RENTAL_COVERS.length];
      return <Link className="rental-item" key={item.id} href={`/rentals/${item.id}`}>
        <div className="rental-cover"><img src={cover} alt={`Пасека: ${item.title}`} loading={index > 1 ? "lazy" : "eager"} onError={(event) => { event.currentTarget.onerror = null; event.currentTarget.src = FALLBACK_COVER; }} /><span className="rental-cover-tag">Полевое размещение</span><span className="rental-cover-open">Смотреть пасеку <span aria-hidden="true">↗</span></span></div>
        <div className="rental-card-body"><span className="rental-location">{item.address || item.region || item.apiary?.name || "Полевой участок"}</span><div className="rental-item-heading"><h2>{item.title}</h2><strong>{item.price_per_day ?? item.price_rub}<small> ₽ / день</small></strong></div>
          <p className="rental-card-description">{item.description}</p><div className="rental-card-meta"><span>{item.hives_available} {item.hives_available === 1 ? "улей" : "ульев"}</span><span>{item.apiary?.honey_plants?.slice(0, 2).join(" · ") || "Медоносы рядом"}</span><span>★ {item.rating_avg.toFixed(1)} <small>({item.reviews_count})</small></span></div>
        </div>
      </Link>;
    })}</section></>}
    {tab === "mine" && user && <section className="rental-detail"><h2>Новое объявление</h2><form className="rental-form" onSubmit={submit}>
      <label>Пасека<select required value={form.apiary_id} onChange={e => setForm({ ...form, apiary_id: e.target.value })}><option value="">Выберите пасеку</option>{apiaries.map(a => <option key={a.id} value={a.id}>{a.name} · {a.region}</option>)}</select></label>
      <label>Заголовок<input required maxLength={160} value={form.title} onChange={e => setForm({ ...form, title: e.target.value })} /></label>
      <label>Описание<textarea required maxLength={4000} value={form.description} onChange={e => setForm({ ...form, description: e.target.value })} /></label>
      <label>Условия аренды<textarea value={form.terms} onChange={e => setForm({ ...form, terms: e.target.value })} /></label>
      <label>Цена за день, ₽<input type="number" min="0" step="1" required value={form.price_per_day} onChange={e => setForm({ ...form, price_per_day: e.target.value })} /></label>
      <label>Доступно ульев<input type="number" min="1" required value={form.hives_available} onChange={e => setForm({ ...form, hives_available: e.target.value })} /></label>
      <label>Фотографии<input name="photos" type="file" accept="image/jpeg,image/png,image/webp" multiple /></label>
      <button className="primary-button" disabled={busy || !user}>{busy ? "Сохраняем…" : "Отправить на проверку"}</button>
    </form><h2>Ваши объявления</h2></section>}
    {tab === "mine" && <section className="rental-list">{mine.length === 0 ? <p className="analytics-message">Ваших объявлений пока нет.</p> : mine.map((item, index) => <Link className="rental-item" key={item.id} href={`/rentals/${item.id}`}><div className="rental-cover"><img src={item.photos[0]?.url ? (item.photos[0].url.startsWith("http") ? item.photos[0].url : `${API}${item.photos[0].url}`) : RENTAL_COVERS[index % RENTAL_COVERS.length]} alt={`Пасека: ${item.title}`} loading="lazy" onError={(event) => { event.currentTarget.onerror = null; event.currentTarget.src = FALLBACK_COVER; }}/><span className="rental-cover-tag">{labels[item.moderation_status || "draft"]}</span><span className="rental-cover-open">Открыть объявление <span aria-hidden="true">↗</span></span></div><div className="rental-card-body"><span className="rental-location">{item.address || item.region || item.apiary?.name}</span><div className="rental-item-heading"><h2>{item.title}</h2><strong>{item.price_per_day ?? item.price_rub}<small> ₽ / день</small></strong></div><p className="rental-card-description">{item.description}</p></div></Link>)}</section>}
  </div>;
}
