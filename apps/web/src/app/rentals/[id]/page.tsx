"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { Flag, MessageCircle } from "lucide-react";
import { useParams } from "next/navigation";
import { useAuth } from "@/components/auth-provider";

type Listing = { id: number; title: string; description: string; terms?: string; price_rub: number; price_per_day?: number; rating_avg: number; reviews_count: number; photos: { url: string }[]; owner?: { id: number; full_name: string; bio?: string; avatar_url?: string | null }; apiary?: { id: number; name: string; honey_plants: string[] } };
type Review = { id: number; rating: number; comment: string; created_at: string; photos: string[]; author?: { full_name: string; avatar_url?: string } };
const API = (process.env.NEXT_PUBLIC_API_BASE_URL || "http://127.0.0.1:8000").replace(/\/$/, "");
const FALLBACK_PHOTO = "https://images.unsplash.com/photo-1587049352851-8d4e89133924?w=1200&q=85";
function photoUrl(url: string) { return url.startsWith("http://") || url.startsWith("https://") ? url : `${API}${url.startsWith("/") ? "" : "/"}${url}`; }
async function call<T>(path: string, init?: RequestInit): Promise<T> { const response = await fetch(`${API}${path}`, { ...init, credentials: "include", cache: "no-store" }); if (!response.ok) throw new Error(String(response.status)); return response.json() as Promise<T>; }

export default function RentalDetailPage() {
  const { id } = useParams<{ id: string }>(); const { user, request } = useAuth();
  const [listing, setListing] = useState<Listing | null>(null); const [reviews, setReviews] = useState<Review[]>([]); const [comment, setComment] = useState(""); const [rating, setRating] = useState(5); const [reportOpen, setReportOpen] = useState(false); const [notice, setNotice] = useState("");
  async function reload() { const [item, items] = await Promise.all([call<Listing>(`/api/rentals/listings/${id}`), call<Review[]>(`/api/rentals/listings/${id}/reviews`)]); setListing(item); setReviews(items); }
  useEffect(() => { void reload().catch(() => setNotice("Объявление не найдено.")); }, [id]);

  async function messageOwner() {
    if (!listing?.owner) return;
    if (!user) { window.location.assign(`/login?next=${encodeURIComponent(`/rentals/${id}`)}`); return; }
    const response = await request("/api/messages/conversations", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ recipient_id: listing.owner.id, listing_id: listing.id }) });
    if (!response.ok) { setNotice("Не удалось открыть переписку с владельцем."); return; }
    const conversation = await response.json() as { id: number }; window.location.assign(`/messages?conversation=${conversation.id}`);
  }
  async function addReview(event: React.FormEvent) { event.preventDefault(); const response = await request(`/api/rentals/listings/${id}/reviews`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ rating, comment }) }); if (!response.ok) { setNotice("Не удалось добавить отзыв."); return; } setComment(""); await reload(); }
  async function report(event: React.FormEvent<HTMLFormElement>) { event.preventDefault(); const data = new FormData(event.currentTarget); const response = await request("/api/reports", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ target_user_id: listing?.owner?.id, listing_id: listing?.id, reason: data.get("reason"), description: data.get("description") }) }); setReportOpen(false); setNotice(response.ok ? "Жалоба отправлена." : "Не удалось отправить жалобу."); }

  if (!listing) return <div className="workspace"><p className="analytics-message">{notice || "Загружаем объявление…"}</p></div>;
  return <div className="workspace rentals-detail-workspace">
    <Link href="/rentals" className="secondary-button rental-back">← Каталог</Link>
    <section className="rental-detail rental-detail-hero">
      <div className="rental-gallery" aria-label="Фотографии пасеки">{(listing.photos.length ? listing.photos : [{ url: FALLBACK_PHOTO }]).map((photo, index) => <img key={`${photo.url}-${index}`} src={photoUrl(photo.url)} alt={`${listing.title}, фото ${index + 1}`} onError={(event) => { event.currentTarget.onerror = null; event.currentTarget.src = FALLBACK_PHOTO; }} />)}</div>
      <div className="rental-detail-copy"><span className="workspace-tag">{listing.apiary?.name || "Полевое размещение"}</span><h1>{listing.title}</h1><p className="rental-detail-description">{listing.description}</p>{listing.terms && <p className="rental-detail-terms">{listing.terms}</p>}<div className="rental-detail-price"><strong>{listing.price_per_day ?? listing.price_rub} ₽</strong><span>/ день · ★ {listing.rating_avg.toFixed(1)} ({listing.reviews_count})</span></div><p className="rental-detail-plants">Медоносы: {listing.apiary?.honey_plants.join(" · ") || "разнотравье рядом"}</p>{listing.owner && <p className="rental-detail-owner">Владелец: <Link href={`/users/${listing.owner.id}`}>{listing.owner.full_name}</Link>{listing.owner.bio ? ` · ${listing.owner.bio}` : ""}</p>}
        <div className="rental-order-form"><button className="primary-button" type="button" onClick={() => setNotice("Заявка принята. Владелец свяжется с вами.")}>Подать заявку на аренду</button>{listing.owner && listing.owner.id !== user?.id && <button className="secondary-button" type="button" onClick={() => void messageOwner()}><MessageCircle size={16} aria-hidden="true" />Написать владельцу</button>}<button className="secondary-button" type="button" onClick={() => setReportOpen(true)}><Flag size={15} aria-hidden="true" />Пожаловаться</button></div>
      </div>
    </section>
    <section className="rental-detail rental-reviews"><div className="section-heading"><h2>Отзывы</h2><span>{listing.reviews_count}</span></div>{reviews.map((review) => <article className="rental-review" key={review.id}><div><strong>★ {review.rating}</strong><span>{review.author?.full_name || "Арендатор"}</span></div><p>{review.comment}</p></article>)}{user && <form className="rental-form rental-review-form" onSubmit={addReview}><label>Оценка<select value={rating} onChange={(event) => setRating(Number(event.target.value))}>{[1, 2, 3, 4, 5].map((value) => <option key={value} value={value}>★ {value}</option>)}</select></label><label>Комментарий<textarea required value={comment} onChange={(event) => setComment(event.target.value)} placeholder="Поделитесь впечатлениями о пасеке" /></label><button className="primary-button">Добавить отзыв</button></form>}</section>
    {reportOpen && <div className="dialog-backdrop" role="presentation"><section role="dialog" aria-modal="true" className="rental-report-dialog"><form className="rental-form" onSubmit={report}><h2>Жалоба</h2><label>Причина<select name="reason"><option value="fraud">Мошенничество</option><option value="fake_info">Недостоверная информация</option><option value="spam">Спам</option><option value="terms_violation">Нарушение условий</option><option value="other">Другое</option></select></label><label>Описание<textarea required name="description" /></label><button className="primary-button">Отправить</button><button type="button" className="secondary-button" onClick={() => setReportOpen(false)}>Отмена</button></form></section></div>}
    {notice && <p role="status" className="analytics-message">{notice}</p>}
  </div>;
}
