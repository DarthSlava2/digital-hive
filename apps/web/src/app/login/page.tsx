"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useState } from "react";
import { useAuth } from "@/components/auth-provider";

function LoginForm() {
  const { request, login, user, loading } = useAuth();
  const router = useRouter();
  const params = useSearchParams();
  const [email, setEmail] = useState("");
  const [code, setCode] = useState("");
  const [requested, setRequested] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [moderatorMode, setModeratorMode] = useState(false);
  const [moderatorUsername, setModeratorUsername] = useState("moderator");
  const [moderatorPassword, setModeratorPassword] = useState("");

  if (!loading && user) { router.replace("/profile"); return null; }

  async function submitEmail(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault(); setBusy(true); setError("");
    try {
      const response = await request("/api/auth/request-code", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ email: email.trim() }) });
      if (!response.ok) throw new Error();
      const result = await response.json() as { requires_code: boolean; dev_code?: string; access_token?: string; user?: Parameters<typeof login>[1] };
      if (!result.requires_code && result.access_token) { await login(result.access_token, result.user); router.replace(params.get("next") || "/profile"); return; }
      setCode(result.dev_code || ""); setRequested(true);
    } catch { setError("Не удалось отправить код. Проверьте email и попробуйте снова."); }
    finally { setBusy(false); }
  }

  async function verify(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault(); setBusy(true); setError("");
    try {
      const response = await request("/api/auth/verify-code", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ email: email.trim(), code }) });
      if (!response.ok) throw new Error();
      const result = await response.json() as { access_token?: string; token?: string; user?: Parameters<typeof login>[1] };
      const accessToken = result.access_token || result.token;
      if (!accessToken) throw new Error();
      const deviceToken = (result as { device_token?: string }).device_token;
      if (deviceToken) localStorage.setItem("digital-hive-device-token", deviceToken);
      await login(accessToken, result.user);
      router.replace(params.get("next") || "/profile");
    } catch { setError("Код неверный или истёк. Запросите новый и попробуйте снова."); }
    finally { setBusy(false); }
  }

  async function moderatorLogin(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault(); setBusy(true); setError("");
    try {
      const response = await request("/api/auth/moderator", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ username: moderatorUsername, password: moderatorPassword }) });
      if (!response.ok) throw new Error();
      const result = await response.json() as { access_token: string; user: Parameters<typeof login>[1] };
      await login(result.access_token, result.user);
      router.replace("/admin");
    } catch { setError("Не удалось войти. Проверьте учётные данные и убедитесь, что запущен локальный сервер."); }
    finally { setBusy(false); }
  }

  return <div className="workspace auth-workspace"><header className="page-heading"><div><p className="eyebrow">ЦИФРОВОЙ УЛЕЙ</p><h1>Вход в аккаунт</h1></div></header>
    {error && <div className="notice notice-error" role="alert">{error}</div>}
    {moderatorMode ? <form className="auth-form" onSubmit={moderatorLogin}><label>Логин<input required autoComplete="username" value={moderatorUsername} onChange={(event) => setModeratorUsername(event.target.value)} /></label><label>Пароль<input required type="password" autoComplete="current-password" value={moderatorPassword} onChange={(event) => setModeratorPassword(event.target.value)} /></label><button className="primary-button" disabled={busy}>{busy ? "Входим…" : "Войти как модератор"}</button></form> : !requested ? <form className="auth-form" onSubmit={submitEmail}><label>Email<input required type="email" autoComplete="email" maxLength={254} value={email} onChange={(event) => setEmail(event.target.value)} /></label><button className="primary-button" disabled={busy}>{busy ? "Отправляем…" : "Получить код"}</button></form> : <form className="auth-form" onSubmit={verify}><p>Код отправлен на <strong>{email}</strong></p>{code && <p role="status">Код для локальной проверки: <strong>{code}</strong></p>}<label>Код из письма<input required inputMode="numeric" autoComplete="one-time-code" minLength={6} maxLength={6} value={code} onChange={(event) => setCode(event.target.value.replace(/\D/g, ""))} /></label><div className="auth-actions"><button className="primary-button" disabled={busy || code.length !== 6}>{busy ? "Проверяем…" : "Войти"}</button><button className="secondary-button" type="button" onClick={() => { setRequested(false); setCode(""); }}>Изменить email</button></div></form>}
    <button type="button" className="auth-mode-toggle" onClick={() => { setModeratorMode((value) => !value); setError(""); }}>{moderatorMode ? "Войти по email" : "Вход модератора"}</button>
    <p className="auth-back"><Link href={params.get("next") || "/rentals"}>Вернуться назад</Link></p>
  </div>;
}

export default function LoginPage() { return <Suspense fallback={<div className="workspace">Загрузка…</div>}><LoginForm /></Suspense>; }
