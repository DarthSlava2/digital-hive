"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { Minus, Plus, Pencil, Check } from "lucide-react";

type Apiary = { id: number; name: string; region: string };
type Hive = { id: number; apiary_id: number; number: number; scheme_x: number; scheme_y: number; frame_count: number; colony_strength: number; brood_frames: number; inspection_tags: string[]; queen_year: number | null; queen_mark: string | null; queen_breed: string | null };
type HiveProfile = Hive & { devices: { id:number; name:string; status:string; battery_percent:number }[]; photos: {id:number;url:string;title:string;captured_at:string}[]; audio: {id:number;url:string;title:string;captured_at:string}[] };
type HiveStatus = "ok" | "warn" | "critical" | "unknown";
type LoadState = "loading" | "ready" | "empty" | "error";

const API_BASE = (process.env.NEXT_PUBLIC_API_BASE_URL || "http://127.0.0.1:8000").replace(/\/$/, "");
const LOCAL_DEMO = process.env.NODE_ENV === "development";

async function request<T>(path: string): Promise<T> {
  const response = await fetch(`${API_BASE}${path}`, { cache: "no-store", headers: LOCAL_DEMO ? { "X-Demo-Seed": "true" } : undefined });
  if (!response.ok) throw new Error(`HTTP ${response.status}`);
  return response.json() as Promise<T>;
}

const statusLabels: Record<HiveStatus, string> = {
  ok: "В норме",
  warn: "Внимание",
  critical: "Тревога",
  unknown: "Нет данных",
};

