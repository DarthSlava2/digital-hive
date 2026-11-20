from contextlib import asynccontextmanager
import asyncio
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from io import BytesIO
import re
import smtplib
from math import cos, isfinite, radians, sqrt
import os
import tempfile
import time
from pathlib import Path
from typing import Literal, Optional
from uuid import uuid4
import secrets
import hashlib


from fastapi import Cookie, Depends, FastAPI, File, Form, Header, HTTPException, Query, Request, UploadFile, WebSocket, WebSocketDisconnect
from fastapi.responses import JSONResponse, Response
from fastapi.encoders import jsonable_encoder
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field, field_validator
from PIL import Image, UnidentifiedImageError
from sqlmodel import Session, select
from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parents[3] / ".env")

from .analytics.alerts import evaluate
from .analytics.happiness import happiness_index
from . import db
from .db import get_session, init_db
from .llm import LLMConfigurationError, LLMProviderError, answer_beekeeping_question, generate_advice, structure_voice_journal, _config, _request_json
from .ai_assistant import OUT_OF_SCOPE_REPLY, assistant_prompt, build_apiary_context, check_rate_limit, clean_message, guard_message, is_apiary_topic, sanitize_output
from .models import AiChatMessage, Alert, Apiary, ApiaryCreate, ApiaryUpdate, ApiaryPhoto, ApiaryPhotoCreate, ApiaryPhotoUpdate, ApiaryRental, BusinessEntry, Conversation, DirectMessage, Hive, HiveCreate, HiveDevice, HiveDeviceCreate, HiveMedia, HiveMediaCreate, HiveProfileUpdate, JournalEntry, JournalEntryCreate, PesticideField, PushSubscription, Reading, ReadingIn, RentalEmailAccess, RentalEmailOrder, RentalListing, RentalListingPhoto, RentalReview, RentalReviewPhoto, UserNotification, UserReport, Task, TaskCreate, User, TrustedDevice, AuthOtpCode, Worker, WorkerRegistration, WorkShift, WorkerPayment
from .rental_email import RentalEmailConfigurationError, digest, matches, new_code, new_token, send_verification_code
from .weather import WeatherProviderError, get_weather
from .voice import STTConfigurationError, STTProviderError, transcribe_audio


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db()
    (Path(__file__).resolve().parent.parent / "static" / "uploads").mkdir(parents=True, exist_ok=True)
    yield


app = FastAPI(title="Цифровой улей API", version="0.1.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:3000",
        "http://127.0.0.1:3000",
        "http://localhost:3001",
        "http://127.0.0.1:3001",
        "http://localhost:3002",
        "http://127.0.0.1:3002",
        "http://localhost:3003",
        "http://127.0.0.1:3003",
        "http://localhost:3001",
        "http://127.0.0.1:3001",
    ],
    allow_origin_regex=r"http://(localhost|127\.0\.0\.1|10(?:\.\d{1,3}){3}|192\.168(?:\.\d{1,3}){2}|172\.(?:1[6-9]|2\d|3[01])(?:\.\d{1,3}){2}):(?:3000|3002)",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
UPLOAD_DIR = Path(__file__).resolve().parent.parent / "static" / "uploads"
app.mount("/static/uploads", StaticFiles(directory=UPLOAD_DIR, check_dir=False), name="uploads")

SessionDep = Depends(get_session)
_chat_clients: dict[int, set[WebSocket]] = defaultdict(set)
_chat_clients_lock = asyncio.Lock()
_moderator_attempts: dict[str, list[float]] = defaultdict(list)


async def _broadcast_message(user_ids: set[int], payload: dict) -> None:
    async with _chat_clients_lock:
        sockets = [socket for user_id in user_ids for socket in _chat_clients.get(user_id, set())]
    failed: list[tuple[int, WebSocket]] = []
    for socket in sockets:
        try:
            await socket.send_json(payload)
        except Exception:
            failed.extend((user_id, socket) for user_id in user_ids if socket in _chat_clients.get(user_id, set()))
    if failed:
        async with _chat_clients_lock:
            for user_id, socket in failed:
                _chat_clients[user_id].discard(socket)


def _client_ip(request: Request) -> str:
    forwarded = request.headers.get("x-forwarded-for")
    peer = request.client.host if request.client else ""
    trusted = {ip.strip() for ip in os.getenv("TRUSTED_PROXY_IPS", "").split(",") if ip.strip()}
    if forwarded and peer in trusted:
        try:
            import ipaddress
            return str(ipaddress.ip_address(forwarded.split(",", 1)[0].strip()))
        except ValueError:
            return peer
    return peer


def _set_auth_cookies(response: Response, session_token: str, device_token: str | None = None) -> None:
    response.set_cookie("dh_session", session_token, httponly=True, samesite="lax", secure=os.getenv("ENVIRONMENT") == "production", max_age=60 * 60 * 24 * 30)
    if device_token:
        response.set_cookie("dh_device_token", device_token, httponly=True, samesite="lax", secure=os.getenv("ENVIRONMENT") == "production", max_age=60 * 60 * 24 * 365)


def _user_payload(user: User) -> dict:
    return {"id": user.id, "email": user.email, "name": user.full_name, "full_name": user.full_name, "bio": user.bio,
            "phone": user.phone, "telegram": user.telegram, "avatar_url": user.avatar_url,
            "role": user.role, "created_at": user.created_at}


def _worker_account(s: Session, user: User) -> Worker | None:
    return s.exec(select(Worker).where(Worker.account_user_id == user.id, Worker.active.is_(True))).first()


def _worker_apiary_ids(s: Session, user: User) -> list[int]:
    worker = _worker_account(s, user)
    return [worker.apiary_id] if worker else []


def current_user(
    request: Request,
    authorization: str | None = Header(None),
    x_session_token: str | None = Header(None),
    x_device_token: str | None = Header(None),
    dh_session: str | None = Cookie(None),
    x_demo_seed: str | None = Header(None),
    x_forwarded_for: str | None = Header(None),
    s: Session = SessionDep,
) -> User:
    local_demo_mode = (
        os.getenv("DIGITAL_HIVE_LOCAL_DEMO") == "1"
        and request.client is not None
        and request.client.host in {"127.0.0.1", "::1", "testclient"}
        and not request.headers.get("x-forwarded-for")
    )
    explicit_token = x_session_token or dh_session
    if authorization and authorization.lower().startswith("bearer "):
        explicit_token = authorization[7:].strip()
    if local_demo_mode and not explicit_token and not x_device_token and not request.cookies.get("dh_device_token"):
        user = s.exec(select(User).where(User.email == "user@digital-hive.local")).first()
        if not user:
            user = User(email="user@digital-hive.local", full_name="Демо-пользователь")
            s.add(user)
            s.commit()
            s.refresh(user)
        if user.is_blocked:
            raise HTTPException(403, user.block_reason or "account is blocked")
        return user
    token = explicit_token
    if not token:
        device_token = x_device_token or request.cookies.get("dh_device_token")
        device = s.exec(select(TrustedDevice).where(TrustedDevice.device_token_hash == digest(device_token))).first() if device_token else None
        if device and device.ip_address == _client_ip(request):
            user = s.get(User, device.user_id)
            if user:
                if user.is_blocked:
                    raise HTTPException(403, user.block_reason or "account is blocked")
                device.last_seen_at = datetime.now(timezone.utc)
                session_token = new_token()
                device.session_token_hash = digest(session_token)
                s.add(device)
                s.commit()
                request.state.auth_session_token = session_token
                return user
    if token:
        device = s.exec(select(TrustedDevice).where(TrustedDevice.session_token_hash == digest(token))).first()
        if device:
            user = s.get(User, device.user_id)
            if user and not user.is_blocked:
                device.last_seen_at = datetime.now(timezone.utc)
                s.add(device)
                s.commit()
                return user
            if user:
                raise HTTPException(403, user.block_reason or "account is blocked")
    else:
        # The repository demo seeder may create listings only from a direct
        # loopback request; forwarded requests can never use this bypass.
        peer = request.client.host if request.client else ""
        if (x_demo_seed == "true" and
                peer in {"127.0.0.1", "::1", "testclient"} and
                not request.headers.get("x-forwarded-for")):
            user = s.exec(select(User).where(User.email == "user@digital-hive.local")).first()
            if not user:
                user = User(email="user@digital-hive.local", full_name="Demo user")
                s.add(user)
                s.commit()
                s.refresh(user)
            if user.is_blocked:
                raise HTTPException(403, user.block_reason or "account is blocked")
            return user
    raise HTTPException(401, "invalid session" if token else "authentication required")


def require_active_user(user: User = Depends(current_user)) -> User:
    if user.is_blocked:
        raise HTTPException(403, user.block_reason or "account is blocked")
    return user


def require_admin(user: User = Depends(require_active_user)) -> User:
    if user.role != "admin":
        raise HTTPException(403, "admin access required")
    return user


def _normalize_email(value: str) -> str:
    email = value.strip().lower()
    if len(email) > 254 or not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", email):
        raise HTTPException(422, "invalid email address")
    return email


class AuthOtpRequest(BaseModel):
    email: str = Field(min_length=3, max_length=254)


class AuthOtpVerify(AuthOtpRequest):
    code: str = Field(pattern=r"^\d{6}$")
    full_name: str | None = Field(default=None, max_length=120)


class PasswordLogin(BaseModel):
    email: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=8, max_length=128)


class RegistrationRequest(BaseModel):
    first_name: str = Field(min_length=1, max_length=60)
    last_name: str = Field(min_length=1, max_length=60)
    email: str = Field(min_length=3, max_length=254)
    birth_date: date
    password: str = Field(min_length=8, max_length=128)
    privacy_accepted: bool


class RegistrationVerify(BaseModel):
    email: str = Field(min_length=3, max_length=254)
    code: str = Field(pattern=r"^\d{6}$")


class ModeratorLogin(BaseModel):
    username: str = Field(min_length=1, max_length=80)
    password: str = Field(min_length=1, max_length=128)


class WorkerLogin(BaseModel):
    login: str = Field(min_length=3, max_length=80)
    password: str = Field(min_length=8, max_length=128)


class WorkerRegister(BaseModel):
    full_name: str = Field(min_length=3, max_length=120)
    login: str = Field(min_length=3, max_length=80, pattern=r"^[a-zA-Z0-9._-]+$")
    password: str = Field(min_length=8, max_length=128)


class WorkerProfileUpdate(BaseModel):
    full_name: str = Field(min_length=3, max_length=120)
    login: str = Field(min_length=3, max_length=80, pattern=r"^[a-zA-Z0-9._-]+$")
    password: str | None = Field(default=None, min_length=8, max_length=128)
    avatar_url: str | None = Field(default=None, max_length=2048)
class WorkerConnect(BaseModel):
    invite_code: str = Field(min_length=6, max_length=32)
    apiary_id: int
    position: str = Field(min_length=1, max_length=100)
    salary_per_shift: float = Field(default=0, ge=0, le=1000000)


class WorkerUpdate(BaseModel):
    full_name: str = Field(min_length=3, max_length=120)
    login: str = Field(min_length=3, max_length=80, pattern=r"^[a-zA-Z0-9._-]+$")
    password: str | None = Field(default=None, min_length=8, max_length=128)
    position: str = Field(min_length=1, max_length=100)
    apiary_id: int
    salary_per_shift: float = Field(default=0, ge=0, le=1000000)


class WorkerTaskCreate(BaseModel):
    worker_id: int
    hive_id: int
    title: str = Field(min_length=1, max_length=200)
    description: str = Field(default="", max_length=2000)
    due_at: datetime


class WorkerTaskUpdate(BaseModel):
    status: Literal["in_progress", "done"]
    comment: str = Field(default="", max_length=2000)


class ShiftCreate(BaseModel):
    worker_id: int
    apiary_id: int
    started_at: datetime | None = None
    amount: float = Field(default=0, ge=0, le=1000000)
    note: str = Field(default="", max_length=1000)


class ShiftUpdate(BaseModel):
    status: Literal["closed", "paid"]
    amount: float | None = Field(default=None, ge=0, le=1000000)


class PaymentCreate(BaseModel):
    shift_id: int
    note: str = Field(default="", max_length=1000)


class PaymentUpdate(BaseModel):
    status: Literal["paid"]


class BusinessEntryCreate(BaseModel):
    apiary_id: int
    kind: Literal["income", "expense", "honey"]
    category: str = Field(min_length=1, max_length=100)
    amount: float = Field(ge=0, le=100000000)
    quantity_kg: float | None = Field(default=None, ge=0, le=1000000)
    note: str = Field(default="", max_length=2000)
    occurred_at: datetime


class ApiaryRentalCreate(BaseModel):
    apiary_id: int
    title: str = Field(min_length=1, max_length=160)
    provider: str = Field(default="", max_length=160)
    address: str = Field(default="", max_length=300)
    start_date: date
    end_date: date
    price_rub: float = Field(ge=0, le=100000000)
    status: Literal["active", "planned", "finished"] = "active"
    note: str = Field(default="", max_length=2000)


class ConversationCreate(BaseModel):
    recipient_id: int
    listing_id: int | None = None


class DirectMessageCreate(BaseModel):
    body: str = Field(min_length=1, max_length=4000)


class NotificationUpdate(BaseModel):
    read: bool = True


class PushSubscriptionCreate(BaseModel):
    endpoint: str = Field(min_length=1, max_length=2048)
    keys: dict[str, str]


class ProfilePatch(BaseModel):
    full_name: str | None = Field(default=None, min_length=1, max_length=120)
    name: str | None = Field(default=None, min_length=1, max_length=120)
    phone: str | None = Field(default=None, max_length=40)
    bio: str | None = Field(default=None, max_length=2000)
    telegram: str | None = Field(default=None, max_length=80)
    avatar_url: str | None = Field(default=None, max_length=2048)


def _utc(dt: datetime) -> datetime:
    return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt.astimezone(timezone.utc)


def _password_hash(password: str) -> str:
    salt = secrets.token_bytes(16)
    derived = hashlib.scrypt(password.encode("utf-8"), salt=salt, n=16384, r=8, p=1)
    return f"scrypt${salt.hex()}${derived.hex()}"


def _password_matches(password: str, encoded: str | None) -> bool:
    if not encoded or not encoded.startswith("scrypt$"):
        return False
    try:
        _, salt_hex, digest_hex = encoded.split("$", 2)
        derived = hashlib.scrypt(password.encode("utf-8"), salt=bytes.fromhex(salt_hex), n=16384, r=8, p=1)
        return secrets.compare_digest(derived.hex(), digest_hex)
    except (ValueError, TypeError):
        return False


