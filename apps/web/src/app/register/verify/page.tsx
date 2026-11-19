"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useEffect, useState } from "react";
import { ArrowLeft, MailCheck } from "lucide-react";
import { useAuth } from "@/components/auth-provider";

function RegisterVerifyForm() {
  const { request, login } = useAuth(); const router = useRouter(); const params = useSearchParams(); const email = params.get("email") || ""; const next = params.get("next") || "/profile";
  const [code, setCode] = useState(""); const [error, setError] = useState(""); const [busy, setBusy] = useState(false);
  useEffect(() => { if (!email) router.replace(`/register?next=${encodeURIComponent(next)}`); }, [email, next, router]);
  async function verify(event: React.FormEvent<HTMLFormElement>) { event.preventDefault(); setBusy(true); setError(""); try { const response = await request("/api/auth/register/verify", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ email, code }) }); if (!response.ok) { const payload = await response.json().catch(() => null) as { detail?: string } | null; throw new Error(payload?.detail || "Неверный или просроченный код."); } const result = await response.json() as { access_token: string; device_token?: string; user: Parameters<typeof login>[1] }; if (result.device_token) localStorage.setItem("digital-hive-device-token", result.device_token); await login(result.access_token, result.user); router.replace(next); } catch (cause) { setError(cause instanceof Error ? cause.message : "Не удалось подтвердить регистрацию."); } finally { setBusy(false); } }
  return <div className="auth-screen"><section className="auth-card" aria-labelledby="register-verify-title"><Link href={`/register?next=${encodeURIComponent(next)}`} className="auth-back auth-back-top"><ArrowLeft size={16} aria-hidden="true" />Изменить данные</Link><div className="auth-icon"><MailCheck size={24} aria-hidden="true" /></div><div className="auth-heading"><p className="eyebrow">ПОДТВЕРЖДЕНИЕ EMAIL</p><h1 id="register-verify-title">Остался один шаг</h1><p>Введите код из письма, отправленного на <strong>{email}</strong>.</p></div>{error && <div className="notice notice-error" role="alert">{error}</div>}<form className="auth-form" onSubmit={verify}><label>Код подтверждения<input className="auth-code-input" required inputMode="numeric" autoComplete="one-time-code" minLength={6} maxLength={6} value={code} onChange={(event) => setCode(event.target.value.replace(/\D/g, ""))} placeholder="000000" /></label><button className="primary-button auth-submit" disabled={busy || code.length !== 6}>{busy ? "Создаём аккаунт…" : "Подтвердить и войти"}</button></form></section></div>;
}

export default function RegisterVerifyPage() { return <Suspense fallback={<div className="auth-screen"><div className="auth-card">Загрузка…</div></div>}><RegisterVerifyForm /></Suspense>; }
