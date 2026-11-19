"use client";

import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { useAuth, type UserProfile } from "@/components/auth-provider";
import Link from "next/link";

type ApiarySummary = { id: number; name: string; region: string; address?: string | null; description?: string | null; lat: number; lon: number };
const API = (process.env.NEXT_PUBLIC_API_BASE_URL || "http://127.0.0.1:8000").replace(/\/$/, "");

export default function ProfilePage() {
  const { user, loading, request, refresh, logout } = useAuth();
  const router = useRouter();
  const [name, setName] = useState("");
  const [phone, setPhone] = useState("");
  const [bio, setBio] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [apiaries, setApiaries] = useState<ApiarySummary[]>([]);

  useEffect(() => { if (!loading && !user) router.replace(`/login?next=${encodeURIComponent("/profile")}`); }, [loading, user, router]);
  useEffect(() => { if (user) { setName(user.name || ""); setPhone(user.phone || ""); setBio(user.bio || ""); } }, [user]);
  useEffect(() => {
    if (!user) return;
    let cancelled = false;
    void request("/api/apiaries").then(async (response) => {
      if (!response.ok) return;
      const items = await response.json() as ApiarySummary[];
      if (!cancelled) setApiaries(items);
    }).catch(() => { if (!cancelled) setApiaries([]); });
    return () => { cancelled = true; };
  }, [user, request]);

  async function save(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault(); setBusy(true); setError(""); setNotice("");
    try {
      const response = await request("/api/users/me", { method: "PATCH", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ full_name: name.trim(), phone: phone.trim() || null, bio: bio.trim() || null }) });
      if (!response.ok) throw new Error();
      await refresh(); setNotice("Профиль сохранён.");
    } catch { setError("Не удалось сохранить профиль."); }
    finally { setBusy(false); }
  }

  async function upload(event: React.ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0];
    if (!file) return;
    if (!file.type.startsWith("image/") || file.size > 5 * 1024 * 1024) { setError("Выберите изображение размером до 5 МБ."); return; }
    setBusy(true); setError(""); setNotice("");
    try {
      const form = new FormData(); form.append("file", file);
      const response = await request("/api/uploads", { method: "POST", body: form });
      if (!response.ok) throw new Error();
      const result = await response.json() as { url?: string };
      if (result.url) {
        const update = await request("/api/users/me", { method: "PATCH", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ avatar_url: result.url }) });
        if (!update.ok) throw new Error();
        setNotice("Фото профиля обновлено.");
      }
      await refresh();
    } catch { setError("Не удалось загрузить фотографию."); }
    finally { setBusy(false); event.target.value = ""; }
  }

  if (loading || !user) return <div className="workspace">Загрузка профиля…</div>;
  return <div className="workspace profile-workspace"><header className="page-heading"><div><p className="eyebrow">ЛИЧНЫЙ КАБИНЕТ</p><h1>Профиль пчеловода</h1></div></header>
    {error && <div className="notice notice-error" role="alert">{error}</div>}{notice && <div className="notice" role="status">{notice}</div>}
    <section className="profile-section"><div className="profile-avatar">{user.avatar_url ? <img src={user.avatar_url.startsWith("http") ? user.avatar_url : `${API}${user.avatar_url}`} alt="Фото профиля" /> : <span>{(user.name || user.email).slice(0, 1).toLocaleUpperCase("ru-RU")}</span>}</div><div className="profile-identity"><strong>{user.name || "Имя не указано"}</strong><span>{user.role === "admin" ? "Администратор" : "Пчеловод"}</span></div><label className="secondary-button profile-upload">{busy ? "Загрузка…" : "Загрузить фото"}<input type="file" accept="image/*" onChange={upload} disabled={busy} /></label><span className="profile-email">{user.email}</span></section>
    <section className="profile-block"><div className="section-heading"><div><p className="section-kicker">УЧЁТНАЯ ЗАПИСЬ</p><h2>Контактные данные</h2></div></div><form className="profile-form" onSubmit={save}><label>Имя<input required maxLength={120} autoComplete="name" value={name} onChange={(event) => setName(event.target.value)} /></label><label>Телефон<input type="tel" maxLength={40} autoComplete="tel" value={phone} onChange={(event) => setPhone(event.target.value)} /></label><label className="profile-bio-field">О себе<textarea maxLength={2000} rows={4} value={bio} onChange={(event) => setBio(event.target.value)} placeholder="Расскажите о своей пасеке и опыте" /></label><button className="primary-button" disabled={busy || !name.trim()}>{busy ? "Сохраняем…" : "Сохранить изменения"}</button></form></section>
    <section className="profile-block profile-apiaries"><div className="section-heading"><div><p className="section-kicker">МОИ ОБЪЕКТЫ</p><h2>Пасеки <span className="profile-count">{apiaries.length}</span></h2></div><Link className="secondary-button" href="/apiaries">Управлять пасеками</Link></div>
      {apiaries.length ? <div className="profile-apiary-list">{apiaries.map((apiary) => <Link className="profile-apiary-row" href={`/apiaries/${apiary.id}`} key={apiary.id}><span className="profile-apiary-mark" aria-hidden="true">⌂</span><span className="profile-apiary-copy"><strong>{apiary.name}</strong><span>{apiary.region}{apiary.address ? ` · ${apiary.address}` : ""}</span></span><span className="profile-apiary-coordinates">{apiary.lat.toFixed(3)}, {apiary.lon.toFixed(3)}</span><span aria-hidden="true">→</span></Link>)}</div> : <div className="profile-empty"><p>Пасеки пока не добавлены.</p><Link className="primary-button" href="/apiaries">Добавить пасеку</Link></div>}
    </section>
    <div className="profile-logout"><button className="secondary-button" type="button" onClick={async () => { await logout(); router.replace("/"); }}>Выйти из аккаунта</button></div>
  </div>;
}