def _password_is_too_simple(password: str) -> bool:
    lowered = password.casefold()
    compact = re.sub(r"[^a-zа-я0-9]", "", lowered)
    if (len(set(password)) < 5 or password.isdigit() or password.isalpha()
            or not re.search(r"[A-ZА-Я]", password)
            or not re.search(r"[a-zа-я]", password)
            or not re.search(r"\d", password)
            or not re.search(r"[^A-Za-zА-Яа-я0-9]", password)):
        return True
    if any(pattern in compact for pattern in ("password", "qwerty", "letmein", "welcome", "iloveyou", "admin")):
        return True
    if lowered in {"password", "qwerty123", "qwerty1234", "12345678", "11111111", "87654321"}:
        return True
    return any(password[i:i + 4].isdigit() and len(set(password[i:i + 4])) == 1 for i in range(len(password) - 3))


def _send_auth_code(email: str, purpose: str, s: Session, **registration: object) -> str:
    now = datetime.now(timezone.utc)
    previous = s.exec(select(AuthOtpCode).where(AuthOtpCode.email == email, AuthOtpCode.used == False, AuthOtpCode.purpose == purpose).order_by(AuthOtpCode.id.desc())).first()  # noqa: E712
    if previous and (now - _utc(previous.created_at)).total_seconds() < 60:
        raise HTTPException(429, "please wait before requesting another code")
    code = new_code()
    s.add(AuthOtpCode(email=email, code_hash=digest(code), expires_at=now + timedelta(minutes=10), purpose=purpose,
                      registration_full_name=registration.get("full_name"), registration_age=registration.get("age"),
                      registration_password_hash=registration.get("password_hash"),
                      registration_privacy_accepted_at=registration.get("privacy_accepted_at")))
    s.commit()
    try:
        send_verification_code(email, code)
    except RentalEmailConfigurationError:
        record = s.exec(select(AuthOtpCode).where(AuthOtpCode.email == email, AuthOtpCode.used == False, AuthOtpCode.purpose == purpose).order_by(AuthOtpCode.id.desc())).first()  # noqa: E712
        if record:
            record.used = True
            s.add(record)
            s.commit()
        raise HTTPException(503, "email delivery is unavailable")
    except (OSError, smtplib.SMTPException) as exc:
        record = s.exec(select(AuthOtpCode).where(AuthOtpCode.email == email, AuthOtpCode.used == False, AuthOtpCode.purpose == purpose).order_by(AuthOtpCode.id.desc())).first()  # noqa: E712
        if record:
            record.used = True
            s.add(record)
            s.commit()
        raise HTTPException(502, "verification email could not be sent") from exc
    return code


def _age_from_birth_date(birth_date: date, today: date | None = None) -> int:
    current = today or date.today()
    age = current.year - birth_date.year - ((current.month, current.day) < (birth_date.month, birth_date.day))
    return age


def _issue_session(user: User, request: Request, response: Response, s: Session) -> dict:
    token = new_token()
    device_token = secrets.token_urlsafe(32)
    device = TrustedDevice(user_id=user.id, device_id="", device_token_hash=digest(device_token),
                           session_token_hash=digest(token), ip_address=_client_ip(request),
                           user_agent=request.headers.get("user-agent", "")[:500])
    s.add(device)
    s.commit()
    _set_auth_cookies(response, token, device_token)
    return {"access_token": token, "device_token": device_token, "token_type": "bearer", "user": _user_payload(user)}


class RentalListingCreate(BaseModel):
    apiary_id: int | None = None
    hive_id: int | None = None
    title: str = Field(min_length=1, max_length=160)
    description: str = Field(default="", max_length=4000)
    price_rub: int = Field(default=0, ge=0)
    terms: str | None = Field(default=None, max_length=2000)
    address: str | None = Field(default=None, max_length=300)
    price_per_day: float | None = Field(default=None, ge=0)
    price_info: str | None = Field(default=None, max_length=300)
    hives_available: int = Field(default=1, ge=1, le=10000)
    photo_urls: list[str] = Field(default_factory=list, max_length=12)


class RentalListingUpdate(BaseModel):
    apiary_id: int | None = None
    hive_id: int | None = None
    title: str | None = Field(default=None, min_length=1, max_length=160)
    description: str | None = Field(default=None, max_length=4000)
    terms: str | None = Field(default=None, max_length=2000)
    address: str | None = Field(default=None, max_length=300)
    price_rub: int | None = Field(default=None, ge=0)
    price_per_day: float | None = Field(default=None, ge=0)
    price_info: str | None = Field(default=None, max_length=300)
    hives_available: int | None = Field(default=None, ge=1, le=10000)


class PhotoCreate(BaseModel):
    url: str = Field(min_length=1, max_length=2048)
    caption: str | None = Field(default=None, max_length=200)


class ReviewCreate(BaseModel):
    rating: int = Field(ge=1, le=5)
    comment: str = Field(min_length=1, max_length=4000)
    photo_urls: list[str] = Field(default_factory=list, max_length=12)


class ReportCreate(BaseModel):
    target_user_id: int
    listing_id: int | None = None
    reason: Literal["fraud", "fake_info", "spam", "terms_violation", "other"]
    description: str = Field(min_length=1, max_length=4000)


class RentalModeration(BaseModel):
    status: Literal["approved", "rejected"]
    comment: str | None = Field(default=None, max_length=2000)


class AdminBookingUpdate(BaseModel):
    status: Literal["new", "paid", "active", "finished"]


class AdminApplicationUpdate(BaseModel):
    status: Literal["new", "processed"]


class AdminReportUpdate(BaseModel):
    status: Literal["resolved", "rejected"]
    admin_note: str | None = Field(default=None, max_length=2000)
    block_target_user: bool = False
    block_reason: str | None = Field(default=None, max_length=1000)
    block_target_user: bool = False
    block_reason: str | None = Field(default=None, max_length=1000)


class AdminUserUpdate(BaseModel):
    is_blocked: bool
    block_reason: str | None = Field(default=None, max_length=1000)


class RentalOrderCreate(BaseModel):
    renter_name: str = Field(min_length=1, max_length=120)
    label_text: str = Field(default="", max_length=80)
    renter_email: str

    @field_validator("renter_name", "label_text", mode="before")
    @classmethod
    def strip_order_text(cls, value: str) -> str:
        return value.strip() if isinstance(value, str) else value

    @field_validator("renter_email")
    @classmethod
    def normalize_email(cls, value: str) -> str:
        value = value.strip().lower()
        if len(value) > 254 or not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", value):
            raise ValueError("invalid email address")
        return value


class RentalEmailRequest(BaseModel):
    email: str = Field(min_length=3, max_length=254)


class RentalEmailCode(BaseModel):
    email: str = Field(min_length=3, max_length=254)
    code: str = Field(min_length=6, max_length=6)


class MercuryVSDRequest(BaseModel):
    apiary_id: int = Field(gt=0)
    recipient: str = Field(min_length=1, max_length=160)
    batch_number: str = Field(min_length=1, max_length=80)
    product_name: str = Field(min_length=1, max_length=120)
    weight_kg: float = Field(gt=0, le=100000, allow_inf_nan=False)
    production_date: str = Field(min_length=10, max_length=10)
    expiry_date: str = Field(min_length=10, max_length=10)
    examination_conclusion: str = Field(min_length=1, max_length=1000)

    @field_validator("recipient", "batch_number", "product_name", "examination_conclusion", mode="before")
    @classmethod
    def strip_batch_text(cls, value: str) -> str:
        return value.strip() if isinstance(value, str) else value

    @field_validator("production_date", "expiry_date")
    @classmethod
    def validate_iso_date(cls, value: str) -> str:
        try:
            datetime.strptime(value, "%Y-%m-%d")
        except ValueError as exc:
            raise ValueError("date must use YYYY-MM-DD") from exc
        return value

    @field_validator("expiry_date")
    @classmethod
    def expiry_not_before_production(cls, value: str, info) -> str:
        production = info.data.get("production_date")
        if production and value < production:
            raise ValueError("expiry_date must not precede production_date")
        return value


def _listing_payload(listing: RentalListing) -> dict:
    return listing.model_dump() | {"status": listing.status}


def _public_listing_payload(listing: RentalListing, apiary: Apiary, hive: Hive, s: Session | None = None) -> dict:
    owner = s.get(User, listing.owner_id) if s and listing.owner_id else None
    photos = s.exec(select(RentalListingPhoto).where(RentalListingPhoto.listing_id == listing.id).order_by(RentalListingPhoto.id)).all() if s else []
    return {
        "id": listing.id,
        "id": listing.id, "apiary_id": apiary.id, "apiary_name": apiary.name,
        "region": apiary.region, "latitude": apiary.lat, "longitude": apiary.lon,
        "hive_id": hive.id, "hive_number": hive.number, "title": listing.title,
        "description": listing.description, "price_rub": listing.price_rub,
        "terms": listing.terms, "address": listing.address or apiary.address,
        "price_per_day": listing.price_per_day if hasattr(listing, "price_per_day") else None,
        "price_info": listing.price_info, "hives_available": listing.hives_available,
        "rating_avg": listing.rating_avg, "reviews_count": listing.reviews_count,
        "photos": [photo.model_dump() for photo in photos],
        "owner": {"id": owner.id, "full_name": owner.full_name, "avatar_url": owner.avatar_url, "bio": owner.bio} if owner else None,
        "apiary": {"id": apiary.id, "name": apiary.name, "honey_plants": apiary.honey_plants},
        "moderation_status": listing.status, "moderation_comment": listing.moderation_comment,
    }


def optional_user(request: Request, authorization: str | None = Header(None), dh_session: str | None = Cookie(None), s: Session = SessionDep) -> User | None:
    token = dh_session or request.cookies.get("dh_session")
    if authorization and authorization.lower().startswith("bearer "):
        token = authorization[7:].strip()
    if not token:
        return None
    device = s.exec(select(TrustedDevice).where(TrustedDevice.session_token_hash == digest(token))).first()
    return s.get(User, device.user_id) if device else None


def _moderator_required(x_moderator_token: str | None) -> None:
    expected = os.getenv("RENTAL_MODERATOR_TOKEN", "").strip()
    if not expected or x_moderator_token != expected:
        raise HTTPException(403, "moderator access required")


MERCURY_DISCLAIMER = 'ДЕМОНСТРАЦИОННЫЙ ДОКУМЕНТ (заглушка ФГИС «Меркурий»). Не официальный ВСД.'
_mercury_documents: dict[str, dict] = {}


@app.post("/api/auth/request-code", status_code=202)
@app.post("/api/auth/otp/request", status_code=202, include_in_schema=False)
def request_auth_otp(data: AuthOtpRequest, request: Request, s: Session = SessionDep):
    email = _normalize_email(data.email)
    user = s.exec(select(User).where(User.email == email)).first()
    if not user:
        raise HTTPException(410, "register an account or use email and password to sign in")
    if user.is_blocked:
        raise HTTPException(403, user.block_reason or "account is blocked")
    raise HTTPException(410, "use email and password sign in")


@app.post("/api/auth/login")
def password_login(data: PasswordLogin, request: Request, s: Session = SessionDep):
    email = _normalize_email(data.email)
    user = s.exec(select(User).where(User.email == email)).first()
    if not user or user.is_blocked:
        raise HTTPException(401, "invalid email or password")
    if user.password_hash:
        if not _password_matches(data.password, user.password_hash):
            raise HTTPException(401, "invalid email or password")
        _send_auth_code(email, "login", s)
    else:
        # Upgrade accounts created before password login. The new password is
        # not saved until the owner proves access to the account email.
        if _password_is_too_simple(data.password):
            raise HTTPException(422, "password is too simple")
        _send_auth_code(email, "login", s, password_hash=_password_hash(data.password))
    return JSONResponse({"requires_code": True}, status_code=202)


@app.post("/api/auth/register", status_code=202)
def register_account(data: RegistrationRequest, s: Session = SessionDep):
    email = _normalize_email(data.email)
    if data.privacy_accepted is not True:
        raise HTTPException(422, "privacy policy must be accepted")
    age = _age_from_birth_date(data.birth_date)
    if age < 16:
        raise HTTPException(422, "registration is available from age 16")
    if _password_is_too_simple(data.password):
        raise HTTPException(422, "password is too simple")
    if s.exec(select(User).where(User.email == email)).first():
        raise HTTPException(409, "an account with this email already exists")
    full_name = f"{data.first_name.strip()} {data.last_name.strip()}".strip()
    if not full_name or len(full_name) < 3:
        raise HTTPException(422, "enter first and last name")
    _send_auth_code(email, "registration", s, full_name=full_name, age=age, password_hash=_password_hash(data.password),
                    privacy_accepted_at=datetime.now(timezone.utc))
    return JSONResponse({"requires_code": True, "email": email}, status_code=202)


@app.post("/api/auth/register/verify")
def verify_registration(data: RegistrationVerify, request: Request, response: Response, s: Session = SessionDep):
    email = _normalize_email(data.email)
    now = datetime.now(timezone.utc)
    otp = s.exec(select(AuthOtpCode).where(AuthOtpCode.email == email, AuthOtpCode.purpose == "registration", AuthOtpCode.used == False).order_by(AuthOtpCode.id.desc())).first()  # noqa: E712
    if not otp or _utc(otp.expires_at) <= now or otp.attempts >= 5:
        raise HTTPException(400, "invalid or expired verification code")
    if not matches(data.code, otp.code_hash):
        otp.attempts += 1
        s.add(otp)
        s.commit()
        raise HTTPException(400, "invalid or expired verification code")
    if s.exec(select(User).where(User.email == email)).first():
        otp.used = True
        s.add(otp)
        s.commit()
        raise HTTPException(409, "an account with this email already exists")
    user = User(email=email, full_name=otp.registration_full_name or email.split("@", 1)[0], age=otp.registration_age,
                password_hash=otp.registration_password_hash,
                privacy_accepted_at=otp.registration_privacy_accepted_at)
    otp.used = True
    s.add(user)
    s.add(otp)
    s.commit()
    s.refresh(user)
    return _issue_session(user, request, response, s)


@app.post("/api/auth/login/verify")
def verify_login(data: RegistrationVerify, request: Request, response: Response, s: Session = SessionDep):
    email = _normalize_email(data.email)
    now = datetime.now(timezone.utc)
    otp = s.exec(select(AuthOtpCode).where(AuthOtpCode.email == email, AuthOtpCode.purpose == "login", AuthOtpCode.used == False).order_by(AuthOtpCode.id.desc())).first()  # noqa: E712
    if not otp or _utc(otp.expires_at) <= now or otp.attempts >= 5:
        raise HTTPException(400, "invalid or expired verification code")
    if not matches(data.code, otp.code_hash):
        otp.attempts += 1
        s.add(otp)
        s.commit()
        raise HTTPException(400, "invalid or expired verification code")
    user = s.exec(select(User).where(User.email == email)).first()
    if not user or user.is_blocked:
        raise HTTPException(403, "account is unavailable")
    if otp.registration_password_hash:
        user.password_hash = otp.registration_password_hash
    otp.used = True
    s.add(user)
    s.add(otp)
    s.commit()
    return _issue_session(user, request, response, s)


