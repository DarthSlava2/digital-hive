"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { useParams } from "next/navigation";
import { useAuth } from "@/components/auth-provider";

type Profile = { id: number; full_name: string; bio?: string; role: string; avatar_url?: string; listings: { id: number; title: string; price_rub: number; rating_avg: number }[] };
const API = (process.env.NEXT_PUBLIC_API_BASE_URL || "http://127.0.0.1:8000").replace(/\/$/, "");
export default function UserPage() { const { id } = useParams<{ id: string }>(); const { request } = useAuth(); const [profile, setProfile] = useState<Profile | null>(null); const [notice, setNotice] = useState(""); useEffect(() => { fetch(`${API}/api/users/${id}`, { cache: "no-store" }).then(r => r.json()).then(setProfile).catch(() => setNotice("Профиль не найден.")); }, [id]); async function report() { const response = await request("/api/reports", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ target_user_id: Number(id), reason: "other", description: "Жалоба на профиль" }) }); setNotice(response.ok ? "Жалоба отправлена." : "Не удалось отправить жалобу."); } if (!profile) return <div className="workspace">{notice || "Загружаем профиль…"}</div>; return <div className="workspace"><Link href="/rentals" className="secondary-button">← Аренда</Link><section className="rental-detail"><h1>{profile.full_name}</h1><p>{profile.bio}</p><p>{profile.role}</p><button className="secondary-button" onClick={() => void report()}>Пожаловаться на пользователя</button></section><section className="rental-list"><h2>Объявления</h2>{profile.listings.map(item => <article className="rental-item" key={item.id}><Link href={`/rentals/${item.id}`}><h3>{item.title}</h3></Link><p>★ {item.rating_avg.toFixed(1)} · {item.price_rub} ₽</p></article>)}</section>{notice && <p role="status">{notice}</p>}</div>; }
