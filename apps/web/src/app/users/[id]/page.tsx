"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useEffect, useState } from "react";
import { Flag, MessageCircle } from "lucide-react";
import { useAuth } from "@/components/auth-provider";

type Listing = { id: number; title: string; description?: string; price_rub: number; price_per_day?: number; rating_avg: number; photos?: { url: string }[] };
type Profile = { id: number; full_name: string; bio?: string | null; role: string; avatar_url?: string | null; listings: Listing[] };
const API = (process.env.NEXT_PUBLIC_API_BASE_URL || "http://127.0.0.1:8000").replace(/\/$/, "");
const assetUrl = (url: string) => url.startsWith("http") ? url : `${API}${url.startsWith("/") ? "" : "/"}${url}`;

function Avatar({ profile }: { profile: Profile }) {
  return profile.avatar_url ? <img className="public-profile-avatar-image" src={assetUrl(profile.avatar_url)} alt="" /> : <span className="public-profile-avatar-fallback">{profile.full_name.slice(0, 1).toLocaleUpperCase("ru-RU")}</span>;
}

export default function UserPage() {
  const { id } = useParams<{ id: string }>();
  const { user, request } = useAuth();
  const [profile, setProfile] = useState<Profile | null>(null);
  const [notice, setNotice] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    let live = true;
    fetch(`${API}/api/users/${id}`, { cache: "no-store" }).then(async (response) => {
      if (!response.ok) throw new Error();
      const value = await response.json() as Profile;
      if (live) setProfile(value);
    }).catch(() => { if (live) setNotice("Профиль не найден."); });
    return () => { live = false; };
  }, [id]);

  async function startMessage() {
    if (!profile) return;
    if (!user) { window.location.assign(`/login?next=${encodeURIComponent(`/users/${id}`)}`); return; }
    setBusy(true);
    const response = await request("/api/messages/conversations", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ recipient_id: profile.id }) });
    if (!response.ok) setNotice("Не удалось открыть переписку.");
    else { const conversation = await response.json() as { id: number }; window.location.assign(`/messages?conversation=${conversation.id}`); }
    setBusy(false);
  }

  async function report() {
    const response = await request("/api/reports", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ target_user_id: Number(id), reason: "other", description: "Жалоба на профиль" }) });
    setNotice(response.ok ? "Жалоба отправлена модератору." : "Не удалось отправить жалобу.");
  }

  if (!profile) return <div className="workspace"><p role="status">{notice || "Загружаем профиль…"}</p></div>;
  return <div className="workspace public-profile-workspace">
    <Link href="/rentals" className="secondary-button public-profile-back">← Объявления</Link>
    <section className="public-profile-header">
      <div className="public-profile-avatar"><Avatar profile={profile} /></div>
      <div className="public-profile-identity"><p className="eyebrow">ПРОФИЛЬ УЧАСТНИКА</p><h1>{profile.full_name}</h1><p>{profile.bio || "Пчеловод пока не добавил описание."}</p></div>
      <div className="public-profile-actions">{user?.id !== profile.id && <button className="primary-button" type="button" disabled={busy} onClick={() => void startMessage()}><MessageCircle size={16} aria-hidden="true" />Написать</button>}{user && user.id !== profile.id && <button className="secondary-button" type="button" onClick={() => void report()}><Flag size={15} aria-hidden="true" />Пожаловаться</button>}</div>
    </section>
    <section className="public-profile-listings"><div className="section-heading"><div><p className="section-kicker">ПУБЛИКАЦИИ</p><h2>Объявления пасеки <span className="profile-count">{profile.listings.length}</span></h2></div></div>
      {profile.listings.length ? <div className="rental-list">{profile.listings.map((listing) => <Link className="rental-item" href={`/rentals/${listing.id}`} key={listing.id}>{listing.photos?.[0]?.url && <img className="public-profile-listing-image" src={assetUrl(listing.photos[0].url)} alt="" />}<div className="rental-card-body"><div className="rental-item-heading"><h3>{listing.title}</h3><strong>{listing.price_per_day ?? listing.price_rub} ₽</strong></div><span>★ {listing.rating_avg.toFixed(1)} · Открыть объявление →</span></div></Link>)}</div> : <p className="profile-empty">У пользователя пока нет опубликованных объявлений.</p>}
    </section>
    {notice && <p className="notice" role="status">{notice}</p>}
  </div>;
}