@app.post("/api/auth/moderator")
def moderator_login(data: ModeratorLogin, request: Request, response: Response, s: Session = SessionDep):
    peer = request.client.host if request.client else ""
    local_demo = (
        os.getenv("DIGITAL_HIVE_LOCAL_DEMO") == "1"
        and peer in {"127.0.0.1", "::1", "testclient"}
        and not request.headers.get("x-forwarded-for")
    )
    if not local_demo:
        raise HTTPException(404, "not found")
    now = time.monotonic()
    attempts = [stamp for stamp in _moderator_attempts[peer] if now - stamp < 300]
    if len(attempts) >= 5:
        _moderator_attempts[peer] = attempts
        raise HTTPException(429, "too many login attempts")
    _moderator_attempts[peer] = [*attempts, now]
    if not secrets.compare_digest(data.username, "moderator") or not secrets.compare_digest(data.password, "1234"):
        raise HTTPException(401, "invalid credentials")
    user = s.exec(select(User).where(User.email == "moderator@digital-hive.local")).first()
    if not user:
        user = User(email="moderator@digital-hive.local", full_name="Модератор", role="admin")
        s.add(user)
        s.commit()
        s.refresh(user)
    elif user.is_blocked:
        raise HTTPException(403, "account is blocked")
    token = new_token()
    device = TrustedDevice(
        user_id=user.id,
        device_token_hash=digest(secrets.token_urlsafe(32)),
        session_token_hash=digest(token),
        ip_address=peer,
        user_agent=request.headers.get("user-agent", "")[:500],
    )
    s.add(device)
    s.commit()
    _set_auth_cookies(response, token)
    return {"access_token": token, "token_type": "bearer", "user": _user_payload(user)}


@app.post("/api/auth/worker")
def worker_login(data: WorkerLogin, request: Request, response: Response, s: Session = SessionDep):
    login = data.login.strip().casefold()
    worker = s.exec(select(Worker).where(Worker.login == login, Worker.active.is_(True))).first()
    registration = s.exec(select(WorkerRegistration).where(WorkerRegistration.login == login, WorkerRegistration.active.is_(True))).first()
    account_id = worker.account_user_id if worker else registration.account_user_id if registration else None
    account = s.get(User, account_id) if account_id else None
    if not account or account.is_blocked or not _password_matches(data.password, account.password_hash):
        raise HTTPException(401, "invalid login or password")
    result = _issue_session(account, request, response, s)
    result["user"]["role"] = "worker"
    result["invite_code"] = registration.invite_code if registration else None
    result["connected"] = worker is not None
    return result


@app.post("/api/worker-portal/register", status_code=201)
def worker_register(data: WorkerRegister, request: Request, response: Response, s: Session = SessionDep):
    login = data.login.strip().casefold()
    if _password_is_too_simple(data.password):
        raise HTTPException(422, "password is too simple")
    if s.exec(select(Worker).where(Worker.login == login)).first():
        raise HTTPException(409, "login is already in use")
    email = f"{login}@workers.digital-hive.local"
    if s.exec(select(User).where(User.email == email)).first():
        raise HTTPException(409, "login is already in use")
    account = User(email=email, full_name=data.full_name.strip(), role="worker", password_hash=_password_hash(data.password))
    s.add(account)
    s.flush()
    invite_code = secrets.token_hex(5).upper()
    while s.exec(select(WorkerRegistration).where(WorkerRegistration.invite_code == invite_code)).first():
        invite_code = secrets.token_hex(5).upper()
    registration = WorkerRegistration(account_user_id=account.id, login=login, invite_code=invite_code)
    s.add(registration)
    s.commit()
    s.refresh(registration)
    session = _issue_session(account, request, response, s)
    return {"registration_id": registration.id, "invite_code": invite_code, "full_name": account.full_name, **session}


@app.get("/api/push/public-key")
def push_public_key():
    return {"public_key": os.getenv("VAPID_PUBLIC_KEY", "")}


@app.post("/api/push/subscriptions", status_code=201)
def save_push_subscription(data: PushSubscriptionCreate, user: User = Depends(require_active_user), s: Session = SessionDep):
    if not data.keys.get("p256dh") or not data.keys.get("auth"):
        raise HTTPException(422, "invalid push keys")
    item = s.exec(select(PushSubscription).where(PushSubscription.endpoint == data.endpoint)).first()
    if item and item.user_id != user.id:
        item.user_id = user.id
    if not item:
        item = PushSubscription(user_id=user.id, endpoint=data.endpoint, p256dh=data.keys["p256dh"], auth=data.keys["auth"])
    else:
        item.p256dh, item.auth = data.keys["p256dh"], data.keys["auth"]
    s.add(item)
    s.commit()
    return {"subscribed": True}


async def _send_push(user_id: int, notification: UserNotification, s: Session) -> None:
    if not all(os.getenv(name) for name in ("VAPID_PUBLIC_KEY", "VAPID_PRIVATE_KEY", "VAPID_CLAIMS_EMAIL")):
        return
    try:
        from pywebpush import WebPushException, webpush
        subscriptions = s.exec(select(PushSubscription).where(PushSubscription.user_id == user_id)).all()
        for sub in subscriptions:
            try:
                await asyncio.to_thread(
                    webpush,
                    {"endpoint": sub.endpoint, "keys": {"p256dh": sub.p256dh, "auth": sub.auth}},
                    jsonable_encoder({"title": notification.title, "body": notification.body, "href": notification.href}),
                    vapid_private_key=os.environ["VAPID_PRIVATE_KEY"],
                    vapid_claims={"sub": os.environ["VAPID_CLAIMS_EMAIL"]},
                )
            except WebPushException as exc:
                if getattr(exc.response, "status_code", None) in (404, 410):
                    s.delete(sub)
            except Exception:
                continue
    except ImportError:
        return
    s.commit()


@app.get("/api/worker-portal/me")
def worker_portal_me(user: User = Depends(require_active_user), s: Session = SessionDep):
    worker = s.exec(select(Worker).where(Worker.account_user_id == user.id, Worker.active.is_(True))).first()
    registration = s.exec(select(WorkerRegistration).where(WorkerRegistration.account_user_id == user.id, WorkerRegistration.active.is_(True))).first()
    if not worker and not registration:
        raise HTTPException(403, "worker account required")
    return {"worker_id": worker.id if worker else None, "full_name": user.full_name, "login": registration.login if registration else (worker.login if worker else ""), "avatar_url": user.avatar_url, "invite_code": registration.invite_code if registration else None,
            "connected": worker is not None, "position": worker.position if worker else None,
            "apiary_name": s.get(Apiary, worker.apiary_id).name if worker and s.get(Apiary, worker.apiary_id) else None}


@app.patch("/api/worker-portal/me")
def update_worker_portal_me(data: WorkerProfileUpdate, user: User = Depends(require_active_user), s: Session = SessionDep):
    registration = s.exec(select(WorkerRegistration).where(WorkerRegistration.account_user_id == user.id)).first()
    worker = _worker_account(s, user)
    if not registration or (not registration.active and not worker):
        raise HTTPException(403, "worker account required")
    login = data.login.strip().casefold()
    duplicate_registration = s.exec(select(WorkerRegistration).where(WorkerRegistration.login == login, WorkerRegistration.id != registration.id)).first()
    duplicate_worker = s.exec(select(Worker).where(Worker.login == login, Worker.account_user_id != user.id)).first()
    if duplicate_registration or duplicate_worker:
        raise HTTPException(409, "login is already in use")
    if data.password and _password_is_too_simple(data.password):
        raise HTTPException(422, "password is too simple")
    registration.login = login
    user.full_name = data.full_name.strip()
    user.avatar_url = data.avatar_url
    if data.password:
        user.password_hash = _password_hash(data.password)
    if worker:
        worker.login = login
        s.add(worker)
    s.add(registration)
    s.add(user)
    s.commit()
    return {"full_name": user.full_name, "login": login, "avatar_url": user.avatar_url}


@app.post("/api/worker-portal/connect")
def connect_worker(data: WorkerConnect, user: User = Depends(require_active_user), s: Session = SessionDep):
    if _worker_account(s, user):
        raise HTTPException(403, "owner account required")
    _owned_apiary(data.apiary_id, s, user)
    registration = s.exec(select(WorkerRegistration).where(WorkerRegistration.invite_code == data.invite_code.strip().upper(), WorkerRegistration.active.is_(True), WorkerRegistration.connected_worker_id.is_(None))).first()
    if not registration:
        raise HTTPException(404, "invite code is invalid or already used")
    worker = Worker(owner_id=user.id, account_user_id=registration.account_user_id, apiary_id=data.apiary_id, login=registration.login,
                    position=data.position.strip(), salary_per_shift=data.salary_per_shift)
    s.add(worker)
    s.flush()
    registration.connected_worker_id = worker.id
    registration.active = False
    s.add(registration)
    s.commit()
    s.refresh(worker)
    return _worker_payload(worker, s)


@app.post("/api/auth/verify-code")
@app.post("/api/auth/otp/verify", include_in_schema=False)
def verify_auth_otp(data: AuthOtpVerify, request: Request, response: Response, x_device_token: str | None = Header(None), x_device_id: str | None = Header(None), s: Session = SessionDep):
    raise HTTPException(410, "use email and password sign in")


@app.get("/api/auth/me")
def auth_me(request: Request, user: User = Depends(require_active_user)):
    return {**_user_payload(user), **({"access_token": request.state.auth_session_token} if hasattr(request.state, "auth_session_token") else {})}


@app.get("/api/users/me")
def users_me(request: Request, user: User = Depends(require_active_user), s: Session = SessionDep):
    payload = _user_payload(user)
    worker = _worker_account(s, user)
    if worker:
        payload["role"] = "worker"
        payload["worker_id"] = worker.id
        payload["apiary_id"] = worker.apiary_id
    return {**payload, **({"access_token": request.state.auth_session_token} if hasattr(request.state, "auth_session_token") else {})}


@app.get("/api/users/{user_id}")
def public_user(user_id: int, s: Session = SessionDep):
    user = s.get(User, user_id)
    if not user:
        raise HTTPException(404, "user not found")
    listings = s.exec(select(RentalListing).where(RentalListing.owner_id == user_id, RentalListing.status == "approved")).all()
    cards = []
    for listing in listings:
        apiary, hive = s.get(Apiary, listing.apiary_id), s.get(Hive, listing.hive_id)
        if apiary and hive:
            cards.append(_public_listing_payload(listing, apiary, hive, s))
    return {key: _user_payload(user)[key] for key in ("id", "full_name", "bio", "avatar_url", "role", "created_at")} | {"listings": cards}


@app.patch("/api/auth/profile")
@app.patch("/api/users/me")
def update_auth_profile(data: ProfilePatch, user: User = Depends(require_active_user), s: Session = SessionDep):
    if user.is_blocked:
        raise HTTPException(403, user.block_reason or "account is blocked")
    for key, value in data.model_dump(exclude_unset=True).items():
        setattr(user, "full_name" if key == "name" else key, value.strip() if isinstance(value, str) else value)
    if not user.full_name:
        raise HTTPException(422, "name is required")
    s.add(user)
    s.commit()
    s.refresh(user)
    return _user_payload(user)


@app.post("/api/auth/avatar")
@app.post("/api/uploads")
async def upload_auth_avatar(file: UploadFile = File(...), user: User = Depends(require_active_user), s: Session = SessionDep):
    if user.is_blocked:
        raise HTTPException(403, user.block_reason or "account is blocked")
    allowed = {"image/jpeg": ".jpg", "image/png": ".png", "image/webp": ".webp"}
    suffix = allowed.get(file.content_type or "")
    if not suffix or Path(file.filename or "").suffix.lower() not in {suffix, ".jpeg" if suffix == ".jpg" else suffix}:
        raise HTTPException(415, "unsupported image type")
    content = await file.read(5 * 1024 * 1024 + 1)
    await file.close()
    if not content or len(content) > 5 * 1024 * 1024:
        raise HTTPException(413, "image must be between 1 byte and 5 MB")
    signatures = {".jpg": content.startswith(b"\xff\xd8\xff"), ".png": content.startswith(b"\x89PNG\r\n\x1a\n"),
                  ".webp": content.startswith(b"RIFF") and content[8:12] == b"WEBP"}
    if not signatures[suffix]:
        raise HTTPException(415, "file content does not match image type")
    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    name = f"{uuid4().hex}{suffix}"
    (UPLOAD_DIR / name).write_bytes(content)
    url = f"/static/uploads/{name}"
    return {"url": url, "avatar_url": url}


@app.post("/api/auth/logout", include_in_schema=False)
@app.post("/api/auth/logout")
def auth_logout(request: Request, authorization: str | None = Header(None), x_session_token: str | None = Header(None), s: Session = SessionDep):
    token = x_session_token or request.cookies.get("dh_session")
    if authorization and authorization.lower().startswith("bearer "):
        token = authorization[7:].strip()
    if token:
        device = s.exec(select(TrustedDevice).where(TrustedDevice.session_token_hash == digest(token))).first()
        if device:
            device.session_token_hash = ""
            s.add(device)
            for message in s.exec(select(AiChatMessage).where(AiChatMessage.user_id == device.user_id)).all():
                s.delete(message)
            s.commit()
    response = JSONResponse({"status": "ok"})
    response.delete_cookie("dh_session")
    # Keep the trusted device cookie and database record for same-device login.
    return response


def _mercury_font_path() -> Path:
    candidates = [
        Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts" / "arial.ttf",
        Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"),
        Path("/usr/share/fonts/truetype/liberation2/LiberationSans-Regular.ttf"),
    ]
    for candidate in candidates:
        if candidate.is_file():
            return candidate
    raise HTTPException(500, "Unicode TrueType font is unavailable for PDF generation")


def _mercury_pdf(document: dict) -> bytes:
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    from reportlab.pdfgen import canvas
    from reportlab.lib.utils import simpleSplit

    font_name = "MercuryUnicode"
    if font_name not in pdfmetrics.getRegisteredFontNames():
        pdfmetrics.registerFont(TTFont(font_name, str(_mercury_font_path())))
    buffer = BytesIO()
    pdf = canvas.Canvas(buffer, pagesize=(595, 842))
    pdf.setFont(font_name, 14)
    pdf.drawString(42, 795, "Демонстрационный документ ФГИС «Меркурий»")
    pdf.saveState()
    pdf.translate(300, 420)
    pdf.rotate(35)
    pdf.setFillColorRGB(0.86, 0.72, 0.68)
    pdf.setFont(font_name, 28)
    pdf.drawCentredString(0, 0, "ДЕМО · НЕ ОФИЦИАЛЬНЫЙ ВСД")
    pdf.restoreState()
    pdf.setFont(font_name, 9)
    y = 760
    for label, value in document.items():
        if label == "disclaimer":
            continue
        lines = simpleSplit(f"{label}: {value}", font_name, 9, 510)
        if y - len(lines) * 14 < 125:
            pdf.showPage()
            pdf.setFont(font_name, 9)
            y = 800
        for line in lines:
            pdf.drawString(42, y, line)
            y -= 14
        y -= 6
    pdf.setFillColorRGB(0.65, 0.12, 0.08)
    pdf.setFont(font_name, 10)
    disclaimer_lines = simpleSplit(MERCURY_DISCLAIMER, font_name, 10, 510)
    for index, line in enumerate(disclaimer_lines):
        pdf.drawString(42, 82 - index * 13, line)
    pdf.save()
    return buffer.getvalue()


