from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from typing import Literal, Optional

from fastapi import Depends, FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from sqlmodel import Session, select

from .analytics.alerts import evaluate
from .analytics.happiness import happiness_index
from .db import get_session, init_db
from .llm import LLMConfigurationError, LLMProviderError, generate_advice
from .models import Alert, Apiary, ApiaryCreate, Hive, HiveCreate, JournalEntry, JournalEntryCreate, Reading, ReadingIn, Task, TaskCreate
from .weather import WeatherProviderError, get_weather


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db()
    yield


app = FastAPI(title="Цифровой улей API", version="0.1.0", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])

SessionDep = Depends(get_session)


def _utc(dt: datetime) -> datetime:
    return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt.astimezone(timezone.utc)


@app.get("/api/health")
def health():
    return {"status": "ok"}


@app.get("/api/apiaries", response_model=list[Apiary])
def list_apiaries(s: Session = SessionDep):
    return s.exec(select(Apiary)).all()


@app.get("/api/apiaries/{apiary_id}/weather")
def apiary_weather(apiary_id: int, s: Session = SessionDep):
    apiary = s.get(Apiary, apiary_id)
    if not apiary:
        raise HTTPException(404, "apiary not found")
    if not (-90 <= apiary.lat <= 90 and -180 <= apiary.lon <= 180):
        raise HTTPException(422, "apiary coordinates are invalid")
    try:
        return {"apiary_id": apiary_id, "apiary_name": apiary.name, "coordinates": {"lat": apiary.lat, "lon": apiary.lon}, **get_weather(apiary.lat, apiary.lon)}
    except WeatherProviderError as exc:
        raise HTTPException(502, str(exc)) from exc


@app.post("/api/apiaries", response_model=Apiary, status_code=201)
def create_apiary(data: ApiaryCreate, s: Session = SessionDep):
    obj = Apiary.model_validate(data)
    s.add(obj)
    s.commit()
    s.refresh(obj)
    return obj


@app.get("/api/apiaries/{apiary_id}/hives", response_model=list[Hive])
def list_hives(apiary_id: int, s: Session = SessionDep):
    return s.exec(select(Hive).where(Hive.apiary_id == apiary_id).order_by(Hive.number)).all()


@app.post("/api/hives", response_model=Hive, status_code=201)
def create_hive(data: HiveCreate, s: Session = SessionDep):
    if not s.get(Apiary, data.apiary_id):
        raise HTTPException(404, "apiary not found")
    obj = Hive.model_validate(data)
    s.add(obj)
    s.commit()
    s.refresh(obj)
    return obj


@app.get("/api/hives/{hive_id}", response_model=Hive)
def get_hive(hive_id: int, s: Session = SessionDep):
    hive = s.get(Hive, hive_id)
    if not hive:
        raise HTTPException(404, "hive not found")
    return hive


class ReadingBatch(BaseModel):
    readings: list[ReadingIn]


@app.post("/api/readings", status_code=201)
def ingest_readings(batch: ReadingBatch, s: Session = SessionDep):
    hive_ids = {r.hive_id for r in batch.readings}
    known = set(s.exec(select(Hive.id).where(Hive.id.in_(hive_ids))).all()) if hive_ids else set()
    unknown = hive_ids - known
    if unknown:
        raise HTTPException(422, f"unknown hive ids: {sorted(unknown)}")
    readings = []
    for r in batch.readings:
        data = r.model_dump()
        data["ts"] = _utc(r.ts)
        readings.append(Reading(**data))
    for reading in readings:
        s.add(reading)
    s.flush()

    active_by_hive: dict[int, set[str]] = {}
    for hive_id in hive_ids:
        active_by_hive[hive_id] = set(
            s.exec(
                select(Alert.kind).where(Alert.hive_id == hive_id, Alert.resolved.is_(False))
            ).all()
        )

    for reading in sorted(readings, key=lambda item: (item.hive_id, item.ts)):
        history = s.exec(
            select(Reading)
            .where(
                Reading.hive_id == reading.hive_id,
                Reading.ts >= reading.ts - timedelta(hours=1),
                Reading.ts < reading.ts,
            )
            .order_by(Reading.ts)
        ).all()
        for item in evaluate(reading, history):
            if item["kind"] in active_by_hive[reading.hive_id]:
                continue
            s.add(Alert(hive_id=reading.hive_id, ts=reading.ts, **item))
            active_by_hive[reading.hive_id].add(item["kind"])
    s.commit()
    return {"accepted": len(batch.readings)}


@app.get("/api/alerts", response_model=list[Alert])
def list_alerts(
    hive_id: Optional[int] = None,
    resolved: Optional[bool] = None,
    s: Session = SessionDep,
):
    query = select(Alert)
    if hive_id is not None:
        query = query.where(Alert.hive_id == hive_id)
    if resolved is not None:
        query = query.where(Alert.resolved == resolved)
    return s.exec(query.order_by(Alert.ts.desc(), Alert.id.desc())).all()


@app.post("/api/alerts/{alert_id}/resolve", response_model=Alert)
def resolve_alert(alert_id: int, s: Session = SessionDep):
    alert = s.get(Alert, alert_id)
    if not alert:
        raise HTTPException(404, "alert not found")
    alert.resolved = True
    s.add(alert)
    s.commit()
    s.refresh(alert)
    return alert


@app.post("/api/alerts/{alert_id}/advice", response_model=Alert)
def advise_alert(alert_id: int, s: Session = SessionDep):
    alert = s.get(Alert, alert_id)
    if not alert:
        raise HTTPException(404, "alert not found")
    try:
        alert.advice = generate_advice(alert)
    except LLMConfigurationError as exc:
        raise HTTPException(503, str(exc)) from exc
    except LLMProviderError as exc:
        raise HTTPException(502, str(exc)) from exc
    s.add(alert)
    s.commit()
    s.refresh(alert)
    return alert


