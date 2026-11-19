"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { ChevronDown, Plus, X } from "lucide-react";

type Apiary = { id: number; name: string; region: string };
type Hive = { id: number; apiary_id: number; number: number };
type Entry = { id: number; hive_id: number; ts: string; kind: string; text: string; data: Record<string, unknown>; author: string };
type Kind = "inspection" | "feeding" | "treatment" | "auto" | "note";

const API_BASE = (process.env.NEXT_PUBLIC_API_BASE_URL || "http://127.0.0.1:8000").replace(/\/$/, "");
const LOCAL_DEMO = process.env.NODE_ENV === "development";
const formats: Record<Kind, { label: string; title: string; template: string }> = {
  inspection: { label: "Осмотр", title: "Осмотр улья", template: "Сила семьи:\nРасплод:\nЗапасы корма:\nСостояние матки:\n" },
  feeding: { label: "Подкормка", title: "Подкормка", template: "Тип корма:\nКоличество:\n" },
  treatment: { label: "Обработка", title: "Обработка семьи", template: "Препарат:\nДозировка:\nСпособ применения:\n" },
  auto: { label: "Автоматически", title: "Автоматическая запись", template: "" },
  note: { label: "Заметка", title: "Заметка", template: "" },
};
const dateFormatter = new Intl.DateTimeFormat("ru-RU", { day: "numeric", month: "long", year: "numeric" });
const timeFormatter = new Intl.DateTimeFormat("ru-RU", { hour: "2-digit", minute: "2-digit" });

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const headers = new Headers(init?.headers);
  if (LOCAL_DEMO) headers.set("X-Demo-Seed", "true");
  const response = await fetch(`${API_BASE}${path}`, { cache: "no-store", ...init, headers });
  if (!response.ok) throw new Error(`HTTP ${response.status}`);
  return response.json() as Promise<T>;
}

