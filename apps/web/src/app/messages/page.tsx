"use client";

import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { FormEvent, Suspense, useCallback, useEffect, useRef, useState } from "react";
import { Send } from "lucide-react";
import { useAuth } from "@/components/auth-provider";

type User = { id: number; full_name: string; avatar_url?: string | null };
type Message = { id: number; sender_id: number; body: string; created_at: string; read_at?: string | null };
type Conversation = { id: number; other_user: User; listing?: { id: number; title: string } | null; last_message?: Message | null; unread_count: number };
const API = (process.env.NEXT_PUBLIC_API_BASE_URL || "http://127.0.0.1:8000").replace(/\/$/, "");
const avatarUrl = (url: string) => url.startsWith("http") ? url : `${API}${url.startsWith("/") ? "" : "/"}${url}`;

function MessagesContent() {
  const { user, loading: authLoading, request, token } = useAuth();
  const search = useSearchParams();
  const [conversations, setConversations] = useState<Conversation[]>([]);
  const [selectedId, setSelectedId] = useState<number | null>(null);
  const [messages, setMessages] = useState<Message[]>([]);
  const [text, setText] = useState("");
  const [loading, setLoading] = useState(true);
  const [sending, setSending] = useState(false);
  const [connected, setConnected] = useState(false);
  const [error, setError] = useState("");
  const listRef = useRef<HTMLDivElement>(null);
  const selectedIdRef = useRef<number | null>(null);

  const loadConversations = useCallback(async () => {
    const response = await request("/api/messages/conversations");
    if (!response.ok) throw new Error("Не удалось загрузить переписки.");
    const rows = await response.json() as Conversation[];
    setConversations(rows);
    const wanted = Number(search.get("conversation"));
    setSelectedId((current) => rows.some((item) => item.id === wanted) ? wanted : current && rows.some((item) => item.id === current) ? current : rows[0]?.id ?? null);
  }, [request, search]);

  const loadMessages = useCallback(async (id: number) => {
    const response = await request(`/api/messages/conversations/${id}`);
    if (!response.ok) throw new Error("Не удалось загрузить сообщения.");
    const data = await response.json() as { messages: Message[] };
    setMessages(data.messages);
    await loadConversations();
  }, [loadConversations, request]);

  useEffect(() => { selectedIdRef.current = selectedId; }, [selectedId]);
  const loadMessagesRef = useRef(loadMessages);
  const loadConversationsRef = useRef(loadConversations);
  useEffect(() => { loadMessagesRef.current = loadMessages; loadConversationsRef.current = loadConversations; }, [loadConversations, loadMessages]);

  useEffect(() => {
    if (!user) return;
    let live = true;
    void loadConversations().catch((cause) => { if (live) setError(cause instanceof Error ? cause.message : "Ошибка загрузки переписок."); }).finally(() => { if (live) setLoading(false); });
    return () => { live = false; };
  }, [loadConversations, user]);

  useEffect(() => {
    if (!user || !selectedId) { setMessages([]); return; }
    void loadMessages(selectedId).catch((cause) => setError(cause instanceof Error ? cause.message : "Ошибка загрузки сообщений."));
  }, [loadMessages, selectedId, user]);

  useEffect(() => {
    if (!token || !user) return;
    let socket: WebSocket | null = null;
    let timer: number | undefined;
    let closed = false;
    const connect = () => {
      const wsBase = API.replace(/^http/, "ws");
      socket = new WebSocket(`${wsBase}/api/messages/ws?token=${encodeURIComponent(token)}`);
      socket.onopen = () => setConnected(true);
      socket.onclose = () => { setConnected(false); if (!closed) timer = window.setTimeout(connect, 2500); };
      socket.onerror = () => socket?.close();
      socket.onmessage = (event) => {
        try {
          const payload = JSON.parse(event.data) as { type: string; message?: Message & { conversation_id: number } };
          if (payload.type === "message" && payload.message) {
            if (payload.message.conversation_id === selectedIdRef.current) void loadMessagesRef.current(payload.message.conversation_id);
            else void loadConversationsRef.current();
          }
        } catch { /* ignore malformed event */ }
      };
    };
    connect();
    return () => { closed = true; if (timer) window.clearTimeout(timer); socket?.close(); };
  }, [token, user]);

  useEffect(() => { listRef.current?.scrollTo({ top: listRef.current.scrollHeight, behavior: "smooth" }); }, [messages]);

  async function send(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!selectedId || !text.trim() || sending) return;
    setSending(true); setError("");
    try {
      const response = await request(`/api/messages/conversations/${selectedId}/messages`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ body: text.trim() }) });
      if (!response.ok) throw new Error("Не удалось отправить сообщение.");
      const message = await response.json() as Message;
      setMessages((current) => current.some((item) => item.id === message.id) ? current : [...current, message]);
      setText(""); await loadConversations();
    } catch (cause) { setError(cause instanceof Error ? cause.message : "Ошибка отправки."); }
    finally { setSending(false); }
  }

  if (authLoading || loading) return <div className="workspace"><p role="status">Загружаем переписки…</p></div>;
  if (!user) return <div className="workspace"><p>Войдите, чтобы открыть сообщения.</p><Link className="primary-button" href="/login?next=%2Fmessages">Войти</Link></div>;
  const active = conversations.find((item) => item.id === selectedId);
  return <div className="workspace messages-workspace">
    <header className="page-heading"><div><p className="eyebrow">АРЕНДА УЛЬЕВ</p><h1>Сообщения</h1></div><span className={`chat-connection ${connected ? "chat-online" : ""}`}><i />{connected ? "В сети" : "Подключаемся"}</span></header>
    {error && <p className="notice notice-error" role="alert">{error}</p>}
    <section className="messages-layout" aria-label="Переписки">
      <nav className="conversation-list" aria-label="Список переписок">{conversations.length ? <><h2>Переписки</h2>{conversations.map((item) => <button type="button" key={item.id} className={`conversation-row${selectedId === item.id ? " conversation-active" : ""}`} onClick={() => setSelectedId(item.id)}><span className="conversation-avatar">{item.other_user.avatar_url ? <img src={avatarUrl(item.other_user.avatar_url)} alt="" /> : item.other_user.full_name.slice(0, 1).toLocaleUpperCase("ru-RU")}</span><span className="conversation-copy"><strong>{item.other_user.full_name}</strong><small>{item.listing?.title || item.last_message?.body || "Новая переписка"}</small></span>{item.unread_count > 0 && <span className="conversation-unread">{item.unread_count}</span>}</button>)}</> : <div className="messages-empty"><strong>Переписок пока нет</strong><span>Напишите владельцу из объявления, чтобы начать разговор.</span><Link href="/rentals">Открыть объявления</Link></div>}</nav>
      <section className="chat-panel" aria-label={active ? `Переписка с ${active.other_user.full_name}` : "Переписка не выбрана"}>
        {active ? <><header className="chat-header"><Link href={`/users/${active.other_user.id}`} className="chat-person"><span className="conversation-avatar">{active.other_user.avatar_url ? <img src={avatarUrl(active.other_user.avatar_url)} alt="" /> : active.other_user.full_name.slice(0, 1).toLocaleUpperCase("ru-RU")}</span><span><strong>{active.other_user.full_name}</strong><small>{active.listing?.title || "Объявление пасеки"}</small></span></Link></header>
          <div className="chat-messages" ref={listRef} aria-live="polite">{messages.map((message) => <article key={message.id} className={`chat-bubble${message.sender_id === user.id ? " chat-bubble-mine" : ""}`}><p>{message.body}</p><time>{new Intl.DateTimeFormat("ru-RU", { hour: "2-digit", minute: "2-digit" }).format(new Date(message.created_at))}</time></article>)}</div>
          <form className="chat-compose" onSubmit={send}><label className="sr-only" htmlFor="chat-message">Сообщение</label><textarea id="chat-message" rows={2} maxLength={4000} value={text} onChange={(event) => setText(event.target.value)} placeholder="Напишите сообщение" onKeyDown={(event) => { if (event.key === "Enter" && !event.shiftKey) { event.preventDefault(); event.currentTarget.form?.requestSubmit(); } }} /><button className="primary-button" type="submit" aria-label="Отправить сообщение" disabled={sending || !text.trim()}><Send size={17} aria-hidden="true" /></button></form>
        </> : <div className="chat-placeholder"><strong>Выберите переписку</strong><span>Сообщения и ответы сохраняются в аккаунте.</span></div>}
      </section>
    </section>
  </div>;
}

export default function MessagesPage() { return <Suspense fallback={<div className="workspace">Загружаем…</div>}><MessagesContent /></Suspense>; }