@app.post("/api/fgis/mercury/vsd")
def create_demo_mercury_vsd(data: MercuryVSDRequest, s: Session = SessionDep):
    apiary = s.get(Apiary, data.apiary_id)
    if not apiary:
        raise HTTPException(404, "apiary not found")
    existing = next((document for document in _mercury_documents.values()
                     if document["batch_number"] == data.batch_number
                     and document["apiary"]["id"] == apiary.id), None)
    if existing:
        return existing
    document_id = str(uuid4())
    document = {
        "document_id": document_id,
        "issued_at": datetime.now(timezone.utc).isoformat(),
        "document_type": "DEMO_VSD",
        "disclaimer": MERCURY_DISCLAIMER,
        "apiary": {"id": apiary.id, "name": apiary.name, "region": apiary.region},
        "batch": data.model_dump(),
        **data.model_dump(),
    }
    _mercury_documents[document_id] = document
    return document


@app.get("/api/fgis/mercury/vsd/{document_id}/pdf")
def download_demo_mercury_vsd(document_id: str):
    document = _mercury_documents.get(document_id)
    if not document:
        raise HTTPException(404, "demo VSD not found in this API session")
    content = _mercury_pdf({
        "Номер документа": document["document_id"],
        "Дата оформления": document["issued_at"],
        "Пасека": f"{document['apiary']['name']}, {document['apiary']['region']}",
        "Получатель": document["recipient"],
        "Продукция": document["product_name"],
        "Масса партии, кг": document["weight_kg"],
        "Номер партии": document["batch_number"],
        "Дата выработки": document["production_date"],
        "Годен до": document["expiry_date"],
        "Заключение ветсанэкспертизы": document["examination_conclusion"],
        "disclaimer": document["disclaimer"],
    })
    return Response(content=content, media_type="application/pdf", headers={"Content-Disposition": f'attachment; filename="demo-mercury-vsd-{document_id}.pdf"'})


@app.get("/api/rentals/listings")
def list_rental_listings(
    status: Optional[str] = None, region: str | None = None, min_rating: float = 0,
    q: str | None = None, x_moderator_token: str | None = Header(None), s: Session = SessionDep,
):
    query = select(RentalListing).order_by(RentalListing.id.desc())
    if status is not None:
        _moderator_required(x_moderator_token)
        if status not in {"draft", "pending", "approved", "rejected"}:
            raise HTTPException(422, "invalid listing status")
        query = query.where(RentalListing.status == status)
    else:
        query = query.where(RentalListing.status == "approved")
    listings = s.exec(query).all()
    if region:
        listings = [item for item in listings if region.casefold() in ((s.get(Apiary, item.apiary_id).region if item.apiary_id and s.get(Apiary, item.apiary_id) else "").casefold())]
    if min_rating:
        listings = [item for item in listings if item.rating_avg >= min_rating]
    if q:
        term = q.casefold()
        listings = [item for item in listings if term in item.title.casefold() or term in item.description.casefold()]
    return [_public_listing_payload(item, s.get(Apiary, item.apiary_id), s.get(Hive, item.hive_id), s) for item in listings if s.get(Apiary, item.apiary_id) and s.get(Hive, item.hive_id)]


@app.get("/api/rentals/listings/my")
def my_rental_listings(user: User = Depends(require_active_user), s: Session = SessionDep):
    return [_listing_payload(item) | {"moderation_status": item.status, "photos": [p.model_dump() for p in s.exec(select(RentalListingPhoto).where(RentalListingPhoto.listing_id == item.id)).all()]} for item in s.exec(select(RentalListing).where(RentalListing.owner_id == user.id).order_by(RentalListing.id.desc())).all()]


@app.get("/api/rentals/listings/{listing_id}")
def get_rental_listing(listing_id: int, user: User | None = Depends(optional_user), s: Session = SessionDep):
    listing = s.get(RentalListing, listing_id)
    if not listing or (listing.status != "approved" and (not user or (user.id != listing.owner_id and user.role != "admin"))):
        raise HTTPException(404, "listing not found")
    apiary = s.get(Apiary, listing.apiary_id)
    hive = s.get(Hive, listing.hive_id)
    if not apiary or not hive or hive.apiary_id != apiary.id:
        raise HTTPException(404, "listing not found")
    return _public_listing_payload(listing, apiary, hive, s)


@app.post("/api/rentals/listings/{listing_id}/orders", status_code=201)
def create_rental_order(
    listing_id: int, data: RentalOrderCreate,
    request: Request,
    x_demo_seed: str | None = Header(None),
    x_forwarded_for: str | None = Header(None), s: Session = SessionDep,
):
    listing = s.get(RentalListing, listing_id)
    if not listing or listing.status != "approved":
        raise HTTPException(404, "listing not found")
    renter_name = data.renter_name
    if not renter_name:
        raise HTTPException(422, "renter name is required")
    client_host = request.client.host if request.client else ""
    demo_seed = (
        x_demo_seed == "true"
        and client_host in {"127.0.0.1", "::1", "testclient"}
        and not x_forwarded_for
        and not request.headers.get("x-forwarded-for")
    )
    if demo_seed:
        existing_demo = s.exec(select(RentalEmailOrder).where(
            RentalEmailOrder.listing_id == listing.id,
            RentalEmailOrder.renter_email == data.renter_email,
            RentalEmailOrder.renter_name == renter_name,
        )).first()
        if existing_demo:
            token = new_token()
            expiry = datetime.now(timezone.utc) + timedelta(days=30)
            existing_demo.access_token_hash = digest(token)
            existing_demo.access_expires_at = expiry
            s.add(existing_demo)
            s.add(RentalEmailAccess(
                email=existing_demo.renter_email, code_hash=digest(new_token()),
                expires_at=expiry, verified_at=datetime.now(timezone.utc),
                access_token_hash=digest(token), access_expires_at=expiry,
            ))
            s.commit()
            return {"id": existing_demo.id, "listing_id": existing_demo.listing_id,
                    "status": existing_demo.status, "created_at": existing_demo.created_at,
                    "created": False, "access_token": token}
    order = RentalEmailOrder(
        listing_id=listing.id, renter_name=renter_name, label_text=data.label_text,
        renter_email=data.renter_email,
    )
    code = new_code()
    order.verification_code_hash = digest(code)
    order.verification_expires_at = datetime.now(timezone.utc) + timedelta(minutes=10)
    s.add(RentalEmailAccess(
        email=order.renter_email,
        code_hash=order.verification_code_hash,
        expires_at=order.verification_expires_at,
    ))
    s.add(order)
    s.commit()
    s.refresh(order)
    if demo_seed:
        order.email_verified_at = datetime.now(timezone.utc)
        token = new_token()
        access_expires_at = datetime.now(timezone.utc) + timedelta(days=30)
        access = RentalEmailAccess(
            email=order.renter_email, code_hash=digest(new_token()),
            expires_at=access_expires_at, verified_at=order.email_verified_at,
            access_token_hash=digest(token), access_expires_at=access_expires_at,
        )
        s.add(access)
        order.access_token_hash = digest(token)
        order.access_expires_at = access_expires_at
        s.add(order)
        s.commit()
        s.refresh(order)
        return {"id": order.id, "listing_id": order.listing_id, "status": order.status,
                "created_at": order.created_at, "created": True, "access_token": token}
    try:
        send_verification_code(order.renter_email, code)
    except RentalEmailConfigurationError as exc:
        raise HTTPException(503, str(exc)) from exc
    except (OSError, smtplib.SMTPException) as exc:
        raise HTTPException(502, "verification email could not be sent") from exc
    return {"id": order.id, "listing_id": order.listing_id, "status": order.status, "created_at": order.created_at}


@app.post("/api/rentals/email/request-code", status_code=202)
def request_renter_email_code(data: RentalEmailRequest, s: Session = SessionDep):
    email = data.email.strip().lower()
    if len(email) > 254 or not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", email):
        raise HTTPException(422, "invalid email address")
    if not s.exec(select(RentalEmailOrder.id).where(RentalEmailOrder.renter_email == email)).first():
        raise HTTPException(404, "no orders found for this email")
    code = new_code()
    access = RentalEmailAccess(
        email=email, code_hash=digest(code),
        expires_at=datetime.now(timezone.utc) + timedelta(minutes=10),
    )
    s.add(access)
    s.commit()
    try:
        send_verification_code(email, code)
    except RentalEmailConfigurationError as exc:
        raise HTTPException(503, str(exc)) from exc
    except (OSError, smtplib.SMTPException) as exc:
        raise HTTPException(502, "verification email could not be sent") from exc
    return {"status": "sent"}


@app.post("/api/rentals/email/verify")
def verify_renter_email(data: RentalEmailCode, s: Session = SessionDep):
    email = data.email.strip().lower()
    now = datetime.now(timezone.utc)
    access = s.exec(
        select(RentalEmailAccess).where(
            RentalEmailAccess.email == email,
            RentalEmailAccess.verified_at.is_(None),
            RentalEmailAccess.expires_at > now,
        ).order_by(RentalEmailAccess.id.desc())
    ).first()
    if not access:
        raise HTTPException(400, "invalid or expired verification code")
    if access.attempts >= 5:
        access.code_hash = ""
        access.expires_at = now
        s.add(access)
        s.commit()
        raise HTTPException(400, "invalid or expired verification code")
    if not matches(data.code, access.code_hash):
        access.attempts += 1
        if access.attempts >= 5:
            access.code_hash = ""
            access.expires_at = now
        s.add(access)
        s.commit()
        raise HTTPException(400, "invalid or expired verification code")
    token = new_token()
    access.verified_at = now
    access.access_token_hash = digest(token)
    access.access_expires_at = now + timedelta(days=30)
    orders = s.exec(
        select(RentalEmailOrder).where(RentalEmailOrder.renter_email == email)
    ).all()
    for order in orders:
        order.email_verified_at = now
        order.verification_code_hash = None
        order.verification_expires_at = None
        order.access_token_hash = digest(token)
        order.access_expires_at = access.access_expires_at
        s.add(order)
    s.add(access)
    s.commit()
    return {"access_token": token, "token_type": "bearer", "expires_at": access.access_expires_at}


@app.get("/api/rentals/orders")
def list_renter_orders(authorization: str | None = Header(None), s: Session = SessionDep):
    scheme, _, token = (authorization or "").partition(" ")
    if scheme.lower() != "bearer" or not token:
        raise HTTPException(401, "bearer access token required")
    now = datetime.now(timezone.utc)
    token_hash = digest(token)
    owner = s.exec(select(RentalEmailAccess).where(
        RentalEmailAccess.access_token_hash == token_hash,
        RentalEmailAccess.access_expires_at > now,
    )).first()
    if not owner:
        raise HTTPException(401, "invalid or expired access token")
    result = []
    orders = s.exec(
        select(RentalEmailOrder).where(RentalEmailOrder.renter_email == owner.email)
        .order_by(RentalEmailOrder.created_at.desc())
    ).all()
    for order in orders:
        listing = s.get(RentalListing, order.listing_id)
        if not listing:
            continue
        apiary = s.get(Apiary, listing.apiary_id)
        hive = s.get(Hive, listing.hive_id)
        if not apiary or not hive or hive.apiary_id != apiary.id:
            continue
        result.append({
            "id": order.id, "listing_id": listing.id, "status": order.status, "created_at": order.created_at,
            "listing": _public_listing_payload(listing, apiary, hive),
        })
    return result

@app.post("/api/rentals/listings", status_code=201)
def create_rental_listing(data: RentalListingCreate, user: User = Depends(require_active_user), s: Session = SessionDep):
    title = data.title.strip()
    if not title or len(title) > 160:
        raise HTTPException(422, "title must contain 1 to 160 characters")
    apiary = s.get(Apiary, data.apiary_id) if data.apiary_id else None
    if data.apiary_id and not apiary:
        raise HTTPException(404, "apiary not found")
    hive = s.get(Hive, data.hive_id) if data.hive_id else None
    if data.hive_id and (not hive or not apiary or hive.apiary_id != apiary.id):
        raise HTTPException(422, "hive does not belong to apiary")
    if not apiary:
        apiary = s.exec(select(Apiary).where(Apiary.owner_id == user.id).order_by(Apiary.id)).first()
        if not apiary:
            raise HTTPException(422, "an owned apiary is required")
    if not hive:
        hive = s.exec(select(Hive).where(Hive.apiary_id == apiary.id).order_by(Hive.number)).first()
    if not hive:
        raise HTTPException(422, "an apiary with at least one hive is required")
    listing = RentalListing(
        apiary_id=apiary.id, hive_id=hive.id, owner_id=user.id, title=title,
        description=data.description.strip(), price_rub=data.price_rub,
        price_per_day=data.price_per_day, terms=data.terms, address=data.address,
        price_info=data.price_info, hives_available=data.hives_available,
        status="pending" if data.photo_urls or data.terms is not None or data.price_per_day is not None else "draft",
    )
    s.add(listing)
    s.commit()
    s.refresh(listing)
    for url in data.photo_urls:
        s.add(RentalListingPhoto(listing_id=listing.id, url=url))
    s.commit()
    return _listing_payload(listing) | {"id": listing.id, "moderation_status": listing.status, "photos": [p.model_dump() for p in s.exec(select(RentalListingPhoto).where(RentalListingPhoto.listing_id == listing.id)).all()]}


def owned_listing(listing_id: int, user: User, s: Session) -> RentalListing:
    listing = s.get(RentalListing, listing_id)
    if not listing:
        raise HTTPException(404, "listing not found")
    if listing.owner_id != user.id and user.role != "admin":
        raise HTTPException(403, "listing access denied")
    return listing


@app.patch("/api/rentals/listings/{listing_id}")
def update_rental_listing(listing_id: int, data: RentalListingUpdate, user: User = Depends(require_active_user), s: Session = SessionDep):
    listing = owned_listing(listing_id, user, s)
    changes = data.model_dump(exclude_unset=True)
    for key, value in changes.items():
        setattr(listing, key, value)
    if changes and user.role != "admin":
        listing.status = "pending"
    s.add(listing)
    s.commit()
    s.refresh(listing)
    return _listing_payload(listing)


@app.delete("/api/rentals/listings/{listing_id}", status_code=204)
def delete_rental_listing(listing_id: int, user: User = Depends(require_active_user), s: Session = SessionDep):
    listing = owned_listing(listing_id, user, s)
    for photo in s.exec(select(RentalListingPhoto).where(RentalListingPhoto.listing_id == listing_id)).all():
        s.delete(photo)
    s.delete(listing)
    s.commit()