export default function JournalPage() {
  const [apiaries, setApiaries] = useState<Apiary[]>([]);
  const [hives, setHives] = useState<Hive[]>([]);
  const [apiaryId, setApiaryId] = useState("");
  const [hiveId, setHiveId] = useState("");
  const [entries, setEntries] = useState<Entry[]>([]);
  const [kind, setKind] = useState<Kind>("inspection");
  const [text, setText] = useState(formats.inspection.template);
  const [author, setAuthor] = useState("");
  const [saving, setSaving] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [success, setSuccess] = useState("");
  const [filterKind, setFilterKind] = useState<Kind | "all">("all");
  const [voiceOpen, setVoiceOpen] = useState(false);
  const [composeOpen, setComposeOpen] = useState(false);
  const [recording, setRecording] = useState(false);
  const [voiceError, setVoiceError] = useState("");
  const mediaRecorder = useRef<MediaRecorder | null>(null);
  const [voiceChunks, setVoiceChunks] = useState<Blob[]>([]);

  const loadEntries = useCallback(async (id = hiveId) => {
    if (!id) { setLoading(false); setEntries([]); return; }
    setLoading(true);
    try { setEntries(await request<Entry[]>(`/api/journal?hive_id=${id}`)); setError(""); }
    catch { setError("Не удалось загрузить журнал."); }
    finally { setLoading(false); }
  }, [hiveId]);

  useEffect(() => {
    let cancelled = false;
    request<Apiary[]>("/api/apiaries").then(async (items) => {
      if (cancelled) return;
      setApiaries(items);
      if (!items[0]) { setLoading(false); return; }
      setApiaryId(String(items[0].id));
      const hiveItems = await request<Hive[]>(`/api/apiaries/${items[0].id}/hives`);
      if (cancelled) return;
      setHives(hiveItems);
      if (hiveItems[0]) setHiveId(String(hiveItems[0].id));
      else setLoading(false);
    }).catch(() => { if (!cancelled) { setError("Не удалось загрузить пасеки."); setLoading(false); } });
    return () => { cancelled = true; };
  }, []);
  useEffect(() => { if (hiveId) void loadEntries(hiveId); }, [hiveId, loadEntries]);

  const visibleEntries = useMemo(() => filterKind === "all" ? entries : entries.filter((entry) => entry.kind === filterKind), [entries, filterKind]);
  const groupedEntries = useMemo(() => visibleEntries.reduce<{ date: string; entries: Entry[] }[]>((groups, entry) => {
    const label = dateFormatter.format(new Date(entry.ts));
    const existing = groups[groups.length - 1];
    if (existing?.date === label) existing.entries.push(entry);
    else groups.push({ date: label, entries: [entry] });
    return groups;
  }, []), [visibleEntries]);

  async function changeApiary(id: string) {
    setApiaryId(id); setHiveId(""); setEntries([]); setLoading(true);
    try { const data = await request<Hive[]>(`/api/apiaries/${id}/hives`); setHives(data); if (data[0]) setHiveId(String(data[0].id)); else setLoading(false); }
    catch { setError("Не удалось загрузить ульи."); setLoading(false); }
  }

  async function submit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!hiveId) return;
    setSaving(true); setError(""); setSuccess("");
    try {
      const entry = await request<Entry>("/api/journal", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ hive_id: Number(hiveId), kind, text: text.trim(), author: author.trim() || "Пасечник" }) });
      setEntries((current) => [entry, ...current]);
      setText(""); setSuccess("Запись добавлена в журнал."); setComposeOpen(false);
    } catch { setError("Не удалось сохранить запись."); }
    finally { setSaving(false); }
  }

  async function toggleRecording() {
    if (recording) { mediaRecorder.current?.stop(); setRecording(false); return; }
    if (!navigator.mediaDevices?.getUserMedia || typeof MediaRecorder === "undefined") { setVoiceError("Запись звука не поддерживается этим браузером."); return; }
    try {
      setVoiceError(""); setVoiceChunks([]);
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      const recorder = new MediaRecorder(stream); mediaRecorder.current = recorder;
      const chunks: Blob[] = [];
      recorder.ondataavailable = (event) => { if (event.data.size) chunks.push(event.data); };
      recorder.onstop = async () => {
        stream.getTracks().forEach((track) => track.stop()); setVoiceChunks(chunks);
        if (!chunks.length || !hiveId) return;
        const form = new FormData(); form.set("hive_id", hiveId); form.set("audio", new Blob(chunks, { type: recorder.mimeType || "audio/webm" }), "voice.webm");
        try { const response = await fetch(`${API_BASE}/api/voice`, { method: "POST", body: form, headers: LOCAL_DEMO ? { "X-Demo-Seed": "true" } : undefined }); if (!response.ok) throw new Error(`HTTP ${response.status}`); setVoiceOpen(false); await loadEntries(); }
        catch { setVoiceError("Не удалось распознать и сохранить запись."); }
      };
      recorder.start(); setRecording(true);
    } catch { setVoiceError("Нет доступа к микрофону. Разрешите запись в настройках браузера."); }
  }

  return <div className="workspace journal-workspace">
    <header className="page-heading"><div><p className="eyebrow">ПАСЕКА / НАБЛЮДЕНИЯ</p><h1>Журнал</h1></div><span className="workspace-tag">{entries.length} записей</span></header>
    <div className="selectors journal-selectors"><label>Пасека<select value={apiaryId} onChange={(event) => void changeApiary(event.target.value)} disabled={!apiaries.length}>{apiaries.map((item) => <option key={item.id} value={item.id}>{item.name} · {item.region}</option>)}{!apiaries.length && <option value="">Нет доступных пасек</option>}</select></label><label>Улей<select value={hiveId} onChange={(event) => setHiveId(event.target.value)} disabled={!hives.length}>{hives.map((item) => <option key={item.id} value={item.id}>Улей № {item.number}</option>)}{!hives.length && <option value="">Нет ульев</option>}</select></label></div>
    {error && <div className="notice notice-error" role="alert">{error}<button type="button" onClick={() => void loadEntries()}>Повторить</button></div>}
    <div className="journal-compose-trigger"><div><p className="section-kicker">ЖУРНАЛ ПАСЕКИ</p><span>Добавляйте осмотры, подкормки и обработки</span></div><button className="primary-button" type="button" aria-expanded={composeOpen} aria-controls="journal-compose-panel" onClick={() => setComposeOpen((open) => !open)}>{composeOpen ? <X size={17} /> : <Plus size={17} />}{composeOpen ? "Закрыть" : "Новая запись"}<ChevronDown className={composeOpen ? "compose-chevron compose-chevron-open" : "compose-chevron"} size={16} /></button></div>
    {composeOpen && <section id="journal-compose-panel" className="journal-compose" aria-labelledby="compose-title"><div className="journal-compose-heading"><div><p className="section-kicker">НОВАЯ ЗАПИСЬ</p><h2 id="compose-title">Добавить наблюдение</h2></div><button className="secondary-button" type="button" onClick={() => { setVoiceError(""); setVoiceOpen(true); }}>Голосовой ввод</button></div>
      <form onSubmit={submit}><fieldset className="journal-templates"><legend>Шаблон</legend>{(Object.keys(formats) as Kind[]).map((item) => <button type="button" key={item} className={kind === item ? "template-active" : ""} aria-pressed={kind === item} onClick={() => { setKind(item); setText(formats[item].template); }}>{formats[item].label}</button>)}</fieldset>
        <label className="journal-text-label">Запись<textarea required minLength={1} maxLength={4000} rows={5} value={text} onChange={(event) => setText(event.target.value)} placeholder="Опишите наблюдение…" /></label>
        <div className="journal-form-footer"><label>Автор<input maxLength={120} value={author} onChange={(event) => setAuthor(event.target.value)} placeholder="Пасечник" /></label><button className="primary-button" type="submit" disabled={saving || !hiveId || !text.trim()}>{saving ? "Сохраняем…" : "Добавить запись"}</button></div>
      </form>
      {success && <p className="journal-success" role="status">{success}</p>}
    </section>}
    {voiceOpen && <div className="dialog-backdrop" role="presentation" onMouseDown={(event) => { if (event.target === event.currentTarget && !recording) setVoiceOpen(false); }}><section className="voice-dialog" role="dialog" aria-modal="true" aria-labelledby="voice-title"><h2 id="voice-title">{recording ? "Слушаю..." : "Голосовая запись"}</h2><div className={`voice-rings${recording ? " voice-rings-active" : ""}`} aria-hidden="true"><span /><span /><span /></div>{voiceChunks.length > 0 && <audio controls src={URL.createObjectURL(new Blob(voiceChunks))} />}{voiceError && <p role="alert">{voiceError}</p>}<div className="voice-controls"><button type="button" className="secondary-button" aria-label="Сбросить запись" title="Сбросить запись" onClick={() => { mediaRecorder.current?.stop(); setVoiceChunks([]); setVoiceError(""); }}>↺</button><button type="button" className="primary-button voice-mic" aria-label={recording ? "Остановить запись" : "Включить микрофон"} title={recording ? "Остановить запись" : "Включить микрофон"} onClick={() => void toggleRecording()}>{recording ? "■" : "🎙"}</button><button type="button" className="secondary-button" aria-label="Закрыть" title="Закрыть" onClick={() => { if (recording) mediaRecorder.current?.stop(); setRecording(false); setVoiceOpen(false); }}>×</button></div></section></div>}
    <section className="journal-history" aria-labelledby="journal-history-title"><div className="section-heading journal-history-heading"><h2 id="journal-history-title">История</h2><label>Тип<select value={filterKind} onChange={(event) => setFilterKind(event.target.value as Kind | "all")}><option value="all">Все записи</option>{(Object.keys(formats) as Kind[]).map((item) => <option key={item} value={item}>{formats[item].label}</option>)}</select></label></div>
      {loading ? <p className="analytics-message" aria-live="polite">Загружаем журнал…</p> : groupedEntries.length === 0 ? <p className="analytics-message">{entries.length ? "Записей этого типа пока нет." : "В журнале пока нет записей."}</p> : groupedEntries.map((group) => <div className="journal-day" key={group.date}><h3>{group.date}</h3>{group.entries.map((entry) => <article className="journal-entry" key={entry.id}><span className={`journal-kind journal-kind-${entry.kind}`} aria-hidden="true">{formats[entry.kind as Kind]?.label.slice(0, 1) ?? "З"}</span><div className="journal-entry-content"><div className="journal-entry-meta"><strong>{formats[entry.kind as Kind]?.label ?? entry.kind}</strong><time dateTime={entry.ts}>{timeFormatter.format(new Date(entry.ts))}</time></div><p>{entry.text}</p><span className="journal-author">{entry.author}</span></div></article>)}</div>)}
    </section>
  </div>;
}
