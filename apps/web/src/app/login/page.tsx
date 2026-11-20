"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useState } from "react";
import { Eye, EyeOff, LockKeyhole, Mail } from "lucide-react";
import { useAuth } from "@/components/auth-provider";

function LoginForm() {
  const { request, login, user, loading } = useAuth();
  const router = useRouter();
  const params = useSearchParams();
  const next = params.get("next") || "/profile";
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [moderatorMode, setModeratorMode] = useState(false);
  const [moderatorUsername, setModeratorUsername] = useState("moderator");
  const [moderatorPassword, setModeratorPassword] = useState("");

  if (!loading && user) { router.replace("/profile"); return null; }

  async function submit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault(); setBusy(true); setError("");
    try {
      const response = await request("/api/auth/login", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ email: email.trim(), password }) });
      if (!response.ok) { const payload = await response.json().catch(() => null) as { detail?: string } | null; throw new Error(payload?.detail || "Не удалось войти."); }
      const result = await response.json() as { access_token: string; device_token?: string; user: Parameters<typeof login>[1] };
      if (result.device_token) localStorage.setItem("digital-hive-device-token", result.device_token);
      await login(result.access_token, result.user);
      router.replace(next);
    } catch (cause) { setError(cause instanceof Error ? cause.message : "Не удалось войти. Проверьте данные."); }
    finally { setBusy(false); }
  }

  async function moderatorLogin(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault(); setBusy(true); setError("");
    try {
      const response = await request("/api/auth/moderator", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ username: moderatorUsername, password: moderatorPassword }) });
      if (!response.ok) throw new Error("Не удалось войти как модератор.");
      const result = await response.json() as { access_token: string; user: Parameters<typeof login>[1] };
      await login(result.access_token, result.user); router.replace("/admin");
    } catch (cause) { setError(cause instanceof Error ? cause.message : "Не удалось войти как модератор."); }
    finally { setBusy(false); }
  }

  return <div className="auth-screen"><section className="auth-card" aria-labelledby="login-title">
    <Link href="/" className="auth-brand"><span>Ц</span><strong>Цифровой улей</strong></Link>
    <div className="auth-heading"><p className="eyebrow">ЛИЧНЫЙ КАБИНЕТ</p><h1 id="login-title">Войти в аккаунт</h1><p>Следите за пасекой, общайтесь с владельцами и управляйте объявлениями.</p></div>
    {error && <div className="notice notice-error" role="alert">{error}</div>}
    {moderatorMode ? <form className="auth-form" onSubmit={moderatorLogin}><label>Логин<input required autoComplete="username" value={moderatorUsername} onChange={(event) => setModeratorUsername(event.target.value)} /></label><label>Пароль<input required type="password" autoComplete="current-password" value={moderatorPassword} onChange={(event) => setModeratorPassword(event.target.value)} /></label><button className="primary-button auth-submit" disabled={busy}>{busy ? "Входим…" : "Войти как модератор"}</button></form> : <form className="auth-form" onSubmit={submit}><label>Email<span className="auth-input"><Mail size={17} aria-hidden="true" /><input required type="email" autoComplete="email" maxLength={254} value={email} onChange={(event) => setEmail(event.target.value)} placeholder="you@example.com" /></span></label><label>Пароль<span className="auth-input"><LockKeyhole size={17} aria-hidden="true" /><input required type={showPassword ? "text" : "password"} autoComplete="current-password" minLength={8} maxLength={128} value={password} onChange={(event) => setPassword(event.target.value)} placeholder="Введите пароль" /><button type="button" className="auth-password-toggle" onClick={() => setShowPassword((value) => !value)} aria-label={showPassword ? "Скрыть пароль" : "Показать пароль"}>{showPassword ? <EyeOff size={17} /> : <Eye size={17} />}</button></span></label><button className="primary-button auth-submit" disabled={busy}>{busy ? "Проверяем…" : "Войти"}</button></form>}
    {!moderatorMode && <p className="auth-switch">Нет аккаунта? <Link href={`/register?next=${encodeURIComponent(next)}`}>Зарегистрироваться</Link></p>}
    <button type="button" className="auth-mode-toggle" onClick={() => { setModeratorMode((value) => !value); setError(""); }}>{moderatorMode ? "Войти как пользователь" : "Вход модератора"}</button>
    <Link className="auth-back" href={next === "/profile" ? "/" : next}>Вернуться назад</Link>
  </section></div>;
}

export default function LoginPage() { return <Suspense fallback={<div className="auth-screen"><div className="auth-card">Загрузка…</div></div>}><LoginForm /></Suspense>; }