@app.post("/api/rentals/listings/{listing_id}/photos", status_code=201)
def add_listing_photo(listing_id: int, data: PhotoCreate, user: User = Depends(require_active_user), s: Session = SessionDep):
    owned_listing(listing_id, user, s)
    photo = RentalListingPhoto(listing_id=listing_id, url=data.url, caption=data.caption)
    s.add(photo)
    s.commit()
    s.refresh(photo)
    return photo


@app.delete("/api/rentals/listings/{listing_id}/photos/{photo_id}", status_code=204)
def delete_listing_photo(listing_id: int, photo_id: int, user: User = Depends(require_active_user), s: Session = SessionDep):
    owned_listing(listing_id, user, s)
    photo = s.get(RentalListingPhoto, photo_id)
    if not photo or photo.listing_id != listing_id:
        raise HTTPException(404, "photo not found")
    s.delete(photo)
    s.commit()


@app.get("/api/rentals/listings/{listing_id}/reviews")
def list_listing_reviews(listing_id: int, s: Session = SessionDep):
    if not s.get(RentalListing, listing_id):
        raise HTTPException(404, "listing not found")
    reviews = s.exec(select(RentalReview).where(RentalReview.listing_id == listing_id).order_by(RentalReview.created_at.desc())).all()
    result = []
    for review in reviews:
        author = s.get(User, review.author_id)
        photos = s.exec(select(RentalReviewPhoto).where(RentalReviewPhoto.review_id == review.id)).all()
        result.append({**review.model_dump(), "author": {"id": author.id, "full_name": author.full_name, "avatar_url": author.avatar_url} if author else None, "photos": [p.url for p in photos]})
    return result


def refresh_listing_rating(listing: RentalListing, s: Session) -> None:
    reviews = s.exec(select(RentalReview).where(RentalReview.listing_id == listing.id)).all()
    listing.reviews_count = len(reviews)
    listing.rating_avg = round(sum(review.rating for review in reviews) / len(reviews), 2) if reviews else 0.0
    s.add(listing)


@app.post("/api/rentals/listings/{listing_id}/reviews", status_code=201)
def create_listing_review(listing_id: int, data: ReviewCreate, user: User = Depends(require_active_user), s: Session = SessionDep):
    listing = s.get(RentalListing, listing_id)
    if not listing or listing.status != "approved":
        raise HTTPException(404, "listing not found")
    if listing.owner_id == user.id:
        raise HTTPException(400, "cannot review your own listing")
    review = RentalReview(listing_id=listing_id, author_id=user.id, rating=data.rating, comment=data.comment.strip())
    s.add(review)
    s.flush()
    for url in data.photo_urls:
        s.add(RentalReviewPhoto(review_id=review.id, url=url))
    refresh_listing_rating(listing, s)
    s.commit()
    s.refresh(review)
    return {**review.model_dump(), "photos": data.photo_urls, "author": {"id": user.id, "full_name": user.full_name, "avatar_url": user.avatar_url}}


@app.delete("/api/rentals/reviews/{review_id}", status_code=204)
def delete_listing_review(review_id: int, user: User = Depends(require_active_user), s: Session = SessionDep):
    review = s.get(RentalReview, review_id)
    if not review:
        raise HTTPException(404, "review not found")
    if review.author_id != user.id and user.role != "admin":
        raise HTTPException(403, "review access denied")
    listing = s.get(RentalListing, review.listing_id)
    for photo in s.exec(select(RentalReviewPhoto).where(RentalReviewPhoto.review_id == review_id)).all():
        s.delete(photo)
    s.delete(review)
    if listing:
        refresh_listing_rating(listing, s)
    s.commit()


@app.post("/api/reports", status_code=201)
def create_user_report(data: ReportCreate, user: User = Depends(require_active_user), s: Session = SessionDep):
    if data.target_user_id == user.id:
        raise HTTPException(400, "cannot report yourself")
    if not s.get(User, data.target_user_id):
        raise HTTPException(404, "target user not found")
    if data.listing_id is not None and not s.get(RentalListing, data.listing_id):
        raise HTTPException(404, "listing not found")
    report = UserReport(reporter_id=user.id, **data.model_dump())
    s.add(report)
    s.commit()
    s.refresh(report)
    return report


@app.post("/api/rentals/listings/{listing_id}/submit")
def submit_rental_listing(
    listing_id: int, x_moderator_token: str | None = Header(None), s: Session = SessionDep,
):
    _moderator_required(x_moderator_token)
    listing = s.get(RentalListing, listing_id)
    if not listing:
        raise HTTPException(404, "listing not found")
    if listing.status != "draft":
        raise HTTPException(409, "only draft listings can be submitted")
    listing.status = "pending"
    s.add(listing)
    s.commit()
    s.refresh(listing)
    return _listing_payload(listing)


@app.post("/api/rentals/listings/{listing_id}/moderate")
def moderate_rental_listing(
    listing_id: int, data: RentalModeration, x_moderator_token: str | None = Header(None), s: Session = SessionDep,
):
    _moderator_required(x_moderator_token)
    listing = s.get(RentalListing, listing_id)
    if not listing:
        raise HTTPException(404, "listing not found")
    if listing.status != "pending":
        raise HTTPException(409, "only pending listings can be moderated")
    listing.status = data.status
    listing.moderation_comment = data.comment
    s.add(listing)
    s.commit()
    s.refresh(listing)
    return _listing_payload(listing)


def _admin_booking_payload(order: RentalEmailOrder, s: Session) -> dict:
    listing = s.get(RentalListing, order.listing_id)
    renter = order.renter_email
    return {"id": order.id, "listing_id": order.listing_id, "listing_title": listing.title if listing else None,
            "renter_name": order.renter_name, "renter_email": renter, "status": order.status,
            "created_at": order.created_at}


@app.get("/api/admin/stats")
def admin_stats(_: User = Depends(require_admin), s: Session = SessionDep):
    return {
        "users": s.exec(select(User)).all().__len__(),
        "blocked_users": len(s.exec(select(User).where(User.is_blocked == True)).all()),  # noqa: E712
        "listings": len(s.exec(select(RentalListing)).all()),
        "pending_listings": len(s.exec(select(RentalListing).where(RentalListing.status == "pending")).all()),
        "bookings": len(s.exec(select(RentalEmailOrder)).all()),
        "open_reports": len(s.exec(select(UserReport).where(UserReport.status == "open")).all()),
    }


@app.get("/api/admin/listings")
def admin_listings(status: str | None = None, _: User = Depends(require_admin), s: Session = SessionDep):
    if status is not None and status not in {"draft", "pending", "approved", "rejected"}:
        raise HTTPException(422, "invalid listing status")
    query = select(RentalListing).order_by(RentalListing.created_at.desc(), RentalListing.id.desc())
    if status:
        query = query.where(RentalListing.status == status)
    return [_listing_payload(item) | {"owner": _user_payload(s.get(User, item.owner_id)) if item.owner_id and s.get(User, item.owner_id) else None}
            for item in s.exec(query).all()]


@app.patch("/api/admin/listings/{listing_id}")
def admin_moderate_listing(listing_id: int, data: RentalModeration, _: User = Depends(require_admin), s: Session = SessionDep):
    listing = s.get(RentalListing, listing_id)
    if not listing:
        raise HTTPException(404, "listing not found")
    if listing.status != "pending":
        raise HTTPException(409, "only pending listings can be moderated")
    listing.status = data.status
    listing.moderation_comment = data.comment
    s.add(listing)
    s.commit()
    s.refresh(listing)
    return _listing_payload(listing)


@app.get("/api/admin/bookings")
def admin_bookings(status: str | None = None, _: User = Depends(require_admin), s: Session = SessionDep):
    if status is not None and status not in {"new", "paid", "active", "finished"}:
        raise HTTPException(422, "invalid booking status")
    query = select(RentalEmailOrder).order_by(RentalEmailOrder.created_at.desc(), RentalEmailOrder.id.desc())
    if status:
        query = query.where(RentalEmailOrder.status == status)
    return [_admin_booking_payload(item, s) for item in s.exec(query).all()]


@app.patch("/api/admin/bookings/{booking_id}")
def admin_update_booking(booking_id: int, data: AdminBookingUpdate, _: User = Depends(require_admin), s: Session = SessionDep):
    booking = s.get(RentalEmailOrder, booking_id)
    if not booking:
        raise HTTPException(404, "booking not found")
    booking.status = data.status
    s.add(booking)
    s.commit()
    s.refresh(booking)
    return _admin_booking_payload(booking, s)


@app.get("/api/admin/applications")
def admin_applications(_: User = Depends(require_admin), s: Session = SessionDep):
    query = select(RentalEmailOrder).order_by(RentalEmailOrder.created_at.desc(), RentalEmailOrder.id.desc())
    return [_admin_booking_payload(item, s) for item in s.exec(query).all()]


@app.patch("/api/admin/applications/{application_id}")
def admin_update_application(application_id: int, data: AdminApplicationUpdate, _: User = Depends(require_admin), s: Session = SessionDep):
    application = s.get(RentalEmailOrder, application_id)
    if not application:
        raise HTTPException(404, "application not found")
    application.status = data.status
    s.add(application)
    s.commit()
    s.refresh(application)
    return _admin_booking_payload(application, s)


@app.get("/api/admin/reports")
def admin_reports(status: str | None = None, _: User = Depends(require_admin), s: Session = SessionDep):
    if status is not None and status not in {"open", "resolved", "rejected"}:
        raise HTTPException(422, "invalid report status")
    query = select(UserReport).order_by(UserReport.created_at.desc(), UserReport.id.desc())
    if status:
        query = query.where(UserReport.status == status)
    return [{**report.model_dump(), "reporter": _user_payload(s.get(User, report.reporter_id)),
             "target_user": _user_payload(s.get(User, report.target_user_id))} for report in s.exec(query).all()]


@app.patch("/api/admin/reports/{report_id}")
def admin_update_report(report_id: int, data: AdminReportUpdate, _: User = Depends(require_admin), s: Session = SessionDep):
    report = s.get(UserReport, report_id)
    if not report:
        raise HTTPException(404, "report not found")
    if data.block_target_user:
        target = s.get(User, report.target_user_id)
        if target:
            target.is_blocked = True
            target.block_reason = (data.block_reason or "").strip() or "blocked by administrator"
            s.add(target)
    report.status = data.status
    report.admin_note = data.admin_note
    report.resolved_at = datetime.now(timezone.utc)
    s.add(report)
    s.commit()
    s.refresh(report)
    return report


@app.get("/api/admin/users")
def admin_users(q: str | None = None, _: User = Depends(require_admin), s: Session = SessionDep):
    users = s.exec(select(User).order_by(User.created_at.desc(), User.id.desc())).all()
    if q:
        term = q.casefold()
        users = [user for user in users if term in user.email.casefold() or term in user.full_name.casefold()]
    return [_user_payload(user) | {"is_blocked": user.is_blocked, "block_reason": user.block_reason} for user in users]


@app.patch("/api/admin/users/{user_id}/block")
def admin_block_user(user_id: int, data: AdminUserUpdate, admin: User = Depends(require_admin), s: Session = SessionDep):
    user = s.get(User, user_id)
    if not user:
        raise HTTPException(404, "user not found")
    if user.id == admin.id and data.is_blocked:
        raise HTTPException(400, "cannot block yourself")
    user.is_blocked = data.is_blocked
    user.block_reason = (data.block_reason or "").strip() or None if data.is_blocked else None
    s.add(user)
    s.commit()
    s.refresh(user)
    return _user_payload(user) | {"is_blocked": user.is_blocked, "block_reason": user.block_reason}


PESTICIDE_RADIUS_M = 3000.0
EARTH_RADIUS_M = 6_371_000.0


def _valid_coordinate(lat: object, lon: object) -> bool:
    return (
        isinstance(lat, (int, float))
        and isinstance(lon, (int, float))
        and isfinite(lat)
        and isfinite(lon)
        and -90 <= lat <= 90
        and -180 <= lon <= 180
    )


def _polygon_points(field: PesticideField) -> list[tuple[float, float]] | None:
    if not isinstance(field.polygon, list) or len(field.polygon) < 3:
        return None
    points: list[tuple[float, float]] = []
    for point in field.polygon:
        if not isinstance(point, (list, tuple)) or len(point) != 2:
            return None
        lat, lon = point
        if not _valid_coordinate(lat, lon):
            return None
        points.append((float(lat), float(lon)))
    return points


def _valid_field(field: PesticideField) -> bool:
    return (
        isinstance(field.hazard_class, int)
        and 1 <= field.hazard_class <= 4
        and _utc(field.treated_at) <= _utc(field.safe_after)
    )


def _distance_meters(lat: float, lon: float, polygon: list[tuple[float, float]]) -> float:
    """Return the shortest surface distance from a coordinate to a polygon."""
    scale_lat = radians(lat)
    cos_lat = max(cos(scale_lat), 0.01)

    def project(point: tuple[float, float]) -> tuple[float, float]:
        return (radians(point[1] - lon) * EARTH_RADIUS_M * cos_lat, radians(point[0] - lat) * EARTH_RADIUS_M)

    projected = [project(point) for point in polygon]
    inside = False
    for index, (x1, y1) in enumerate(projected):
        x2, y2 = projected[(index + 1) % len(projected)]
        if (y1 > 0) != (y2 > 0) and 0 < (x2 - x1) * (-y1) / (y2 - y1) + x1:
            inside = not inside
    if inside:
        return 0.0

    nearest = float("inf")
    for index, start in enumerate(projected):
        end = projected[(index + 1) % len(projected)]
        dx, dy = end[0] - start[0], end[1] - start[1]
        length_squared = dx * dx + dy * dy
        position = ((-start[0] * dx - start[1] * dy) / length_squared) if length_squared else 0
        position = max(0.0, min(1.0, position))
        nearest = min(nearest, sqrt((start[0] + position * dx) ** 2 + (start[1] + position * dy) ** 2))
    return nearest


def _pesticide_payload(field: PesticideField, *, distance_m: float | None = None, now: datetime | None = None) -> dict:
    now = now or datetime.now(timezone.utc)
    treated_at = _utc(field.treated_at)
    safe_after = _utc(field.safe_after)
    payload = {
        "id": field.id,
        "name": field.name,
        "owner": field.owner,
        "chemical": field.chemical,
        "hazard_class": field.hazard_class,
        "polygon": field.polygon,
        "treated_at": treated_at,
        "safe_after": safe_after,
        "is_active": safe_after > now,
    }
    if distance_m is not None:
        payload["distance_m"] = round(distance_m, 1)
        payload["risk_level"] = "critical" if field.hazard_class == 1 else "warning" if field.hazard_class <= 3 else "info"
    return payload


@app.get("/api/health")
def health():
    return {"status": "ok"}


def _visible_apiaries(s: Session, user: User):
    return s.exec(select(Apiary).where(Apiary.owner_id == user.id).order_by(Apiary.id)).all()