export default function ApiaryPage() {
  const [apiaries, setApiaries] = useState<Apiary[]>([]);
  const [selectedId, setSelectedId] = useState("");
  const [hives, setHives] = useState<Hive[]>([]);
  const [statuses, setStatuses] = useState<Record<number, HiveStatus>>({});
  const [state, setState] = useState<LoadState>("loading");
  const [error, setError] = useState("");
  const [zoom, setZoom] = useState(1);
  const [editing, setEditing] = useState(false);
  const [positions, setPositions] = useState<Record<number, { x: number; y: number }>>({});
  const [profile, setProfile] = useState<HiveProfile | null>(null);
  const [profileHiveId, setProfileHiveId] = useState("");

  const loadHives = useCallback(async (id: string) => {
    setSelectedId(id);
    setHives([]);
    setStatuses({});
    if (!id) {
      setState("empty");
      return;
    }
    setState("loading");
    setError("");
    try {
      const items = await request<Hive[]>(`/api/apiaries/${id}/hives`);
      setHives(items);
      setState(items.length ? "ready" : "empty");
      const results = await Promise.all(items.map(async (hive) => {
        try {
          const summary = await request<{ status: Exclude<HiveStatus, "unknown"> }>(`/api/hives/${hive.id}/summary`);
          return [hive.id, summary.status] as const;
        } catch {
          return [hive.id, "unknown"] as const;
        }
      }));
      setStatuses(Object.fromEntries(results));
    } catch {
      setError("Не удалось загрузить ульи этой пасеки.");
      setState("error");
    }
  }, []);

  useEffect(() => {
    let cancelled = false;
    request<Apiary[]>("/api/apiaries").then((items) => {
      if (cancelled) return;
      setApiaries(items);
      if (!items.length) {
        setState("empty");
        return;
      }
      const stored = localStorage.getItem("digital-hive-selected-apiary") || "";
      void loadHives(items.some((item) => String(item.id) === stored) ? stored : String(items[0].id));
    }).catch(() => {
      if (!cancelled) {
        setError("Не удалось загрузить список пасек.");
        setState("error");
      }
    });
    const changed = (event: Event) => { void loadHives(String((event as CustomEvent<number>).detail)); };
    window.addEventListener("digital-hive-apiary-change", changed);
    return () => { cancelled = true; window.removeEventListener("digital-hive-apiary-change", changed); };
  }, [loadHives]);

  const apiary = apiaries.find((item) => String(item.id) === selectedId);
  useEffect(() => {
    const syncSelection = () => setProfileHiveId(new URLSearchParams(window.location.search).get("hive_id") ?? "");
    syncSelection();
    window.addEventListener("popstate", syncSelection);
    return () => window.removeEventListener("popstate", syncSelection);
  }, []);
  const selectedHive = hives.find((hive) => hive.id === Number(profileHiveId));
  useEffect(() => {
    if (!selectedHive) { setProfile(null); return; }
    let cancelled = false;
    request<HiveProfile>(`/api/hives/${selectedHive.id}/profile`).then((data) => { if (!cancelled) setProfile(data); }).catch(() => { if (!cancelled) setProfile(null); });
    return () => { cancelled = true; };
  }, [selectedHive?.id]);
  const coordinates = hives.map((hive) => [hive.scheme_x, hive.scheme_y]);
  useEffect(() => { setPositions({}); }, [selectedId, hives]);
  const hasPositions = coordinates.some(([x, y]) => x !== 0 || y !== 0);

  return <div className="workspace apiary-workspace">
    <header className="page-heading">
      <div><p className="eyebrow">ПАСЕКА / РАСПОЛОЖЕНИЕ</p><h1>Схема пасеки</h1></div>
      <span className="workspace-tag">{state === "ready" ? `${hives.length} ${hives.length === 1 ? "улей" : "ульев"}` : "Обзор"}</span>
    </header>

    <div className="selectors apiary-selectors">
      <label htmlFor="apiary-choice">Пасека
        <select id="apiary-choice" value={selectedId} onChange={(event) => void loadHives(event.target.value)} disabled={!apiaries.length || state === "loading"}>
          {apiaries.map((item) => <option key={item.id} value={item.id}>{item.name} · {item.region}</option>)}
          {!apiaries.length && <option value="">Нет доступных пасек</option>}
        </select>
      </label>
      {apiary && <p className="apiary-location">{apiary.region}</p>}
    </div>

    {state === "error" && <div className="notice notice-error" role="alert"><span>{error}</span><button type="button" onClick={() => selectedId ? void loadHives(selectedId) : window.location.reload()}>Повторить</button></div>}
    {state === "loading" && <div className="apiary-state" role="status" aria-live="polite"><span className="loading-mark" aria-hidden="true" />Загружаем схему пасеки…</div>}
    {state === "empty" && <div className="empty-state apiary-empty"><span className="empty-icon" aria-hidden="true">⌗</span><h2>{apiaries.length ? "На пасеке пока нет ульев" : "Пасеки не найдены"}</h2><p>{apiaries.length ? "Когда ульи появятся в системе, они отобразятся на этой схеме." : "Добавьте пасеку, чтобы увидеть её схему."}</p></div>}

    {state === "ready" && <>
      <section className="apiary-map-section" aria-labelledby="map-title">
        <div className="apiary-map-heading"><div><p className="section-kicker">РАСПОЛОЖЕНИЕ</p><h2 id="map-title">{apiary?.name ?? "План пасеки"}</h2></div><div className="apiary-legend" aria-label="Обозначения состояния"><span><i className="apiary-legend-ok" />В норме</span><span><i className="apiary-legend-warn" />Внимание</span><span><i className="apiary-legend-critical" />Тревога</span><span><i className="apiary-legend-unknown" />Нет данных</span></div></div>
        <div className="apiary-map" role="list" aria-label={`Ульи пасеки ${apiary?.name ?? ""}`}>
          {hives.map((hive, index) => {
            const x = positions[hive.id]?.x ?? (hasPositions ? Math.min(92, Math.max(8, hive.scheme_x * 100)) : 12 + (index % 5) * 19);
            const y = positions[hive.id]?.y ?? (hasPositions ? Math.min(86, Math.max(14, hive.scheme_y * 100)) : 22 + Math.floor(index / 5) * 27);
            const status = statuses[hive.id] ?? "unknown";
            return <div className="apiary-hive-position" key={hive.id} style={{ left: `${x}%`, top: `${y}%`, transform: `translate(-50%, -50%) scale(${zoom})` }} role="listitem" draggable={editing} onDragEnd={(event) => { if (!editing) return; const rect = event.currentTarget.parentElement!.getBoundingClientRect(); setPositions((current) => ({ ...current, [hive.id]: { x: Math.min(96, Math.max(4, ((event.clientX - rect.left) / rect.width) * 100)), y: Math.min(88, Math.max(12, ((event.clientY - rect.top) / rect.height) * 100)) } })); }}>
              <Link href={`/apiary?hive_id=${hive.id}#hive-profile`} onClick={() => setProfileHiveId(String(hive.id))} className={`apiary-hive apiary-hive-${status}`} aria-label={`Улей номер ${hive.number}: ${statusLabels[status]}`}>
                <span className="apiary-hive-roof" aria-hidden="true" /><span className="apiary-hive-body" aria-hidden="true" /><span className="apiary-hive-number">№ {hive.number}</span>
              </Link>
              <span className={`apiary-hive-status apiary-hive-status-${status}`}><i aria-hidden="true" />{statusLabels[status]}</span>
            </div>;
          })}
        </div>
          <div className="apiary-map-controls"><button type="button" aria-label="Увеличить" title="Увеличить" onClick={() => setZoom((value) => Math.min(1.6, value + .1))}><Plus size={16} /></button><button type="button" aria-label="Уменьшить" title="Уменьшить" onClick={() => setZoom((value) => Math.max(.7, value - .1))}><Minus size={16} /></button><button type="button" aria-label={editing ? "Завершить расстановку" : "Редактировать расстановку"} title={editing ? "Завершить расстановку" : "Редактировать расстановку"} onClick={() => setEditing((value) => !value)}>{editing ? <Check size={16} /> : <Pencil size={16} />}</button></div>
        {!hasPositions && <p className="apiary-position-note">Показано условное расположение: координаты ульев не заданы.</p>}
      </section>
      {profile && <section className="hive-profile-section" id="hive-profile"><header><h2>Улей № {profile.number}</h2><span>Сила семьи {profile.colony_strength}/10</span></header><div className="hive-profile-grid"><article><h3>Семья</h3><p>{profile.frame_count} рамок · расплод на {profile.brood_frames}</p><div className="profile-tags">{profile.inspection_tags.map((tag) => <span key={tag}>{tag}</span>)}</div></article><article><h3>Матка</h3><p>{profile.queen_breed || "Порода не указана"}</p><p>{profile.queen_year ? `Выведена в ${profile.queen_year}` : "Год не указан"} · метка {profile.queen_mark || "нет"}</p></article><article><h3>Устройства</h3>{profile.devices.length ? profile.devices.map((device) => <p key={device.id}>{device.name} · {device.status} · {device.battery_percent}%</p>) : <p>Нет подключённых устройств</p>}</article></div><h3>Фото осмотров</h3><div className="hive-photo-gallery">{profile.photos.map((photo) => <a key={photo.id} href={photo.url} target="_blank" rel="noreferrer"><img src={photo.url} alt={photo.title || "Фото осмотра"} loading="lazy" /></a>)}</div></section>}
      <section className="apiary-list-section" aria-labelledby="hive-list-title"><div className="section-heading"><h2 id="hive-list-title">Ульи</h2><span>{hives.length} всего</span></div>
        <ul className="apiary-hive-list">{hives.map((hive) => {
          const status = statuses[hive.id] ?? "unknown";
          return <li key={hive.id}><span className="apiary-list-number">№ {hive.number}</span><span className={`apiary-hive-status apiary-hive-status-${status}`}><i aria-hidden="true" />{statusLabels[status]}</span></li>;
        })}</ul>
      </section>
    </>}
  </div>;
}
