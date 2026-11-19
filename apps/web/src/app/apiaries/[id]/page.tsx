"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import { useApiaries } from "@/components/apiary-provider";
import { useAuth } from "@/components/auth-provider";

type ApiaryCard = { id: number; name: string; region: string; lat: number; lon: number; address?: string | null; description?: string | null; honey_plants: string[]; contacts: Record<string, string>; photos: { id: number; url: string; title: string }[]; hives: { id: number; number: number }[]; happiness: { hive_id: number; score?: number; status?: string }[] };
const API = (process.env.NEXT_PUBLIC_API_BASE_URL || "http://127.0.0.1:8000").replace(/\/$/, "");

export default function ApiaryDetailPage() {
  const id = Number(useParams<{ id: string }>().id);
  const { select } = useApiaries();
  const { request, user } = useAuth();
  const [apiary, setApiary] = useState<ApiaryCard | null>(null);
  const [error, setError] = useState("");
  const load = useCallback(async () => {
    try { const response = await request(`/api/apiaries/${id}`); if (!response.ok) throw new Error(response.status === 401 ? "Войдите, чтобы открыть карточку пасеки." : "Пасека не найдена или недоступна."); setApiary(await response.json() as ApiaryCard); setError(""); }
    catch (reason) { setError(reason instanceof Error ? reason.message : "Не удалось загрузить пасеку."); }
  }, [id, request]);
  useEffect(() => { if (Number.isFinite(id)) void load(); }, [id, load]);
  async function addPhotos(files: FileList | null) {
    if (!files?.length) return;
    for (const file of Array.from(files)) {
      const form = new FormData(); form.set("file", file);
      const uploaded = await request("/api/uploads", { method: "POST", body: form });
      if (!uploaded.ok) { setError("Не удалось загрузить фотографию."); return; }
      const { url } = await uploaded.json() as { url: string };
      const attached = await request(`/api/apiaries/${id}/photos`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ url, title: file.name }) });
      if (!attached.ok) { setError("Фотография загружена, но не добавлена к пасеке."); return; }
    }
    await load();
  }
  async function removePhoto(photoId: number) {
    const response = await request(`/api/apiaries/${id}/photos/${photoId}`, { method: "DELETE" });
    if (!response.ok) { setError("Не удалось удалить фотографию."); return; }
    await load();
  }
  if (!apiary) return <div className="workspace"><header className="page-heading"><div><p className="eyebrow">ПАСЕКА</p><h1>{error || "Загружаем карточку…"}</h1></div><Link className="secondary-button" href="/apiaries">К списку пасек</Link></header></div>;
  return <div className="workspace apiary-detail">
    <header className="page-heading"><div><p className="eyebrow">ПАСЕКА · {apiary.region}</p><h1>{apiary.name}</h1></div><div className="apiary-admin-actions"><button className="secondary-button" type="button" onClick={() => select(id)}>Выбрать пасеку</button><Link className="secondary-button" href="/apiary">Схема пасеки</Link></div></header>
    {error && <p role="alert" className="analytics-message">{error}</p>}
    {apiary.photos.length > 0 && <div className="apiary-gallery">{apiary.photos.map((photo) => <figure key={photo.id}><img src={photo.url.startsWith("http") ? photo.url : `${API}${photo.url}`} alt={photo.title || apiary.name} /><figcaption>{photo.title}<button type="button" disabled={!user} aria-label="Удалить фотографию" onClick={() => void removePhoto(photo.id)}>Удалить</button></figcaption></figure>)}</div>}
    <label className="photo-upload">Добавить фотографии<input type="file" accept="image/jpeg,image/png,image/webp" multiple disabled={!user} onChange={(event) => { void addPhotos(event.target.files); event.target.value = ""; }} /></label>
    <section className="apiary-facts"><div><span>Регион</span><strong>{apiary.region || "Не указан"}</strong></div><div><span>Адрес</span><strong>{apiary.address || "Не указан"}</strong></div><div><span>Координаты</span><strong>{apiary.lat.toFixed(5)}, {apiary.lon.toFixed(5)}</strong></div><div><span>Ульи</span><strong>{apiary.hives.length}</strong></div><div><span>Медоносы</span><strong>{apiary.honey_plants.join(", ") || "Не указаны"}</strong></div><div><span>Контакт</span><strong>{apiary.contacts.phone || apiary.contacts.telegram || "Не указан"}</strong></div></section>
    {apiary.description && <section className="apiary-description"><h2>О пасеке</h2><p>{apiary.description}</p></section>}
    <section className="apiary-hives"><div className="section-heading"><div><h2>Ульи</h2><span>{apiary.hives.length} всего</span></div><Link className="secondary-button" href="/apiary">Открыть схему</Link></div>{apiary.hives.length ? <div className="apiary-hive-grid">{apiary.hives.map((hive) => { const happiness = apiary.happiness.find((item) => item.hive_id === hive.id); return <Link key={hive.id} href={`/?hive_id=${hive.id}`}><span>УЛЕЙ</span><strong>№ {hive.number}</strong><small>{happiness?.score !== undefined ? `Индекс ${happiness.score}/5` : happiness?.status || "Нет показаний"}</small></Link>; })}</div> : <p className="analytics-message">На этой пасеке пока нет ульев.</p>}</section>
  </div>;
}