def _owned_apiary(apiary_id: int, s: Session, user: User) -> Apiary:
    apiary = s.get(Apiary, apiary_id)
    if not apiary or apiary.owner_id != user.id:
        raise HTTPException(404, "apiary not found")
    return apiary


def _ensure_local_demo_pesticide(apiary: Apiary, s: Session) -> None:
    """Keep the local demo map useful even when an old database predates demo fields."""
    if os.getenv("DIGITAL_HIVE_LOCAL_DEMO") != "1":
        return
    name = f"Демо-обработка · {apiary.name}"
    field = s.exec(select(PesticideField).where(PesticideField.name == name)).first()
    if field:
        return
    lat, lon = float(apiary.lat), float(apiary.lon)
    field = PesticideField(
        name=name,
        owner="Демо-агрохозяйство",
        chemical="Средство защиты растений (демо)",
        hazard_class=2,
        polygon=[[lat + 0.010, lon + 0.010], [lat + 0.010, lon + 0.017], [lat + 0.015, lon + 0.017], [lat + 0.015, lon + 0.010]],
        treated_at=datetime.now(timezone.utc) - timedelta(hours=4),
        safe_after=datetime.now(timezone.utc) + timedelta(days=2),
    )
    s.add(field)
    s.commit()


@app.get("/api/apiaries", response_model=list[Apiary])
def list_apiaries(user: User = Depends(require_active_user), s: Session = SessionDep):
    worker = _worker_account(s, user)
    if worker:
        apiary = s.get(Apiary, worker.apiary_id)
        return [apiary] if apiary else []
    return _visible_apiaries(s, user)


@app.get("/api/pesticides")
def list_pesticides(s: Session = SessionDep):
    now = datetime.now(timezone.utc)
    return [_pesticide_payload(field, now=now) for field in s.exec(select(PesticideField).order_by(PesticideField.id)).all()]


@app.get("/api/apiaries/{apiary_id}/risks")
def apiary_pesticide_risks(apiary_id: int, user: User = Depends(require_active_user), s: Session = SessionDep):
    apiary = _owned_apiary(apiary_id, s, user)
    _ensure_local_demo_pesticide(apiary, s)
    if not _valid_coordinate(apiary.lat, apiary.lon):
        raise HTTPException(422, "apiary coordinates are invalid")

    now = datetime.now(timezone.utc)
    fields = []
    for field in s.exec(select(PesticideField).order_by(PesticideField.id)).all():
        if not _valid_field(field):
            continue
        polygon = _polygon_points(field)
        if polygon is None:
            continue
        distance_m = _distance_meters(apiary.lat, apiary.lon, polygon)
        if distance_m <= PESTICIDE_RADIUS_M:
            fields.append(_pesticide_payload(field, distance_m=distance_m, now=now))
    warnings = [field for field in fields if field["is_active"]]
    return {
        "apiary_id": apiary_id,
        "apiary_name": apiary.name,
        "coordinates": {"lat": apiary.lat, "lon": apiary.lon},
        "radius_m": PESTICIDE_RADIUS_M,
        "fields": fields,
        "warnings": warnings,
    }


@app.get("/api/apiaries/{apiary_id}/weather")
def apiary_weather(apiary_id: int, user: User = Depends(require_active_user), s: Session = SessionDep):
    apiary = _owned_apiary(apiary_id, s, user)
    if not (-90 <= apiary.lat <= 90 and -180 <= apiary.lon <= 180):
        raise HTTPException(422, "apiary coordinates are invalid")
    try:
        return {"apiary_id": apiary_id, "apiary_name": apiary.name, "coordinates": {"lat": apiary.lat, "lon": apiary.lon}, **get_weather(apiary.lat, apiary.lon)}
    except WeatherProviderError as exc:
        raise HTTPException(502, str(exc)) from exc


@app.post("/api/apiaries", response_model=Apiary, status_code=201)
def create_apiary(data: ApiaryCreate, user: User = Depends(require_active_user), s: Session = SessionDep):
    obj = Apiary.model_validate(data, update={"owner_id": user.id})
    s.add(obj)
    s.commit()
    s.refresh(obj)
    return obj


@app.get("/api/apiaries/{apiary_id}")
def get_apiary(apiary_id: int, user: User = Depends(require_active_user), s: Session = SessionDep):
    worker = _worker_account(s, user)
    apiary = s.get(Apiary, apiary_id) if worker and worker.apiary_id == apiary_id else _owned_apiary(apiary_id, s, user)
    hives = s.exec(select(Hive).where(Hive.apiary_id == apiary_id).order_by(Hive.number)).all()
    photos = s.exec(select(ApiaryPhoto).where(ApiaryPhoto.apiary_id == apiary_id).order_by(ApiaryPhoto.created_at.desc(), ApiaryPhoto.id.desc())).all()
    happiness = []
    for hive in hives:
        latest = s.exec(select(Reading).where(Reading.hive_id == hive.id).order_by(Reading.ts.desc(), Reading.id.desc())).first()
        if latest:
            history = s.exec(select(Reading).where(Reading.hive_id == hive.id, Reading.ts >= latest.ts - timedelta(hours=24), Reading.ts < latest.ts).order_by(Reading.ts)).all()
            happiness.append({"hive_id": hive.id, **happiness_index(latest, history)})
    return {**apiary.model_dump(), "hives": [hive.model_dump() for hive in hives], "photos": [photo.model_dump() for photo in photos], "happiness": happiness}


@app.patch("/api/apiaries/{apiary_id}", response_model=Apiary)
def update_apiary(apiary_id: int, data: ApiaryUpdate, user: User = Depends(require_active_user), s: Session = SessionDep):
    apiary = _owned_apiary(apiary_id, s, user)
    for key, value in data.model_dump(exclude_unset=True).items():
        setattr(apiary, key, value)
    s.add(apiary)
    s.commit()
    s.refresh(apiary)
    return apiary


@app.delete("/api/apiaries/{apiary_id}", status_code=204)
def delete_apiary(apiary_id: int, user: User = Depends(require_active_user), s: Session = SessionDep):
    apiary = _owned_apiary(apiary_id, s, user)
    if s.exec(select(Hive).where(Hive.apiary_id == apiary_id)).first():
        raise HTTPException(409, "apiary with hives cannot be deleted")
    for photo in s.exec(select(ApiaryPhoto).where(ApiaryPhoto.apiary_id == apiary_id)).all():
        s.delete(photo)
    s.delete(apiary)
    s.commit()


@app.post("/api/apiaries/{apiary_id}/photos", response_model=ApiaryPhoto, status_code=201)
def create_apiary_photo(apiary_id: int, data: ApiaryPhotoCreate, user: User = Depends(require_active_user), s: Session = SessionDep):
    _owned_apiary(apiary_id, s, user)
    photo = ApiaryPhoto(apiary_id=apiary_id, url=data.url, title=data.title)
    s.add(photo)
    s.commit()
    s.refresh(photo)
    return photo


@app.get("/api/apiaries/{apiary_id}/photos", response_model=list[ApiaryPhoto])
def list_apiary_photos(apiary_id: int, user: User = Depends(require_active_user), s: Session = SessionDep):
    _owned_apiary(apiary_id, s, user)
    return s.exec(select(ApiaryPhoto).where(ApiaryPhoto.apiary_id == apiary_id).order_by(ApiaryPhoto.created_at.desc(), ApiaryPhoto.id.desc())).all()


@app.patch("/api/apiaries/{apiary_id}/photos/{photo_id}", response_model=ApiaryPhoto)
def update_apiary_photo(apiary_id: int, photo_id: int, data: ApiaryPhotoUpdate, user: User = Depends(require_active_user), s: Session = SessionDep):
    _owned_apiary(apiary_id, s, user)
    photo = s.get(ApiaryPhoto, photo_id)
    if not photo or photo.apiary_id != apiary_id:
        raise HTTPException(404, "photo not found")
    for key, value in data.model_dump(exclude_unset=True).items():
        setattr(photo, key, value)
    s.add(photo)
    s.commit()
    s.refresh(photo)
    return photo


@app.delete("/api/apiaries/{apiary_id}/photos/{photo_id}", status_code=204)
def delete_apiary_photo(apiary_id: int, photo_id: int, user: User = Depends(require_active_user), s: Session = SessionDep):
    _owned_apiary(apiary_id, s, user)
    photo = s.get(ApiaryPhoto, photo_id)
    if not photo or photo.apiary_id != apiary_id:
        raise HTTPException(404, "photo not found")
    s.delete(photo)
    s.commit()


@app.get("/api/apiaries/{apiary_id}/hives", response_model=list[Hive])
def list_hives(apiary_id: int, user: User = Depends(require_active_user), s: Session = SessionDep):
    worker = _worker_account(s, user)
    if worker:
        if worker.apiary_id != apiary_id:
            raise HTTPException(404, "apiary not found")
    else:
        _owned_apiary(apiary_id, s, user)
    return s.exec(select(Hive).where(Hive.apiary_id == apiary_id).order_by(Hive.number)).all()


@app.post("/api/hives", response_model=Hive, status_code=201)
def create_hive(data: HiveCreate, user: User = Depends(require_active_user), s: Session = SessionDep):
    _owned_apiary(data.apiary_id, s, user)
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


@app.get("/api/hives/{hive_id}/profile")
def get_hive_profile(hive_id: int, s: Session = SessionDep):
    hive = get_hive(hive_id, s)
    devices = s.exec(select(HiveDevice).where(HiveDevice.hive_id == hive_id).order_by(HiveDevice.id)).all()
    media = s.exec(select(HiveMedia).where(HiveMedia.hive_id == hive_id).order_by(HiveMedia.captured_at.desc(), HiveMedia.id.desc())).all()
    return {**hive.model_dump(), "devices": [item.model_dump() for item in devices], "photos": [item.model_dump() for item in media if item.kind == "photo"], "audio": [item.model_dump() for item in media if item.kind == "audio"]}


@app.put("/api/hives/{hive_id}/profile", response_model=Hive)
def update_hive_profile(hive_id: int, data: HiveProfileUpdate, s: Session = SessionDep):
    hive = get_hive(hive_id, s)
    for key, value in data.model_dump().items():
        setattr(hive, key, value)
    s.add(hive)
    s.commit()
    s.refresh(hive)
    return hive


@app.post("/api/hives/{hive_id}/devices", response_model=HiveDevice, status_code=201)
def add_hive_device(hive_id: int, data: HiveDeviceCreate, s: Session = SessionDep):
    get_hive(hive_id, s)
    device = HiveDevice(hive_id=hive_id, **data.model_dump())
    s.add(device)
    s.commit()
    s.refresh(device)
    return device


@app.post("/api/hives/{hive_id}/media", response_model=HiveMedia, status_code=201)
def add_hive_media(hive_id: int, data: HiveMediaCreate, s: Session = SessionDep):
    get_hive(hive_id, s)
    media = HiveMedia(hive_id=hive_id, **data.model_dump(exclude={"captured_at"}), captured_at=_utc(data.captured_at) if data.captured_at else datetime.now(timezone.utc))
    s.add(media)
    s.commit()
    s.refresh(media)
    return media


class ReadingBatch(BaseModel):
    readings: list[ReadingIn]


