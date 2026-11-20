"use client";

import { FormEvent, useCallback, useEffect, useRef, useState } from "react";
import { Bot, Send, Trash2, X } from "lucide-react";
import ReactMarkdown from "react-markdown";
import rehypeSanitize from "rehype-sanitize";
import { usePathname } from "next/navigation";
import { useApiaries } from "@/components/apiary-provider";
import { useAuth } from "@/components/auth-provider";

type Message = { id: number | string; role: "user" | "assistant"; content: string; created_at?: string };
const quickPrompts = ["Дай полную сводку по пасеке", "Какие ульи требуют срочного осмотра?", "Оцени погоду и риски обработки пестицидами", "Проверь заряд датчиков и активные тревоги"];
const dashboardPaths = ["/", "/analytics", "/alerts", "/tasks", "/journal", "/apiary", "/risks"];

function readMessages(value: unknown): Message[] {
  const items = Array.isArray(value) ? value : (value as { messages?: unknown[] } | null)?.messages;
  if (!Array.isArray(items)) return [];
  return items.flatMap((item, index) => {
    if (!item || typeof item !== "object") return [];
    const message = item as Record<string, unknown>;
    const role = message.role === "user" ? "user" : message.role === "assistant" ? "assistant" : null;
    const content = typeof message.content === "string" ? message.content : typeof message.message === "string" ? message.message : null;
    return role && content !== null ? [{ id: typeof message.id === "number" || typeof message.id === "string" ? message.id : index, role, content, created_at: typeof message.created_at === "string" ? message.created_at : undefined }] : [];
  });
}

