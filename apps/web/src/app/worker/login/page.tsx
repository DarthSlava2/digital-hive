"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { LockKeyhole, UserRound } from "lucide-react";
import { useAuth, type UserProfile } from "@/components/auth-provider";

export default function WorkerLoginPage() {
  if (typeof window !== "undefined") window.location.replace(process.env.NEXT_PUBLIC_WORKER_PORTAL_URL || "http://localhost:3002");
  const { request, login, user, loading } = useAuth(); const router = useRouter();
  const [form, setForm] = useState({ login: "", password: "" }); const [error, setError] = useState(""); const [busy, setBusy] = useState(false);
  if (!loading && user) { router.replace(user.role === "worker" ? "/worker" : "/profile"); return null; }
  async function submit(event: React.FormEvent) { event.preventDefault(); setBusy(true); setError(""); const response = await request("/api/auth/worker", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(form) }); if (!response.ok) { setError("Неверный логин или пароль."); setBusy(false); return; } const result = await response.json() as { access_token: string; user: UserProfile }; await login(result.access_token, { ...result.user, role: "worker" }); router.replace("/worker"); setBusy(false); }
  return <div className="auth-screen"><section className="auth-card" aria-labelledby="worker-login-title"><Link href="/" className="auth-brand"><span>Ц</span><strong>Цифровой улей</strong></Link><div className="auth-heading"><p className="eyebrow">КАБИНЕТ РАБОТНИКА</p><h1 id="worker-login-title">Войти на пасеку</h1><p>Используйте логин и пароль, которые выдал владелец пасеки.</p></div>{error && <div className="notice notice-error" role="alert">{error}</div>}<form className="auth-form" onSubmit={submit}><label>Логин<span className="auth-input"><UserRound size={17} aria-hidden="true" /><input required autoComplete="username" value={form.login} onChange={(e) => setForm({ ...form, login: e.target.value })} /></span></label><label>Пароль<span className="auth-input"><LockKeyhole size={17} aria-hidden="true" /><input required type="password" autoComplete="current-password" value={form.password} onChange={(e) => setForm({ ...form, password: e.target.value })} /></span></label><button className="primary-button auth-submit" disabled={busy}>{busy ? "Входим…" : "Войти в кабинет"}</button></form><p className="auth-switch"><Link href="/login">Вход владельца пасеки</Link></p></section></div>;
}