class BeekeepingQuestion(BaseModel):
    question: str = Field(min_length=1, max_length=2000)

    @field_validator("question")
    @classmethod
    def question_must_not_be_blank(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("question must not be blank")
        return value


class ApiaryChatRequest(BaseModel):
    apiary_id: int
    message: str = Field(min_length=1, max_length=2000)


def _chat_key(request: Request, user: User) -> str:
    return f"user:{user.id}" if user.id is not None else f"ip:{_client_ip(request)}"


def _chat_llm(context: dict, message: str, history: list[dict]) -> str:
    api_key, base_url, model = _config()
    payload = {
        "model": model,
        "temperature": 0.2,
        "messages": assistant_prompt(context, message, history),
    }
    data = _request_json(
        f"{base_url}/chat/completions",
        {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
        payload,
        10.0,
    )
    try:
        content = data["choices"][0]["message"]["content"]
        if not isinstance(content, str) or not content.strip():
            raise ValueError
        return sanitize_output(content.strip())
    except (KeyError, IndexError, TypeError, ValueError) as exc:
        raise LLMProviderError("LLM provider returned an invalid response") from exc


def _local_demo_chat(context: dict) -> str:
    """Useful local demo response when no external LLM is configured."""
    return (
        f"Сводка по пасеке «{context['apiary']['name']}»: {len(context.get('hives', []))} ульев, "
        f"активных тревог: {len(context.get('active_alerts', []))}. "
        "Показатели являются демонстрационными. Откройте карточки ульев и проверьте тревоги перед осмотром."
    )


def _chat_history(s: Session, apiary_id: int, user: User) -> list[AiChatMessage]:
    return list(reversed(s.exec(
        select(AiChatMessage).where(AiChatMessage.apiary_id == apiary_id, AiChatMessage.user_id == user.id)
        .order_by(AiChatMessage.created_at.desc(), AiChatMessage.id.desc()).limit(30)
    ).all()))


def _message_payload(message: DirectMessage, s: Session) -> dict:
    sender = s.get(User, message.sender_id)
    return {
        "id": message.id,
        "conversation_id": message.conversation_id,
        "sender_id": message.sender_id,
        "sender": _user_payload(sender) if sender else None,
        "body": message.body,
        "created_at": message.created_at,
        "read_at": message.read_at,
    }


def _conversation_payload(conversation: Conversation, user: User, s: Session) -> dict:
    other_id = conversation.user_two_id if conversation.user_one_id == user.id else conversation.user_one_id
    other = s.get(User, other_id)
    last = s.exec(
        select(DirectMessage).where(DirectMessage.conversation_id == conversation.id)
        .order_by(DirectMessage.id.desc()).limit(1)
    ).first()
    unread = len(s.exec(
        select(DirectMessage).where(
            DirectMessage.conversation_id == conversation.id,
            DirectMessage.sender_id != user.id,
            DirectMessage.read_at.is_(None),
        )
    ).all())
    listing = s.get(RentalListing, conversation.listing_id) if conversation.listing_id else None
    return {
        "id": conversation.id,
        "other_user": _user_payload(other) if other else None,
        "listing": {"id": listing.id, "title": listing.title} if listing else None,
        "last_message": _message_payload(last, s) if last else None,
        "unread_count": unread,
        "updated_at": conversation.updated_at,
    }


@app.get("/api/messages/conversations")
def list_conversations(user: User = Depends(require_active_user), s: Session = SessionDep):
    conversations = s.exec(
        select(Conversation).where(
            (Conversation.user_one_id == user.id) | (Conversation.user_two_id == user.id)
        ).order_by(Conversation.updated_at.desc())
    ).all()
    return [_conversation_payload(item, user, s) for item in conversations]


@app.post("/api/messages/conversations", status_code=201)
def create_conversation(data: ConversationCreate, user: User = Depends(require_active_user), s: Session = SessionDep):
    if data.recipient_id == user.id:
        raise HTTPException(400, "cannot message yourself")
    recipient = s.get(User, data.recipient_id)
    if not recipient or recipient.is_blocked:
        raise HTTPException(404, "user not found")
    listing = s.get(RentalListing, data.listing_id) if data.listing_id else None
    if data.listing_id and (not listing or listing.owner_id not in {user.id, recipient.id}):
        raise HTTPException(404, "listing not found")
    low_id, high_id = sorted((user.id, recipient.id))
    query = select(Conversation).where(
        Conversation.user_one_id == low_id,
        Conversation.user_two_id == high_id,
    )
    query = query.where(
        Conversation.listing_id == data.listing_id
        if data.listing_id is not None
        else Conversation.listing_id.is_(None)
    )
    conversation = s.exec(query).first()
    if not conversation:
        conversation = Conversation(user_one_id=low_id, user_two_id=high_id, listing_id=data.listing_id)
        s.add(conversation)
        s.commit()
        s.refresh(conversation)
    return _conversation_payload(conversation, user, s)


@app.get("/api/messages/conversations/{conversation_id}")
def get_conversation(conversation_id: int, user: User = Depends(require_active_user), s: Session = SessionDep):
    conversation = s.get(Conversation, conversation_id)
    if not conversation or user.id not in {conversation.user_one_id, conversation.user_two_id}:
        raise HTTPException(404, "conversation not found")
    messages = s.exec(
        select(DirectMessage).where(DirectMessage.conversation_id == conversation_id)
        .order_by(DirectMessage.id).limit(500)
    ).all()
    now = datetime.now(timezone.utc)
    for item in messages:
        if item.sender_id != user.id and item.read_at is None:
            item.read_at = now
            s.add(item)
    notifications = s.exec(select(UserNotification).where(
        UserNotification.user_id == user.id,
        UserNotification.href == f"/messages?conversation={conversation_id}",
        UserNotification.read_at.is_(None),
    )).all()
    for item in notifications:
        item.read_at = now
        s.add(item)
    s.commit()
    return {"conversation": _conversation_payload(conversation, user, s), "messages": [_message_payload(item, s) for item in messages]}


@app.post("/api/messages/conversations/{conversation_id}/messages", status_code=201)
async def post_direct_message(conversation_id: int, data: DirectMessageCreate, user: User = Depends(require_active_user), s: Session = SessionDep):
    conversation = s.get(Conversation, conversation_id)
    if not conversation or user.id not in {conversation.user_one_id, conversation.user_two_id}:
        raise HTTPException(404, "conversation not found")
    other_id = conversation.user_two_id if conversation.user_one_id == user.id else conversation.user_one_id
    other = s.get(User, other_id)
    if not other or other.is_blocked:
        raise HTTPException(403, "recipient is unavailable")
    body = data.body.strip()
    if not body:
        raise HTTPException(422, "message cannot be blank")
    message = DirectMessage(conversation_id=conversation_id, sender_id=user.id, body=body)
    notification = UserNotification(
        user_id=other_id,
        kind="message",
        title=f"Сообщение от {user.full_name}",
        body=body[:300],
        href=f"/messages?conversation={conversation_id}",
    )
    conversation.updated_at = datetime.now(timezone.utc)
    s.add(message)
    s.add(notification)
    s.add(conversation)
    s.commit()
    s.refresh(message)
    payload = _message_payload(message, s)
    await _broadcast_message({user.id, other_id}, {"type": "message", "message": payload})
    await _broadcast_message({other_id}, {"type": "notification", "notification": notification.model_dump(mode="json")})
    await _send_push(other_id, notification, s)
    return payload


@app.get("/api/notifications")
def list_notifications(user: User = Depends(require_active_user), s: Session = SessionDep):
    items = s.exec(
        select(UserNotification).where(UserNotification.user_id == user.id)
        .order_by(UserNotification.created_at.desc()).limit(100)
    ).all()
    unread_count = len([item for item in items if item.read_at is None])
    return {"items": items, "unread_count": unread_count}


@app.patch("/api/notifications/{notification_id}")
def update_notification(notification_id: int, data: NotificationUpdate, user: User = Depends(require_active_user), s: Session = SessionDep):
    item = s.get(UserNotification, notification_id)
    if not item or item.user_id != user.id:
        raise HTTPException(404, "notification not found")
    item.read_at = datetime.now(timezone.utc) if data.read else None
    s.add(item)
    s.commit()
    s.refresh(item)
    return item


@app.websocket("/api/messages/ws")
async def message_socket(websocket: WebSocket, token: str = Query(...)):
    from .models import TrustedDevice
    with Session(db.engine) as session:
        device = session.exec(select(TrustedDevice).where(TrustedDevice.session_token_hash == digest(token))).first()
        user = session.get(User, device.user_id) if device else None
        user_id = user.id if user and not user.is_blocked else None
    if user_id is None:
        await websocket.close(code=4401)
        return
    await websocket.accept()
    async with _chat_clients_lock:
        _chat_clients[user_id].add(websocket)
    try:
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        pass
    finally:
        async with _chat_clients_lock:
            _chat_clients[user_id].discard(websocket)


@app.get("/api/ai/chat")
def get_ai_chat(apiary_id: int, user: User = Depends(require_active_user), s: Session = SessionDep):
    build_apiary_context(s, apiary_id, user)
    return {"messages": [item.model_dump() for item in _chat_history(s, apiary_id, user)]}


@app.post("/api/ai/chat")
def post_ai_chat(data: ApiaryChatRequest, request: Request, user: User = Depends(require_active_user), s: Session = SessionDep):
    message = clean_message(data.message)
    check_rate_limit(_chat_key(request, user))
    context = build_apiary_context(s, data.apiary_id, user)
    history = _chat_history(s, data.apiary_id, user)
    has_context = any(item.role == "assistant" for item in history)
    if guard_message(message) or not is_apiary_topic(message, has_context=has_context):
        reply = OUT_OF_SCOPE_REPLY
    else:
        history = [{"role": item.role, "content": item.content} for item in history]
        try:
            reply = _chat_llm(context, message, history)
        except LLMConfigurationError as exc:
            if os.getenv("DIGITAL_HIVE_LOCAL_DEMO") == "1":
                reply = _local_demo_chat(context)
            else:
                raise HTTPException(503, str(exc)) from exc
        except LLMProviderError as exc:
            raise HTTPException(502, str(exc)) from exc
    now = datetime.now(timezone.utc)
    user_message = AiChatMessage(user_id=user.id, apiary_id=data.apiary_id, role="user", content=message, created_at=now)
    s.add(user_message)
    s.add(AiChatMessage(user_id=user.id, apiary_id=data.apiary_id, role="assistant", content=reply, created_at=now))
    s.commit()
    return {"reply": reply, "message": {"role": "assistant", "content": reply}, "messages": [{"role": "user", "content": message}, {"role": "assistant", "content": reply}], "context_summary": {"apiary_name": context["apiary"]["name"], "hives_count": len(context.get("hives", [])), "active_alerts": len(context.get("active_alerts", []))}}


@app.delete("/api/ai/chat")
def delete_ai_chat(apiary_id: int, user: User = Depends(require_active_user), s: Session = SessionDep):
    build_apiary_context(s, apiary_id, user)
    for item in s.exec(select(AiChatMessage).where(AiChatMessage.apiary_id == apiary_id, AiChatMessage.user_id == user.id)).all():
        s.delete(item)
    s.commit()
    return {"deleted": True}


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
    user: User = Depends(require_active_user), s: Session = SessionDep,
):
    query = select(Alert)
    worker = _worker_account(s, user)
    owned_hives = select(Hive.id).join(Apiary, Hive.apiary_id == Apiary.id).where(Apiary.owner_id == user.id)
    if worker:
        query = query.where(Alert.hive_id.in_(select(Hive.id).where(Hive.apiary_id == worker.apiary_id)))
    else:
        query = query.where(Alert.hive_id.in_(owned_hives))
    if hive_id is not None:
        query = query.where(Alert.hive_id == hive_id)
    if resolved is not None:
        query = query.where(Alert.resolved == resolved)
    return s.exec(query.order_by(Alert.ts.desc(), Alert.id.desc())).all()


@app.post("/api/alerts/{alert_id}/resolve", response_model=Alert)
def resolve_alert(alert_id: int, user: User = Depends(require_active_user), s: Session = SessionDep):
    alert = s.get(Alert, alert_id)
    if not alert or not s.exec(select(Hive.id).join(Apiary, Hive.apiary_id == Apiary.id).where(Hive.id == alert.hive_id, Apiary.owner_id == user.id)).first():
        raise HTTPException(404, "alert not found")
    alert.resolved = True
    s.add(alert)
    s.commit()
    s.refresh(alert)
    return alert


@app.post("/api/alerts/{alert_id}/advice", response_model=Alert)
def advise_alert(alert_id: int, user: User = Depends(require_active_user), s: Session = SessionDep):
    alert = s.get(Alert, alert_id)
    if not alert or not s.exec(select(Hive.id).join(Apiary, Hive.apiary_id == Apiary.id).where(Hive.id == alert.hive_id, Apiary.owner_id == user.id)).first():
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


@app.post("/api/hives/{hive_id}/assistant")
def beekeeping_assistant(hive_id: int, data: BeekeepingQuestion, s: Session = SessionDep):
    hive = s.get(Hive, hive_id)
    if not hive:
        raise HTTPException(404, "hive not found")
    reading = s.exec(
        select(Reading).where(Reading.hive_id == hive_id).order_by(Reading.ts.desc(), Reading.id.desc())
    ).first()
    alerts = s.exec(
        select(Alert).where(Alert.hive_id == hive_id, Alert.resolved.is_(False))
        .order_by(Alert.ts.desc(), Alert.id.desc()).limit(5)
    ).all()
    journal = s.exec(
        select(JournalEntry).where(JournalEntry.hive_id == hive_id)
        .order_by(JournalEntry.ts.desc(), JournalEntry.id.desc()).limit(5)
    ).all()
    try:
        answer = answer_beekeeping_question(data.question, hive, reading, alerts, journal)
    except LLMConfigurationError as exc:
        raise HTTPException(503, str(exc)) from exc
    except LLMProviderError as exc:
        raise HTTPException(502, str(exc)) from exc
    return {"hive_id": hive_id, "answer": answer, "disclaimer": "Информационный совет; для оценки состояния пасеки обратитесь к специалисту."}


@app.get("/api/tasks", response_model=list[Task])
def list_tasks(
    hive_id: Optional[int] = None,
    from_: Optional[datetime] = Query(None, alias="from"),
    to: Optional[datetime] = None,
    user: User = Depends(require_active_user), s: Session = SessionDep,
):
    query = select(Task)
    worker = _worker_account(s, user)
    if worker:
        query = query.where(Task.worker_id == worker.id)
    else:
        owned_hives = select(Hive.id).join(Apiary, Hive.apiary_id == Apiary.id).where(Apiary.owner_id == user.id)
        query = query.where(Task.hive_id.in_(owned_hives))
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


def _worker_payload(worker: Worker, s: Session) -> dict:
    account = s.get(User, worker.account_user_id)
    apiary = s.get(Apiary, worker.apiary_id) if worker.apiary_id else None
    return {**worker.model_dump(), "full_name": account.full_name if account else "", "avatar_url": account.avatar_url if account else None, "apiary_name": apiary.name if apiary else ""}


@app.get("/api/workers")
def list_workers(user: User = Depends(require_active_user), s: Session = SessionDep):
    if _worker_account(s, user):
        raise HTTPException(403, "owner account required")
    return [_worker_payload(item, s) for item in s.exec(select(Worker).where(Worker.owner_id == user.id, Worker.active.is_(True)).order_by(Worker.created_at.desc())).all()]


@app.post("/api/workers/connect")
def connect_worker_short(data: WorkerConnect, user: User = Depends(require_active_user), s: Session = SessionDep):
    return connect_worker(data, user, s)


@app.patch("/api/workers/{worker_id}")
def update_worker(worker_id: int, data: WorkerUpdate, user: User = Depends(require_active_user), s: Session = SessionDep):
    worker = s.get(Worker, worker_id)
    if not worker or worker.owner_id != user.id:
        raise HTTPException(404, "worker not found")
    _owned_apiary(data.apiary_id, s, user)
    login = data.login.strip().casefold()
    duplicate = s.exec(select(Worker).where(Worker.login == login, Worker.id != worker_id)).first()
    if duplicate:
        raise HTTPException(409, "login is already in use")
    account = s.get(User, worker.account_user_id)
    if not account:
        raise HTTPException(404, "worker account not found")
    account.full_name = data.full_name.strip()
    if data.password:
        if _password_is_too_simple(data.password):
            raise HTTPException(422, "password is too simple")
        account.password_hash = _password_hash(data.password)
    worker.login = login
    registration = s.exec(select(WorkerRegistration).where(WorkerRegistration.account_user_id == worker.account_user_id)).first()
    if registration:
        registration.login = login
        s.add(registration)
    worker.position = data.position.strip()
    worker.apiary_id = data.apiary_id
    worker.salary_per_shift = data.salary_per_shift
    s.add(account)
    s.add(worker)
    s.commit()
    s.refresh(worker)
    return _worker_payload(worker, s)


@app.delete("/api/workers/{worker_id}", status_code=204)
def deactivate_worker(worker_id: int, user: User = Depends(require_active_user), s: Session = SessionDep):
    worker = s.get(Worker, worker_id)
    if not worker or worker.owner_id != user.id:
        raise HTTPException(404, "worker not found")
    worker.active = False
    account = s.get(User, worker.account_user_id)
    if account:
        account.is_blocked = True
        account.block_reason = "Учётная запись деактивирована владельцем пасеки"
        s.add(account)
    s.add(worker)
    s.commit()


@app.post("/api/workers/tasks", status_code=201)
async def assign_worker_task(data: WorkerTaskCreate, user: User = Depends(require_active_user), s: Session = SessionDep):
    if _worker_account(s, user):
        raise HTTPException(403, "owner account required")
    worker = s.get(Worker, data.worker_id)
    hive = s.get(Hive, data.hive_id)
    if not worker or worker.owner_id != user.id or not worker.active or not hive or hive.apiary_id != worker.apiary_id:
        raise HTTPException(404, "worker or hive not found")
    task = Task(hive_id=hive.id, worker_id=worker.id, assignee=worker.login, title=data.title.strip(),
                description=data.description.strip(), due_at=_utc(data.due_at))
    s.add(task)
    s.commit()
    s.refresh(task)
    notification = UserNotification(user_id=worker.account_user_id, kind="task", title="Новое задание",
        body=f"{task.title} · улей № {hive.number}", href="/worker")
    s.add(notification)
    s.commit()
    s.refresh(notification)
    await _broadcast_message({worker.account_user_id}, {"type": "notification", "notification": notification.model_dump(mode="json")})
    await _send_push(worker.account_user_id, notification, s)
    saved_task = s.exec(select(Task).where(Task.worker_id == worker.id).order_by(Task.id.desc())).first()
    result = saved_task or task
    return {"id": result.id, "hive_id": result.hive_id, "worker_id": result.worker_id, "assignee": result.assignee,
            "title": result.title, "description": result.description, "due_at": result.due_at,
            "remind_at": result.remind_at, "done": result.done, "status": result.status,
            "completed_at": result.completed_at, "completion_note": result.completion_note}


@app.patch("/api/workers/tasks/{task_id}")
def update_worker_task(task_id: int, data: WorkerTaskUpdate, user: User = Depends(require_active_user), s: Session = SessionDep):
    task = s.get(Task, task_id)
    worker = _worker_account(s, user)
    if not task:
        raise HTTPException(404, "task not found")
    if worker:
        if task.worker_id != worker.id:
            raise HTTPException(404, "task not found")
    else:
        assigned = s.get(Worker, task.worker_id) if task.worker_id else None
        if not assigned or assigned.owner_id != user.id:
            raise HTTPException(404, "task not found")
    task.status = data.status
    task.done = data.status == "done"
    task.completion_note = data.comment.strip()
    task.completed_at = datetime.now(timezone.utc) if task.done else None
    s.add(task)
    s.commit()
    s.refresh(task)
    return task


@app.post("/api/workers/tasks/{task_id}/complete-with-photo")
async def complete_worker_task_with_photo(task_id: int, file: UploadFile = File(...), user: User = Depends(require_active_user), s: Session = SessionDep):
    task = s.get(Task, task_id)
    worker = _worker_account(s, user)
    if not task:
        raise HTTPException(404, "task not found")
    if not worker or task.worker_id != worker.id:
        raise HTTPException(404, "task not found")
    if task.photo_report_url:
        raise HTTPException(409, "task already has a photo report")
    content = await file.read(8 * 1024 * 1024 + 1)
    await file.close()
    if not content or len(content) > 8 * 1024 * 1024:
        raise HTTPException(413, "image must be between 1 byte and 8 MB")
    try:
        with Image.open(BytesIO(content)) as image:
            if image.format not in {"JPEG", "PNG", "WEBP"}:
                raise HTTPException(415, "only JPEG, PNG, and WebP images are supported")
            if image.width * image.height > 20_000_000:
                raise HTTPException(413, "image dimensions must not exceed 20 megapixels")
            image.thumbnail((1280, 1280))
            if image.mode not in {"RGB", "L"}:
                image = image.convert("RGB")
            output = BytesIO()
            image.save(output, format="JPEG", quality=78, optimize=True)
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError) as exc:
        raise HTTPException(415, "invalid image") from exc
    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    name = f"task-report-{uuid4().hex}.jpg"
    (UPLOAD_DIR / name).write_bytes(output.getvalue())
    task.photo_report_url = f"/static/uploads/{name}"
    if not task.done:
        task.status = "done"
        task.done = True
        task.completed_at = datetime.now(timezone.utc)
    s.add(task)
    s.commit()
    s.refresh(task)
    return task


