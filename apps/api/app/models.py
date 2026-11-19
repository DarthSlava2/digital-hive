from datetime import datetime, timezone
from typing import Literal, Optional

from sqlalchemy import JSON, Column, Enum as SAEnum
from sqlmodel import Field, SQLModel


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class ApiaryCreate(SQLModel):
    name: str
    region: str
    lat: float = Field(ge=-90, le=90)
    lon: float = Field(ge=-180, le=180)


class Apiary(ApiaryCreate, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)


class HiveCreate(SQLModel):
    apiary_id: int = Field(foreign_key="apiary.id", index=True)
    number: int
    scheme_x: float = 0  # позиция на схеме пасеки, 0..1
    scheme_y: float = 0
    for_rent: bool = False
    frame_count: int = Field(default=10, ge=0, le=100)
    colony_strength: float = Field(default=7, ge=0, le=10)
    brood_frames: int = Field(default=5, ge=0, le=100)
    inspection_tags: list[str] = Field(default_factory=list, sa_column=Column(JSON))
    queen_year: Optional[int] = None
    queen_mark: Optional[str] = None
    queen_breed: Optional[str] = None


class Hive(HiveCreate, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)


class HiveProfileUpdate(SQLModel):
    frame_count: int = Field(ge=0, le=100)
    colony_strength: float = Field(ge=0, le=10)
    brood_frames: int = Field(ge=0, le=100)
    inspection_tags: list[str]
    queen_year: Optional[int] = None
    queen_mark: Optional[str] = None
    queen_breed: Optional[str] = None


class HiveDevice(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    hive_id: int = Field(foreign_key="hive.id", index=True)
    name: str
    status: str = "active"
    battery_percent: int = Field(default=100, ge=0, le=100)


class HiveMedia(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    hive_id: int = Field(foreign_key="hive.id", index=True)
    kind: Literal["photo", "audio"] = Field(sa_column=Column(SAEnum("photo", "audio", name="hivemediakind"), nullable=False))
    url: str
    captured_at: datetime = Field(default_factory=utcnow)
    title: str = ""


class HiveDeviceCreate(SQLModel):
    name: str = Field(min_length=1, max_length=120)
    status: Literal["active", "warning", "offline"] = "active"
    battery_percent: int = Field(default=100, ge=0, le=100)


class HiveMediaCreate(SQLModel):
    kind: Literal["photo", "audio"]
    url: str = Field(min_length=1, max_length=2048)
    captured_at: Optional[datetime] = None
    title: str = Field(default="", max_length=200)


class ReadingIn(SQLModel):
    hive_id: int = Field(foreign_key="hive.id", index=True)
    ts: datetime = Field(index=True)
    temp_in: float
    temp_out: float
    humidity: float
    co2_ppm: float
    weight_kg: float
    sound_db: float
    sound_freq_hz: float
    tilt_deg: float
    lid_open: bool


class Reading(ReadingIn, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)


class Alert(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    hive_id: int = Field(foreign_key="hive.id", index=True)
    ts: datetime = Field(default_factory=utcnow, index=True)
    kind: str  # overheat | humidity | co2 | swarm | stress | lid_open | fall | weight_drop | pesticide
    severity: str  # info | warn | critical
    message: str
    advice: Optional[str] = None
    resolved: bool = False


class JournalEntry(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    hive_id: int = Field(foreign_key="hive.id", index=True)
    ts: datetime = Field(default_factory=utcnow, index=True)
    kind: str  # inspection | feeding | treatment | auto | note
    text: str = ""
    data: dict = Field(default_factory=dict, sa_column=Column(JSON))
    author: str = "system"


class JournalEntryCreate(SQLModel):
    hive_id: int
    ts: Optional[datetime] = None
    kind: Literal["inspection", "feeding", "treatment", "auto", "note"]
    text: str = Field(min_length=1, max_length=4000)
    data: dict = Field(default_factory=dict)
    author: str = Field(default="Пасечник", max_length=120)


class Task(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    hive_id: int = Field(foreign_key="hive.id", index=True)
    title: str
    due_at: datetime
    remind_at: Optional[datetime] = None
    assignee: Optional[str] = None
    done: bool = False


class TaskCreate(SQLModel):
    hive_id: int
    title: str = Field(min_length=1, max_length=200)
    due_at: datetime
    remind_at: Optional[datetime] = None
    assignee: Optional[str] = None


class PesticideField(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    name: str
    owner: str
    chemical: str
    hazard_class: int  # 1..4, 1 — самый опасный для пчёл
    polygon: list = Field(default_factory=list, sa_column=Column(JSON))  # [[lat, lon], ...]
    treated_at: datetime
    safe_after: datetime


class RentalListing(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    apiary_id: int = Field(foreign_key="apiary.id", index=True)
    hive_id: int = Field(foreign_key="hive.id")
    title: str
    description: str
    price_rub: int
    photos: list = Field(default_factory=list, sa_column=Column(JSON))
    status: str = "draft"  # draft | pending | approved | rejected


class RentalOrder(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    listing_id: int = Field(foreign_key="rentallisting.id", index=True)
    renter_name: str
    label_text: str = ""
    status: str = "new"  # new | paid | active | finished
    created_at: datetime = Field(default_factory=utcnow)


class RentalEmailOrder(SQLModel, table=True):
    """Email-backed renter order, isolated to preserve legacy rental_order SQLite schema."""
    id: Optional[int] = Field(default=None, primary_key=True)
    listing_id: int = Field(foreign_key="rentallisting.id", index=True)
    renter_name: str
    label_text: str = ""
    renter_email: str = Field(index=True)
    status: str = "new"
    created_at: datetime = Field(default_factory=utcnow)
    email_verified_at: Optional[datetime] = None
    verification_code_hash: Optional[str] = None
    verification_expires_at: Optional[datetime] = None
    access_token_hash: Optional[str] = None
    access_expires_at: Optional[datetime] = None


class RentalEmailAccess(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    email: str = Field(index=True)
    code_hash: str
    expires_at: datetime
    attempts: int = 0
    verified_at: Optional[datetime] = None
    access_token_hash: Optional[str] = None
    access_expires_at: Optional[datetime] = None
