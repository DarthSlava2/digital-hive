from datetime import date, datetime, timezone
from typing import Literal, Optional

from sqlalchemy import JSON, Column, Enum as SAEnum
from sqlmodel import Field, SQLModel


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class User(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    email: str = Field(index=True, unique=True)
    full_name: str
    bio: Optional[str] = None
    phone: Optional[str] = None
    telegram: Optional[str] = None
    avatar_url: Optional[str] = None
    age: Optional[int] = None
    password_hash: Optional[str] = None
    privacy_accepted_at: Optional[datetime] = None
    role: str = "user"
    is_blocked: bool = False
    block_reason: Optional[str] = None
    created_at: datetime = Field(default_factory=utcnow)


class TrustedDevice(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: int = Field(foreign_key="user.id", index=True)
    device_token_hash: str = Field(index=True)
    session_token_hash: str = Field(default="", index=True)
    device_id: str = ""
    ip_address: str
    user_agent: str = ""
    last_seen_at: datetime = Field(default_factory=utcnow)
    created_at: datetime = Field(default_factory=utcnow)


class AuthOtpCode(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    email: str = Field(index=True)
    code_hash: str
    expires_at: datetime
    attempts: int = 0
    used: bool = False
    purpose: str = "legacy"
    registration_full_name: Optional[str] = None
    registration_age: Optional[int] = None
    registration_password_hash: Optional[str] = None
    registration_privacy_accepted_at: Optional[datetime] = None
    created_at: datetime = Field(default_factory=utcnow)


class ApiaryCreate(SQLModel):
    name: str
    region: str = ""
    lat: float = Field(ge=-90, le=90)
    lon: float = Field(ge=-180, le=180)
    address: Optional[str] = None
    description: Optional[str] = None
    honey_plants: list[str] = Field(default_factory=list, sa_column=Column(JSON))
    contacts: dict = Field(default_factory=dict, sa_column=Column(JSON))


class Apiary(ApiaryCreate, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    owner_id: Optional[int] = Field(default=None, foreign_key="user.id", index=True)
    created_at: datetime = Field(default_factory=utcnow)


class ApiaryUpdate(SQLModel):
    name: Optional[str] = None
    region: Optional[str] = None
    lat: Optional[float] = Field(default=None, ge=-90, le=90)
    lon: Optional[float] = Field(default=None, ge=-180, le=180)
    address: Optional[str] = None
    description: Optional[str] = None
    honey_plants: Optional[list[str]] = None
    contacts: Optional[dict] = None


class ApiaryPhoto(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    apiary_id: int = Field(foreign_key="apiary.id", index=True)
    url: str
    title: str = ""
    created_at: datetime = Field(default_factory=utcnow)


class ApiaryPhotoCreate(SQLModel):
    url: str = Field(min_length=1, max_length=2048)
    title: str = Field(default="", max_length=200)


class ApiaryPhotoUpdate(SQLModel):
    url: Optional[str] = Field(default=None, min_length=1, max_length=2048)
    title: Optional[str] = Field(default=None, max_length=200)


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


class AiChatMessage(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: Optional[int] = Field(default=None, foreign_key="user.id", index=True)
    apiary_id: int = Field(foreign_key="apiary.id", index=True)
    role: str
    content: str
    created_at: datetime = Field(default_factory=utcnow, index=True)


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
    worker_id: Optional[int] = Field(default=None, foreign_key="worker.id", index=True)
    description: str = ""
    status: str = "new"
    completed_at: Optional[datetime] = None
    completion_note: str = ""
    photo_report_url: Optional[str] = None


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
    owner_id: Optional[int] = Field(default=None, foreign_key="user.id", index=True)
    apiary_id: Optional[int] = Field(default=None, foreign_key="apiary.id", index=True)
    hive_id: Optional[int] = Field(default=None, foreign_key="hive.id")
    title: str
    description: str
    price_rub: int = 0
    price_per_day: Optional[float] = None
    photos: list = Field(default_factory=list, sa_column=Column(JSON))
    status: str = "draft"  # draft | pending | approved | rejected
    terms: Optional[str] = None
    address: Optional[str] = None
    price_info: Optional[str] = None
    hives_available: int = 1
    moderation_comment: Optional[str] = None
    rating_avg: float = 0.0
    reviews_count: int = 0
    created_at: datetime = Field(default_factory=utcnow)


class RentalListingPhoto(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    listing_id: int = Field(foreign_key="rentallisting.id", index=True)
    url: str
    caption: Optional[str] = None
    created_at: datetime = Field(default_factory=utcnow)


class RentalReview(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    listing_id: int = Field(foreign_key="rentallisting.id", index=True)
    author_id: int = Field(foreign_key="user.id", index=True)
    rating: int
    comment: str
    created_at: datetime = Field(default_factory=utcnow)


class RentalReviewPhoto(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    review_id: int = Field(foreign_key="rentalreview.id", index=True)
    url: str


class UserReport(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    reporter_id: int = Field(foreign_key="user.id", index=True)
    target_user_id: int = Field(foreign_key="user.id", index=True)
    listing_id: Optional[int] = Field(default=None, foreign_key="rentallisting.id", index=True)
    reason: str
    description: str
    status: str = "open"
    admin_note: Optional[str] = None
    created_at: datetime = Field(default_factory=utcnow)
    resolved_at: Optional[datetime] = None


class DirectMessage(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    conversation_id: int = Field(foreign_key="conversation.id", index=True)
    sender_id: int = Field(foreign_key="user.id", index=True)
    body: str
    created_at: datetime = Field(default_factory=utcnow, index=True)
    read_at: Optional[datetime] = None


class Conversation(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    user_one_id: int = Field(foreign_key="user.id", index=True)
    user_two_id: int = Field(foreign_key="user.id", index=True)
    listing_id: Optional[int] = Field(default=None, foreign_key="rentallisting.id", index=True)
    created_at: datetime = Field(default_factory=utcnow)
    updated_at: datetime = Field(default_factory=utcnow, index=True)


class UserNotification(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: int = Field(foreign_key="user.id", index=True)
    kind: str
    title: str
    body: str
    href: str = "/messages"
    read_at: Optional[datetime] = None
    created_at: datetime = Field(default_factory=utcnow, index=True)


class PushSubscription(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: int = Field(foreign_key="user.id", index=True)
    endpoint: str = Field(unique=True, index=True)
    p256dh: str
    auth: str
    created_at: datetime = Field(default_factory=utcnow)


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


class Worker(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    owner_id: int = Field(foreign_key="user.id", index=True)
    account_user_id: int = Field(foreign_key="user.id", unique=True, index=True)
    apiary_id: int = Field(foreign_key="apiary.id", index=True)
    login: str = Field(index=True, unique=True)
    position: str
    salary_per_shift: float = 0
    active: bool = True
    created_at: datetime = Field(default_factory=utcnow)


class WorkerRegistration(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    account_user_id: int = Field(foreign_key="user.id", unique=True, index=True)
    login: str = Field(index=True, unique=True)
    invite_code: str = Field(index=True, unique=True)
    connected_worker_id: Optional[int] = Field(default=None, foreign_key="worker.id", unique=True)
    active: bool = True
    created_at: datetime = Field(default_factory=utcnow)


class WorkShift(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    worker_id: int = Field(foreign_key="worker.id", index=True)
    apiary_id: int = Field(foreign_key="apiary.id", index=True)
    worked_at: datetime = Field(default_factory=utcnow, index=True)
    ended_at: Optional[datetime] = None
    amount: float = 0
    status: str = "open"  # open | closed | paid
    note: str = ""
    created_at: datetime = Field(default_factory=utcnow)


class WorkerPayment(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    worker_id: int = Field(foreign_key="worker.id", index=True)
    shift_id: int = Field(foreign_key="workshift.id", unique=True, index=True)
    amount: float
    status: str = "created"  # created | paid
    note: str = ""
    created_at: datetime = Field(default_factory=utcnow)
    paid_at: Optional[datetime] = None


class BusinessEntry(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    owner_id: int = Field(foreign_key="user.id", index=True)
    apiary_id: int = Field(foreign_key="apiary.id", index=True)
    kind: str  # income | expense | honey
    category: str
    amount: float
    quantity_kg: Optional[float] = None
    note: str = ""
    occurred_at: datetime = Field(default_factory=utcnow, index=True)
    created_at: datetime = Field(default_factory=utcnow)


class ApiaryRental(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    owner_id: int = Field(foreign_key="user.id", index=True)
    apiary_id: int = Field(foreign_key="apiary.id", index=True)
    title: str
    provider: str = ""
    address: str = ""
    start_date: date
    end_date: date
    price_rub: float = 0
    status: str = "active"  # active | planned | finished
    note: str = ""
    created_at: datetime = Field(default_factory=utcnow)


class RentalEmailAccess(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    email: str = Field(index=True)
    code_hash: str
    expires_at: datetime
    attempts: int = 0
    verified_at: Optional[datetime] = None
    access_token_hash: Optional[str] = None
    access_expires_at: Optional[datetime] = None