@app.get("/api/worker/dashboard")
def worker_dashboard(user: User = Depends(require_active_user), s: Session = SessionDep):
    worker = _worker_account(s, user)
    if not worker:
        raise HTTPException(403, "worker account required")
    apiary = s.get(Apiary, worker.apiary_id)
    hives = s.exec(select(Hive).where(Hive.apiary_id == worker.apiary_id).order_by(Hive.number)).all()
    hive_ids = [hive.id for hive in hives]
    tasks = s.exec(select(Task).where(Task.worker_id == worker.id).order_by(Task.due_at, Task.id)).all()
    readings = []
    alerts = []
    for hive in hives:
        latest = s.exec(select(Reading).where(Reading.hive_id == hive.id).order_by(Reading.ts.desc(), Reading.id.desc())).first()
        if latest:
            readings.append({"hive_id": hive.id, "number": hive.number, **latest.model_dump(exclude={"id", "hive_id"})})
    if hive_ids:
        alerts = s.exec(select(Alert).where(Alert.hive_id.in_(hive_ids), Alert.resolved.is_(False)).order_by(Alert.ts.desc()).limit(30)).all()
    shifts = s.exec(select(WorkShift).where(WorkShift.worker_id == worker.id).order_by(WorkShift.worked_at.desc()).limit(30)).all()
    payments = s.exec(select(WorkerPayment).where(WorkerPayment.worker_id == worker.id).order_by(WorkerPayment.created_at.desc()).limit(30)).all()
    return {"worker": _worker_payload(worker, s), "apiary": apiary.model_dump() if apiary else None,
            "hives": [item.model_dump() for item in hives], "readings": readings,
            "alerts": [item.model_dump() for item in alerts], "tasks": [item.model_dump() for item in tasks],
            "shifts": [item.model_dump() for item in shifts], "payments": [item.model_dump() for item in payments]}


@app.get("/api/business/entries")
def list_business_entries(apiary_id: int, from_: datetime = Query(alias="from"), to: datetime = Query(),
                          user: User = Depends(require_active_user), s: Session = SessionDep):
    _owned_apiary(apiary_id, s, user)
    return s.exec(select(BusinessEntry).where(BusinessEntry.owner_id == user.id, BusinessEntry.apiary_id == apiary_id,
                         BusinessEntry.occurred_at >= _utc(from_), BusinessEntry.occurred_at <= _utc(to))
                  .order_by(BusinessEntry.occurred_at)).all()


@app.post("/api/business/entries", status_code=201)
def create_business_entry(data: BusinessEntryCreate, user: User = Depends(require_active_user), s: Session = SessionDep):
    _owned_apiary(data.apiary_id, s, user)
    values = data.model_dump()
    values["occurred_at"] = _utc(data.occurred_at)
    item = BusinessEntry(owner_id=user.id, **values)
    s.add(item)
    s.commit()
    s.refresh(item)
    return item


@app.get("/api/business/summary")
def business_summary(apiary_id: int, from_: datetime = Query(alias="from"), to: datetime = Query(),
                     user: User = Depends(require_active_user), s: Session = SessionDep):
    apiary = _owned_apiary(apiary_id, s, user)
    entries = list_business_entries(apiary_id, from_, to, user, s)
    shifts = s.exec(select(WorkShift).where(WorkShift.apiary_id == apiary_id,
                       WorkShift.worked_at >= _utc(from_), WorkShift.worked_at <= _utc(to))).all()
    revenue = sum(item.amount for item in entries if item.kind == "income")
    expense = sum(item.amount for item in entries if item.kind == "expense")
    honey_kg = sum(item.quantity_kg or 0 for item in entries if item.kind == "honey")
    hives = s.exec(select(Hive).where(Hive.apiary_id == apiary_id)).all()
    estimated_honey = 0.0
    for hive in hives:
        points = s.exec(select(Reading).where(Reading.hive_id == hive.id, Reading.ts >= _utc(from_), Reading.ts <= _utc(to)).order_by(Reading.ts)).all()
        for previous, current in zip(points, points[1:]):
            delta = current.weight_kg - previous.weight_kg
            if delta > 0:
                estimated_honey += delta
    payroll = sum(item.amount for item in shifts if item.status in {"closed", "paid"})
    return {"apiary_id": apiary.id, "apiary_name": apiary.name,
            "income_rub": round(revenue, 2), "expense_rub": round(expense, 2),
            "payroll_rub": round(payroll, 2), "profit_rub": round(revenue - expense - payroll, 2),
            "honey_kg": round(honey_kg, 2), "estimated_honey_kg": round(estimated_honey, 2),
            "entries": [item.model_dump() for item in entries], "shifts": [item.model_dump() for item in shifts]}


@app.get("/api/work-shifts")
def list_work_shifts(apiary_id: int, user: User = Depends(require_active_user), s: Session = SessionDep):
    _owned_apiary(apiary_id, s, user)
    return s.exec(select(WorkShift).where(WorkShift.apiary_id == apiary_id).order_by(WorkShift.worked_at.desc())).all()


@app.post("/api/work-shifts", status_code=201)
def create_work_shift(data: ShiftCreate, user: User = Depends(require_active_user), s: Session = SessionDep):
    if _worker_account(s, user):
        raise HTTPException(403, "owner account required")
    _owned_apiary(data.apiary_id, s, user)
    worker = s.get(Worker, data.worker_id)
    if not worker or worker.owner_id != user.id or worker.apiary_id != data.apiary_id:
        raise HTTPException(404, "worker not found")
    if s.exec(select(WorkShift).where(WorkShift.worker_id == worker.id, WorkShift.status == "open")).first():
        raise HTTPException(409, "worker already has an open shift")
    started_at = data.started_at or datetime.now(timezone.utc)
    item = WorkShift(worker_id=data.worker_id, apiary_id=data.apiary_id, worked_at=_utc(started_at), amount=data.amount, note=data.note)
    s.add(item)
    s.commit()
    s.refresh(item)
    return item


@app.patch("/api/work-shifts/{shift_id}")
def update_work_shift(shift_id: int, data: ShiftUpdate, user: User = Depends(require_active_user), s: Session = SessionDep):
    item = s.get(WorkShift, shift_id)
    worker = s.get(Worker, item.worker_id) if item else None
    if not item or not worker or worker.owner_id != user.id:
        raise HTTPException(404, "shift not found")
    if data.status == "closed":
        if item.status != "open":
            raise HTTPException(409, "shift is already closed")
        item.status = "closed"
        item.ended_at = datetime.now(timezone.utc)
        if data.amount is not None:
            item.amount = data.amount
    else:
        if item.status != "closed":
            raise HTTPException(409, "close the shift before marking it paid")
        item.status = "paid"
    s.add(item)
    s.commit()
    s.refresh(item)
    return item


@app.get("/api/worker-payments")
def list_worker_payments(apiary_id: int, user: User = Depends(require_active_user), s: Session = SessionDep):
    _owned_apiary(apiary_id, s, user)
    worker_ids = select(Worker.id).where(Worker.owner_id == user.id, Worker.apiary_id == apiary_id)
    return s.exec(select(WorkerPayment).where(WorkerPayment.worker_id.in_(worker_ids)).order_by(WorkerPayment.created_at.desc())).all()


@app.post("/api/worker-payments", status_code=201)
def create_worker_payment(data: PaymentCreate, user: User = Depends(require_active_user), s: Session = SessionDep):
    if _worker_account(s, user):
        raise HTTPException(403, "owner account required")
    shift = s.get(WorkShift, data.shift_id)
    worker = s.get(Worker, shift.worker_id) if shift else None
    if not shift or not worker or worker.owner_id != user.id or not worker.active:
        raise HTTPException(404, "shift not found")
    if shift.status != "closed":
        raise HTTPException(409, "shift must be closed before creating a payout")
    if s.exec(select(WorkerPayment).where(WorkerPayment.shift_id == shift.id)).first():
        raise HTTPException(409, "a payout already exists for this shift")
    item = WorkerPayment(worker_id=worker.id, shift_id=shift.id, amount=shift.amount, note=data.note.strip())
    s.add(item)
    s.commit()
    s.refresh(item)
    return item


@app.patch("/api/worker-payments/{payment_id}")
def mark_worker_payment_paid(payment_id: int, data: PaymentUpdate, user: User = Depends(require_active_user), s: Session = SessionDep):
    item = s.get(WorkerPayment, payment_id)
    worker = s.get(Worker, item.worker_id) if item else None
    if not item or not worker or worker.owner_id != user.id:
        raise HTTPException(404, "payment not found")
    item.status = data.status
    item.paid_at = datetime.now(timezone.utc)
    shift = s.get(WorkShift, item.shift_id)
    if shift:
        shift.status = "paid"
        s.add(shift)
    s.add(item)
    s.commit()
    s.refresh(item)
    return item


@app.get("/api/apiary-rentals")
def list_apiary_rentals(user: User = Depends(require_active_user), s: Session = SessionDep):
    return s.exec(select(ApiaryRental).where(ApiaryRental.owner_id == user.id).order_by(ApiaryRental.start_date.desc())).all()


@app.post("/api/apiary-rentals", status_code=201)
def create_apiary_rental(data: ApiaryRentalCreate, user: User = Depends(require_active_user), s: Session = SessionDep):
    _owned_apiary(data.apiary_id, s, user)
    if data.end_date < data.start_date:
        raise HTTPException(422, "end_date must not precede start_date")
    item = ApiaryRental(owner_id=user.id, **data.model_dump())
    s.add(item)
    s.commit()
    s.refresh(item)
    return item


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


VOICE_MAX_AUDIO_BYTES = 20 * 1024 * 1024
VOICE_AUDIO_TYPES = {
    "audio/mpeg": ".mp3", "audio/mp3": ".mp3", "audio/wav": ".wav",
    "audio/x-wav": ".wav", "audio/mp4": ".m4a", "audio/x-m4a": ".m4a",
    "audio/ogg": ".ogg", "audio/webm": ".webm", "audio/flac": ".flac",
}


@app.post("/api/voice", response_model=JournalEntry, status_code=201)
def create_voice_journal_entry(
    hive_id: int = Form(...), audio: UploadFile = File(...), s: Session = SessionDep,
):
    if not s.get(Hive, hive_id):
        raise HTTPException(404, "hive not found")
    suffix = VOICE_AUDIO_TYPES.get((audio.content_type or "").lower())
    if not suffix or (audio.filename and os.path.splitext(audio.filename)[1].lower() != suffix):
        raise HTTPException(415, "unsupported audio format")
    temp_path = None
    try:
        content = audio.file.read(VOICE_MAX_AUDIO_BYTES + 1)
        if len(content) > VOICE_MAX_AUDIO_BYTES:
            raise HTTPException(413, "audio file is too large")
        if not content:
            raise HTTPException(415, "audio file is empty")
        with tempfile.NamedTemporaryFile(prefix="digital-hive-voice-", suffix=suffix, delete=False) as tmp:
            temp_path = tmp.name
            tmp.write(content)
        transcript = transcribe_audio(Path(temp_path))
    except STTConfigurationError as exc:
        raise HTTPException(503, str(exc)) from exc
    except STTProviderError as exc:
        raise HTTPException(502, str(exc)) from exc
    finally:
        if temp_path:
            try:
                os.unlink(temp_path)
            except FileNotFoundError:
                pass
        audio.file.close()
    try:
        structured = structure_voice_journal(transcript)
    except LLMConfigurationError as exc:
        raise HTTPException(503, str(exc)) from exc
    except LLMProviderError as exc:
        raise HTTPException(502, str(exc)) from exc
    entry = JournalEntry(
        hive_id=hive_id, kind=structured.kind, text=structured.text,
        data=structured.data, author="voice",
    )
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
    user: User = Depends(require_active_user), s: Session = SessionDep,
):
    hive = get_hive(hive_id, s)
    worker = _worker_account(s, user)
    apiary = s.get(Apiary, hive.apiary_id)
    if (worker and worker.apiary_id != hive.apiary_id) or (not worker and (not apiary or apiary.owner_id != user.id)):
        raise HTTPException(404, "hive not found")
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