@app.get("/api/tasks", response_model=list[Task])
def list_tasks(
    hive_id: Optional[int] = None,
    from_: Optional[datetime] = Query(None, alias="from"),
    to: Optional[datetime] = None,
    s: Session = SessionDep,
):
    query = select(Task)
    if hive_id is not None:
        query = query.where(Task.hive_id == hive_id)
    if from_ is not None:
        query = query.where(Task.due_at >= _utc(from_))
    if to is not None:
        query = query.where(Task.due_at < _utc(to))
    return s.exec(query.order_by(Task.due_at, Task.id)).all()


@app.post("/api/tasks", response_model=Task, status_code=201)
def create_task(data: TaskCreate, s: Session = SessionDep):
    if not s.get(Hive, data.hive_id):
        raise HTTPException(404, "hive not found")
    task = Task.model_validate(data, update={"due_at": _utc(data.due_at), "remind_at": _utc(data.remind_at) if data.remind_at else None})
    s.add(task)
    s.commit()
    s.refresh(task)
    return task


@app.post("/api/tasks/{task_id}/complete", response_model=Task)
def complete_task(task_id: int, s: Session = SessionDep):
    task = s.get(Task, task_id)
    if not task:
        raise HTTPException(404, "task not found")
    task.done = True
    s.add(task)
    s.commit()
    s.refresh(task)
    return task


@app.get("/api/journal", response_model=list[JournalEntry])
def list_journal(
    hive_id: Optional[int] = None,
    from_: Optional[datetime] = Query(None, alias="from"),
    to: Optional[datetime] = None,
    s: Session = SessionDep,
):
    query = select(JournalEntry)
    if hive_id is not None:
        query = query.where(JournalEntry.hive_id == hive_id)
    if from_ is not None:
        query = query.where(JournalEntry.ts >= _utc(from_))
    if to is not None:
        query = query.where(JournalEntry.ts < _utc(to))
    return s.exec(query.order_by(JournalEntry.ts.desc(), JournalEntry.id.desc())).all()


@app.post("/api/journal", response_model=JournalEntry, status_code=201)
def create_journal_entry(data: JournalEntryCreate, s: Session = SessionDep):
    if not s.get(Hive, data.hive_id):
        raise HTTPException(404, "hive not found")
    entry = JournalEntry.model_validate(data, update={"ts": _utc(data.ts) if data.ts else datetime.now(timezone.utc)})
    s.add(entry)
    s.commit()
    s.refresh(entry)
    return entry


NUMERIC = ["temp_in", "temp_out", "humidity", "co2_ppm", "sound_db", "sound_freq_hz", "tilt_deg"]


def _bucket_key(ts: datetime, bucket: str) -> datetime:
    ts = _utc(ts)
    if bucket == "hour":
        return ts.replace(minute=0, second=0, microsecond=0)
    return ts.replace(hour=0, minute=0, second=0, microsecond=0)


@app.get("/api/hives/{hive_id}/readings")
def hive_readings(
    hive_id: int,
    from_: Optional[datetime] = Query(None, alias="from"),
    to: Optional[datetime] = None,
    bucket: Literal["raw", "hour", "day"] = "raw",
    s: Session = SessionDep,
):
    get_hive(hive_id, s)
    q = select(Reading).where(Reading.hive_id == hive_id)
    if from_:
        q = q.where(Reading.ts >= _utc(from_))
    if to:
        q = q.where(Reading.ts <= _utc(to))
    rows = s.exec(q.order_by(Reading.ts)).all()
    if bucket == "raw":
        return [r.model_dump(exclude={"id"}) | {"ts": _utc(r.ts)} for r in rows]

    groups: dict[datetime, list[Reading]] = {}
    for r in rows:
        groups.setdefault(_bucket_key(r.ts, bucket), []).append(r)
    out = []
    for key, items in groups.items():
        point = {"hive_id": hive_id, "ts": key, "count": len(items)}
        for f in NUMERIC:
            point[f] = round(sum(getattr(i, f) for i in items) / len(items), 2)
        point["weight_kg"] = items[-1].weight_kg
        point["lid_open"] = any(i.lid_open for i in items)
        out.append(point)
    return out


@app.get("/api/hives/{hive_id}/latest")
def hive_latest(hive_id: int, s: Session = SessionDep):
    get_hive(hive_id, s)
    r = s.exec(select(Reading).where(Reading.hive_id == hive_id).order_by(Reading.ts.desc())).first()
    if not r:
        raise HTTPException(404, "no readings")
    return r.model_dump(exclude={"id"}) | {"ts": _utc(r.ts)}


@app.get("/api/hives/{hive_id}/summary")
def hive_summary(hive_id: int, s: Session = SessionDep):
    get_hive(hive_id, s)
    latest = s.exec(
        select(Reading).where(Reading.hive_id == hive_id).order_by(Reading.ts.desc())
    ).first()
    if not latest:
        raise HTTPException(404, "no readings")
    latest_ts = _utc(latest.ts)
    history = s.exec(
        select(Reading)
        .where(
            Reading.hive_id == hive_id,
            Reading.ts >= latest_ts - timedelta(hours=24),
            Reading.ts < latest_ts,
        )
        .order_by(Reading.ts)
    ).all()
    result = happiness_index(latest, history)
    return {
        "hive_id": hive_id,
        **result,
        "latest": latest.model_dump(exclude={"id"}) | {"ts": latest_ts},
    }
