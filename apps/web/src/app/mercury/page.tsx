"use client";

import { useEffect, useState } from "react";

type Apiary = { id: number; name: string; region?: string };
type Vsd = { document_id: string; disclaimer?: string; [key: string]: unknown };
type Fields = {
  apiary_id: string; recipient: string; product_name: string; weight_kg: string;
  batch_number: string; production_date: string; expiry_date: string; examination_conclusion: string;
};

const API = (process.env.NEXT_PUBLIC_API_BASE_URL || "http://127.0.0.1:8000").replace(/\/$/, "");
const LOCAL_DEMO = process.env.NODE_ENV === "development";
const STORAGE_KEY = "mercury-vsd-session";
const initial: Fields = {
  apiary_id: "", recipient: "", product_name: "Мёд натуральный", weight_kg: "",
  batch_number: "", production_date: new Date().toISOString().slice(0, 10), expiry_date: "", examination_conclusion: "",
};

export default function MercuryPage() {
  const [fields, setFields] = useState(initial);
  const [apiaries, setApiaries] = useState<Apiary[]>([]);
  const [documents, setDocuments] = useState<Vsd[]>([]);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    try {
      const saved = sessionStorage.getItem(STORAGE_KEY);
      if (saved) setDocuments(JSON.parse(saved) as Vsd[]);
    } catch { setDocuments([]); }
    let cancelled = false;
    fetch(`${API}/api/apiaries`, { cache: "no-store", headers: LOCAL_DEMO ? { "X-Demo-Seed": "true" } : undefined })
      .then(async (response) => { if (!response.ok) throw new Error(); return response.json() as Promise<Apiary[]>; })
      .then((items) => {
        if (!cancelled) {
          setApiaries(items);
          if (items[0]) setFields((current) => ({ ...current, apiary_id: String(items[0].id) }));
        }
      })
      .catch(() => { if (!cancelled) setError("Не удалось загрузить список пасек. Проверьте подключение к API."); });
    return () => { cancelled = true; };
  }, []);

  function update(key: keyof Fields, value: string) { setFields((current) => ({ ...current, [key]: value })); }

  async function create(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault(); setError(""); setNotice(""); setLoading(true);
    try {
      const response = await fetch(`${API}/api/fgis/mercury/vsd`, {
        method: "POST", cache: "no-store", headers: { "Content-Type": "application/json", ...(LOCAL_DEMO ? { "X-Demo-Seed": "true" } : {}) },
        body: JSON.stringify({ ...fields, apiary_id: Number(fields.apiary_id), weight_kg: Number(fields.weight_kg) }),
      });
      if (!response.ok) throw new Error();
      const result = await response.json() as Vsd;
      if (!result.document_id) throw new Error();
      const next = [result, ...documents];
      setDocuments(next); sessionStorage.setItem(STORAGE_KEY, JSON.stringify(next));
      setNotice(`Документ ${result.document_id} оформлен в демонстрационном режиме.`);
    } catch { setError("Не удалось оформить ВСД. Проверьте данные и доступность API."); }
    finally { setLoading(false); }
  }

  async function download(documentId: string) {
    setError("");
    try {
      const response = await fetch(`${API}/api/fgis/mercury/vsd/${encodeURIComponent(documentId)}/pdf`, { cache: "no-store", headers: LOCAL_DEMO ? { "X-Demo-Seed": "true" } : undefined });
      if (!response.ok) throw new Error();
      const url = URL.createObjectURL(await response.blob());
      const anchor = document.createElement("a"); anchor.href = url; anchor.download = `vsd-${documentId}.pdf`;
      document.body.appendChild(anchor); anchor.click(); anchor.remove(); URL.revokeObjectURL(url);
    } catch { setError(`Не удалось скачать PDF документа ${documentId}.`); }
  }

  const controls: { key: keyof Fields; label: string; type?: string }[] = [
    { key: "recipient", label: "Получатель" }, { key: "product_name", label: "Наименование продукции" },
    { key: "weight_kg", label: "Масса партии, кг", type: "number" }, { key: "batch_number", label: "Номер партии" },
    { key: "production_date", label: "Дата выработки", type: "date" }, { key: "expiry_date", label: "Годен до", type: "date" },
    { key: "examination_conclusion", label: "Заключение экспертизы" },
  ];

  return <main className="workspace mercury-workspace">
    <header className="page-heading"><div><p className="eyebrow">ВЕТЕРИНАРНЫЕ ДОКУМЕНТЫ</p><h1>ВСД · Меркурий</h1></div><span className="workspace-tag">Демонстрационный режим</span></header>
    <aside className="mercury-disclaimer" role="note"><strong>Демонстрационная заглушка</strong><span>Документы формируются только для показа. Это неофициальный макет: сведения не передаются во ФГИС «Меркурий», документ не является ветеринарным сопроводительным документом.</span></aside>
    {error && <div className="notice notice-error" role="alert">{error}</div>}{notice && <div className="notice notice-success" role="status">{notice}</div>}
    <section className="mercury-section"><div className="mercury-section-heading"><div><p className="section-kicker">ОФОРМЛЕНИЕ</p><h2>Партия мёда</h2></div></div>
      <form className="mercury-form" onSubmit={create}>
        <label>Пасека<select required value={fields.apiary_id} onChange={(event) => update("apiary_id", event.target.value)}><option value="" disabled>Выберите пасеку</option>{apiaries.map((apiary) => <option key={apiary.id} value={apiary.id}>{apiary.name}{apiary.region ? ` · ${apiary.region}` : ""}</option>)}</select></label>
        {controls.map(({ key, label, type }) => <label key={key} className={key === "examination_conclusion" ? "mercury-wide" : ""}>{label}{key === "examination_conclusion" ? <textarea required value={fields[key]} onChange={(event) => update(key, event.target.value)} rows={3} /> : <input required type={type ?? "text"} min={type === "number" ? "0.01" : undefined} step={type === "number" ? "0.01" : undefined} value={fields[key]} onChange={(event) => update(key, event.target.value)} />}</label>)}
        <div className="mercury-form-actions"><button className="primary-button" type="submit" disabled={loading || !apiaries.length}>{loading ? "Оформление…" : "Оформить ВСД"}</button></div>
      </form>
    </section>
    <section className="mercury-section mercury-documents"><div className="mercury-section-heading"><div><p className="section-kicker">ТЕКУЩАЯ СЕССИЯ</p><h2>Оформленные документы <span className="mercury-count">{documents.length}</span></h2></div></div>
      {documents.length ? <div className="mercury-list">{documents.map((document, index) => <article className="mercury-document" key={`${document.document_id}-${index}`}><div><strong>ВСД № {document.document_id}</strong><p>{String(document.product_name ?? "Мёд")} · {String(document.weight_kg ?? "")} кг</p><small>{document.disclaimer ?? "Демонстрационный документ"}</small></div><button className="secondary-button" type="button" onClick={() => download(document.document_id)}>Скачать PDF</button></article>)}</div> : <p className="mercury-empty">В этой сессии документов пока нет.</p>}
    </section>
  </main>;
}
