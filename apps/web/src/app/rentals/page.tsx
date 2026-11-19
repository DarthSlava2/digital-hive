"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { useAuth } from "@/components/auth-provider";

type Photo = { id: number; url: string; caption?: string | null };
type Listing = { id: number; title: string; description: string; price_rub: number; price_per_day?: number | null; hives_available: number; region?: string; address?: string; rating_avg: number; reviews_count: number; photos: Photo[]; apiary?: { name: string; honey_plants: string[] }; moderation_status?: string; moderation_comment?: string | null };
type Apiary = { id: number; name: string; region: string };
const API = (process.env.NEXT_PUBLIC_API_BASE_URL || "http://127.0.0.1:8000").replace(/\/$/, "");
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
    <header className="analytics-heading"><div><span className="workspace-tag">ТВОЙ УЛЕЙ</span><h1>Аренда ульев</h1></div><div className="period-control"><button type="button" aria-pressed={tab === "catalog"} onClick={() => setTab("catalog")}>Каталог</button><button type="button" aria-pressed={tab === "mine"} onClick={() => setTab("mine")}>Мои объявления</button></div></header>
    {message && <p role="status" className="analytics-message">{message}</p>}
    {tab === "catalog" && <div className="selectors"><label>Регион<input value={region} onChange={e => setRegion(e.target.value)} placeholder="Все регионы" /></label><label>Поиск<input value={query} onChange={e => setQuery(e.target.value)} placeholder="Название или описание" /></label></div>}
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
    <section className="rental-list">{shown.length === 0 ? <p className="analytics-message">Объявлений пока нет.</p> : shown.map(item => <article className="rental-item" key={item.id}>
      {item.photos[0] && <img src={`${API}${item.photos[0].url}`} alt={item.title} style={{ width: "100%", maxHeight: 240, objectFit: "cover" }} />}
      <div className="rental-item-heading"><div><span className="rental-location">{item.address || item.region || item.apiary?.name}</span><h2>{item.title}</h2></div><strong>{item.price_per_day ?? item.price_rub} ₽<small> / день</small></strong></div>
      <p>★ {item.rating_avg.toFixed(1)} · {item.reviews_count} отзывов · {item.hives_available} ульев</p><p>{item.apiary?.honey_plants?.join(", ")}</p><p>{item.description}</p>
      {tab === "mine" && <p>{labels[item.moderation_status || "draft"]}{item.moderation_comment ? ` · ${item.moderation_comment}` : ""}</p>}
      {tab === "catalog" && <Link className="secondary-button" href={`/rentals/${item.id}`}>Открыть объявление</Link>}
    </article>)}</section>
  </div>;
}
