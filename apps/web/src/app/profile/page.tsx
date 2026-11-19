"use client";

import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { useAuth, type UserProfile } from "@/components/auth-provider";

export default function ProfilePage() {
  const { user, loading, request, refresh, logout } = useAuth();
  const router = useRouter();
  const [name, setName] = useState("");
  const [phone, setPhone] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  useEffect(() => { if (!loading && !user) router.replace(`/login?next=${encodeURIComponent("/profile")}`); }, [loading, user, router]);
  useEffect(() => { if (user) { setName(user.name || ""); setPhone(user.phone || ""); } }, [user]);

  async function save(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault(); setBusy(true); setError(""); setNotice("");
    try {
      const response = await request("/api/users/me", { method: "PATCH", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ full_name: name.trim(), phone: phone.trim() || null }) });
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
  return <div className="workspace profile-workspace"><header className="page-heading"><div><p className="eyebrow">АККАУНТ</p><h1>Профиль</h1></div></header>
    {error && <div className="notice notice-error" role="alert">{error}</div>}{notice && <div className="notice" role="status">{notice}</div>}
    <section className="profile-section"><div className="profile-avatar">{user.avatar_url ? <img src={user.avatar_url} alt="Фото профиля" /> : <span>{(user.name || user.email).slice(0, 1).toLocaleUpperCase("ru-RU")}</span>}</div><label className="secondary-button profile-upload">Загрузить фото<input type="file" accept="image/*" onChange={upload} disabled={busy} /></label><span className="profile-email">{user.email}</span></section>
    <form className="profile-form" onSubmit={save}><label>Имя<input required maxLength={120} autoComplete="name" value={name} onChange={(event) => setName(event.target.value)} /></label><label>Телефон<input type="tel" maxLength={40} autoComplete="tel" value={phone} onChange={(event) => setPhone(event.target.value)} /></label><button className="primary-button" disabled={busy || !name.trim()}>{busy ? "Сохраняем…" : "Сохранить изменения"}</button></form>
    <div className="profile-logout"><button className="secondary-button" type="button" onClick={async () => { await logout(); router.replace("/"); }}>Выйти из аккаунта</button></div>
  </div>;
}