export function BeekeepingAssistant() {
  const pathname = usePathname();
  const { selectedApiary } = useApiaries();
  const { request, user } = useAuth();
  const [open, setOpen] = useState(false);
  const [messages, setMessages] = useState<Message[]>([]);
  const [text, setText] = useState("");
  const [loading, setLoading] = useState(false);
  const [sending, setSending] = useState(false);
  const [error, setError] = useState("");
  const [contextSummary, setContextSummary] = useState<{ hives_count: number; active_alerts: number } | null>(null);
  const listRef = useRef<HTMLDivElement>(null);
  const visible = dashboardPaths.some((path) => path === "/" ? pathname === path : pathname === path || pathname.startsWith(`${path}/`));

  useEffect(() => {
    if (user) return;
    setOpen(false);
    setMessages([]);
    setText("");
  }, [user]);

  const loadHistory = useCallback(async (apiaryId: number, signal?: AbortSignal) => {
    setLoading(true);
    setError("");
    try {
      const response = await request(`/api/ai/chat?apiary_id=${apiaryId}`, { signal });
      if (!response.ok) throw new Error(response.status === 404 ? "Ассистент пока недоступен." : "Не удалось загрузить историю диалога.");
      setMessages(readMessages(await response.json()));
    } catch (cause) {
      if (cause instanceof DOMException && cause.name === "AbortError") return;
      setError(cause instanceof Error ? cause.message : "Не удалось загрузить историю диалога.");
      setMessages([]);
    } finally {
      if (!signal?.aborted) setLoading(false);
    }
  }, [request]);

  useEffect(() => {
    if (!open || !selectedApiary) { setMessages([]); return; }
    const controller = new AbortController();
    void loadHistory(selectedApiary.id, controller.signal);
    void request(`/api/apiaries/${selectedApiary.id}`).then(async (response) => {
      if (!response.ok) return;
      const data = await response.json() as { hives?: unknown[]; happiness?: unknown[] };
      setContextSummary({ hives_count: data.hives?.length ?? 0, active_alerts: 0 });
    }).catch(() => setContextSummary(null));
    return () => controller.abort();
  }, [open, selectedApiary, loadHistory, request]);

  useEffect(() => { listRef.current?.scrollTo({ top: listRef.current.scrollHeight, behavior: "smooth" }); }, [messages, loading]);

  async function sendMessage(value: string) {
    const content = value.trim();
    if (!content || !selectedApiary || sending) return;
    setSending(true);
    setError("");
    setText("");
    setMessages((current) => [...current, { id: `pending-${Date.now()}`, role: "user", content }]);
    try {
      const response = await request("/api/ai/chat", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ apiary_id: selectedApiary.id, message: content }) });
      if (!response.ok) throw new Error(response.status === 404 ? "Помощник пока недоступен." : response.status === 429 ? "Слишком много запросов. Попробуйте позже." : response.status === 503 ? "Помощник временно недоступен." : "Не удалось отправить сообщение. Попробуйте ещё раз.");
      const result: unknown = await response.json();
      const returned = readMessages(result);
      if (returned.length) setMessages(returned);
      else {
        const answer = result && typeof result === "object" ? (result as Record<string, unknown>).answer ?? (result as Record<string, unknown>).response ?? (result as Record<string, unknown>).reply ?? (result as Record<string, unknown>).content : null;
        if (typeof answer === "string") setMessages((current) => [...current, { id: `reply-${Date.now()}`, role: "assistant", content: answer }]);
        else await loadHistory(selectedApiary.id);
      }
    } catch (cause) {
      setMessages((current) => current.filter((item) => !String(item.id).startsWith("pending-")));
      setText(content);
      setError(cause instanceof Error ? cause.message : "Не удалось отправить сообщение. Попробуйте ещё раз.");
    } finally { setSending(false); }
  }

  async function clearHistory() {
    if (!selectedApiary || sending) return;
    setLoading(true);
    setError("");
    try {
      const response = await request(`/api/ai/chat?apiary_id=${selectedApiary.id}`, { method: "DELETE" });
      if (!response.ok) throw new Error("Не удалось очистить историю диалога.");
      setMessages([]);
    } catch (cause) { setError(cause instanceof Error ? cause.message : "Не удалось очистить историю диалога."); }
    finally { setLoading(false); }
  }

  function submit(event: FormEvent<HTMLFormElement>) { event.preventDefault(); void sendMessage(text); }
  if (!visible) return null;

  return <>
    {!open && <button className="assistant-launcher" type="button" aria-label="Открыть помощника пчеловода" onClick={() => setOpen(true)}><Bot size={21} aria-hidden="true" /><span>Помощник</span></button>}
    {open && <section className="assistant-panel" aria-label="ИИ-помощник пчеловода">
      <header className="assistant-header"><div className="assistant-title"><span className="assistant-mark"><Bot size={19} /></span><div><strong>Помощник пчеловода</strong><span>{selectedApiary ? `${selectedApiary.name} • ${contextSummary?.hives_count ?? "…"} ульев • ${contextSummary?.active_alerts ?? "…"} тревог` : "Пасека не выбрана"}</span></div></div><div className="assistant-tools"><button type="button" aria-label="Очистить историю" title="Очистить историю" disabled={!messages.length || loading || sending} onClick={() => void clearHistory()}><Trash2 size={17} /></button><button type="button" aria-label="Закрыть помощника" onClick={() => setOpen(false)}><X size={19} /></button></div></header>
      <div className="assistant-messages" ref={listRef} aria-live="polite" aria-busy={loading || sending}>
        {!selectedApiary ? <p className="assistant-empty">Сначала выберите пасеку.</p> : loading ? <p className="assistant-status">Загружаем историю…</p> : messages.length ? messages.map((message) => <article className={`assistant-message assistant-message-${message.role}`} key={message.id}><span>{message.role === "user" ? "Вы" : "Помощник"}</span>{message.role === "assistant" ? <div className="assistant-message-content"><ReactMarkdown rehypePlugins={[rehypeSanitize]}>{message.content}</ReactMarkdown></div> : <p>{message.content}</p>}</article>) : <div className="assistant-welcome"><span className="assistant-mark"><Bot size={23} /></span><strong>Чем помочь на пасеке?</strong><p>Задайте вопрос о состоянии пчёл или работе пасеки.</p></div>}
        {sending && <p className="assistant-status">Помощник готовит ответ…</p>}
      </div>
      {error && <p className="assistant-error" role="alert">{error}</p>}
      {selectedApiary && !loading && messages.length === 0 && <div className="assistant-prompts">{quickPrompts.map((prompt) => <button key={prompt} type="button" disabled={sending} onClick={() => void sendMessage(prompt)}>{prompt}</button>)}</div>}
      <form className="assistant-form" onSubmit={submit}><label className="sr-only" htmlFor="assistant-message">Ваш вопрос</label><textarea id="assistant-message" rows={2} value={text} onChange={(event) => setText(event.target.value)} onKeyDown={(event) => { if (event.key === "Enter" && !event.shiftKey) { event.preventDefault(); void sendMessage(text); } }} placeholder="Напишите вопрос…" disabled={!selectedApiary || sending} /><button type="submit" aria-label="Отправить сообщение" title="Отправить" disabled={!text.trim() || !selectedApiary || sending}><Send size={17} /></button></form>
    </section>}
  </>;
}
