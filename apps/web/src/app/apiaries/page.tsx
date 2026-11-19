"use client";

import Link from "next/link";
import { useState } from "react";
import { useApiaries } from "@/components/apiary-provider";
import { useAuth } from "@/components/auth-provider";

type Apiary = { id: number; name: string; region: string; lat: number; lon: number; address?: string | null; description?: string | null; honey_plants?: string[]; contacts?: Record<string, unknown>; photos?: { id: number; url: string; title: string }[]; hive_count?: number };
const API = (process.env.NEXT_PUBLIC_API_BASE_URL || "http://127.0.0.1:8000").replace(/\/$/, "");

export default function ApiariesPage() {
  const { apiaries, selectedId, select, refresh, loading, error } = useApiaries();
  const { request, user } = useAuth();
  const [name, setName] = useState("");
  const [region, setRegion] = useState("");
  const [lat, setLat] = useState("");
  const [lon, setLon] = useState("");
  const [notice, setNotice] = useState("");
  const [saving, setSaving] = useState(false);
  const [editing, setEditing] = useState<number | null>(null);
  const [draft, setDraft] = useState<Partial<Apiary>>({});
  const [cards, setCards] = useState<Record<number, Apiary>>({});

  async function loadCard(id: number) {
    const response = await request(`/api/apiaries/${id}`);
    if (!response.ok) throw new Error("Не удалось загрузить карточку пасеки.");
    const card = await response.json() as Apiary;
    setCards((current) => ({ ...current, [id]: card }));
    return card;
  }

  async function create(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault(); setSaving(true); setNotice("");
    try {
      const response = await request("/api/apiaries", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ name: name.trim(), region: region.trim(), lat: Number(lat), lon: Number(lon) }) });
      if (!response.ok) throw new Error(response.status === 401 ? "Войдите, чтобы создать пасеку." : "Проверьте данные пасеки.");
      const created = await response.json() as Apiary;
      await refresh(); select(created.id); setName(""); setRegion(""); setLat(""); setLon(""); setNotice("Пасека добавлена.");
    } catch (reason) { setNotice(reason instanceof Error ? reason.message : "Не удалось добавить пасеку."); }
    finally { setSaving(false); }
  }

  async function beginEdit(item: Apiary) {
    setNotice("");
    try { const card = cards[item.id] || await loadCard(item.id); setDraft(card); setEditing(item.id); }
    catch (reason) { setNotice(reason instanceof Error ? reason.message : "Не удалось загрузить данные."); }
  }

  async function saveEdit(id: number) {
    setSaving(true); setNotice("");
    try {
      const response = await request(`/api/apiaries/${id}`, { method: "PATCH", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ name: draft.name, region: draft.region, lat: Number(draft.lat), lon: Number(draft.lon), address: draft.address || null, description: draft.description || null, honey_plants: draft.honey_plants || [], contacts: draft.contacts || {} }) });
      if (!response.ok) throw new Error("Не удалось сохранить карточку пасеки.");
      const updated = await response.json() as Apiary;
      setCards((current) => ({ ...current, [id]: { ...current[id], ...updated } }));
      await refresh(); setEditing(null); setNotice("Изменения сохранены.");
    } catch (reason) { setNotice(reason instanceof Error ? reason.message : "Ошибка сохранения."); }
    finally { setSaving(false); }
  }

  async function uploadPhotos(id: number, files: FileList | null) {
    if (!files?.length) return;
    setSaving(true); setNotice("");
    try {
      const card = cards[id] || await loadCard(id);
      for (const file of Array.from(files)) {
        const form = new FormData(); form.set("file", file);
        const uploaded = await request("/api/uploads", { method: "POST", body: form });
        if (!uploaded.ok) throw new Error("Не удалось загрузить фотографию.");
        const { url } = await uploaded.json() as { url: string };
        const linked = await request(`/api/apiaries/${id}/photos`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ url, title: file.name }) });
        if (!linked.ok) throw new Error("Файл загружен, но не удалось добавить его в галерею.");
      }
      await loadCard(id); setNotice("Фотографии добавлены.");
    } catch (reason) { setNotice(reason instanceof Error ? reason.message : "Ошибка загрузки."); }
    finally { setSaving(false); }
  }

  async function removePhoto(id: number, photoId: number) {
    const response = await request(`/api/apiaries/${id}/photos/${photoId}`, { method: "DELETE" });
    if (!response.ok) { setNotice("Не удалось удалить фотографию."); return; }
    await loadCard(id);
  }

  return <div className="workspace apiary-management">
    <header className="page-heading"><div><p className="eyebrow">УПРАВЛЕНИЕ</p><h1>Пасеки</h1></div></header>
    {(error || notice) && <div className="notice notice-error" role="status">{notice || error}</div>}
    {!user && <p className="analytics-message"><Link href="/login">Войдите</Link>, чтобы создавать и редактировать пасеки.</p>}
    <section className="apiary-create"><h2>Добавить пасеку</h2><form onSubmit={(event) => void create(event)}>
      <label>Название<input required maxLength={120} value={name} onChange={(event) => setName(event.target.value)} /></label>
      <label>Регион<input required maxLength={160} value={region} onChange={(event) => setRegion(event.target.value)} /></label>
      <label>Широта<input required type="number" min="-90" max="90" step="any" value={lat} onChange={(event) => setLat(event.target.value)} /></label>
      <label>Долгота<input required type="number" min="-180" max="180" step="any" value={lon} onChange={(event) => setLon(event.target.value)} /></label>
      <button className="primary-button" disabled={saving || !user}>{saving ? "Сохраняем…" : "Добавить пасеку"}</button>
    </form></section>
    <section className="apiary-list"><div className="section-heading"><h2>Все пасеки</h2><span>{apiaries.length}</span></div>
      {loading ? <p className="analytics-message">Загружаем пасеки…</p> : apiaries.length ? apiaries.map((item) => {
        const card = cards[item.id]; const isEditing = editing === item.id;
        return <article className={`apiary-admin-item${selectedId === item.id ? " apiary-admin-selected" : ""}`} key={item.id}>
          <div className="apiary-admin-heading"><div><h3>{item.name}</h3><p>{item.region} · {item.lat.toFixed(4)}, {item.lon.toFixed(4)}</p></div><div className="apiary-admin-actions"><button className="secondary-button" type="button" onClick={() => select(item.id)} aria-pressed={selectedId === item.id}>{selectedId === item.id ? "Выбрана" : "Выбрать"}</button><Link className="secondary-button" href={`/apiaries/${item.id}`}>Карточка</Link><button className="secondary-button" type="button" disabled={!user} onClick={() => void beginEdit(item)}>Редактировать</button></div></div>
          {isEditing && <><div className="apiary-meta-fields"><label>Название<input value={draft.name || ""} onChange={(event) => setDraft((value) => ({ ...value, name: event.target.value }))} /></label><label>Регион<input value={draft.region || ""} onChange={(event) => setDraft((value) => ({ ...value, region: event.target.value }))} /></label><label>Адрес<input value={draft.address || ""} onChange={(event) => setDraft((value) => ({ ...value, address: event.target.value }))} /></label><label>Медоносы, через запятую<input value={(draft.honey_plants || []).join(", ")} onChange={(event) => setDraft((value) => ({ ...value, honey_plants: event.target.value.split(",").map((part) => part.trim()).filter(Boolean) }))} /></label><label>Широта<input type="number" min="-90" max="90" step="any" value={draft.lat ?? ""} onChange={(event) => setDraft((value) => ({ ...value, lat: Number(event.target.value) }))} /></label><label>Долгота<input type="number" min="-180" max="180" step="any" value={draft.lon ?? ""} onChange={(event) => setDraft((value) => ({ ...value, lon: Number(event.target.value) }))} /></label><label>Телефон<input value={String(draft.contacts?.phone || "")} onChange={(event) => setDraft((value) => ({ ...value, contacts: { ...(value.contacts || {}), phone: event.target.value } }))} /></label><label>Описание<textarea rows={2} value={draft.description || ""} onChange={(event) => setDraft((value) => ({ ...value, description: event.target.value }))} /></label></div><div className="apiary-admin-actions"><button className="primary-button" type="button" disabled={saving} onClick={() => void saveEdit(item.id)}>Сохранить</button><button className="secondary-button" type="button" onClick={() => setEditing(null)}>Отмена</button></div></>}
          <label className="photo-upload">Добавить фотографии<input type="file" accept="image/jpeg,image/png,image/webp" multiple disabled={!user || saving} onChange={(event) => { void uploadPhotos(item.id, event.target.files); event.target.value = ""; }} /></label>
          {card?.photos && card.photos.length > 0 && <div className="apiary-photo-strip">{card.photos.map((photo) => <figure key={photo.id}><img src={photo.url.startsWith("http") ? photo.url : `${API}${photo.url}`} alt={photo.title || item.name} /><button type="button" aria-label="Удалить фотографию" disabled={!user} onClick={() => void removePhoto(item.id, photo.id)}>×</button></figure>)}</div>}
        </article>;
      }) : <p className="analytics-message">Пасек пока нет. Добавьте первую, чтобы начать работу.</p>}
    </section>
  </div>;
}
