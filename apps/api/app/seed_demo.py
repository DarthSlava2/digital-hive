"""Create repeatable demo records through the existing HTTP API."""

from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import datetime, timedelta, timezone
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen
from sqlmodel import Session, select

from simulator.simulator import ApiError, ApiClient, ensure_demo_structure

DEMO_PHOTOS = [
    "https://images.unsplash.com/photo-1587049352851-8d4e89133924?w=1200&q=85",
    "https://images.unsplash.com/photo-1473973266408-ed4e27abdd47?w=1200&q=85",
    "https://images.unsplash.com/photo-1490750967868-88aa4486c946?w=1200&q=85",
]


class DemoClient(ApiClient):
    def __init__(self, base_url: str, timeout: float = 10.0):
        super().__init__(base_url, timeout)
        self.access_token: str | None = None

    def request(self, method: str, path: str, body: dict[str, Any] | None = None) -> Any:
        headers = {
            "Content-Type": "application/json", "X-Demo-Seed": "true",
            "X-Moderator-Token": os.getenv("RENTAL_MODERATOR_TOKEN", ""),
        }
        if path == "/api/rentals/orders" and self.access_token:
            headers["Authorization"] = f"Bearer {self.access_token}"
        request = Request(
            f"{self.base_url}{path}",
            data=json.dumps(body).encode() if body is not None else None,
            headers=headers,
            method=method,
        )
        try:
            with urlopen(request, timeout=self.timeout) as response:
                content = response.read()
                return json.loads(content) if content else None
        except HTTPError as exc:
            detail = exc.read().decode(errors="replace").strip()
            raise ApiError(f"API {method} {path} returned HTTP {exc.code}: {detail}") from exc
        except (URLError, TimeoutError, OSError) as exc:
            raise ApiError(f"Cannot reach API at {self.base_url}: {exc}") from exc
        except json.JSONDecodeError as exc:
            raise ApiError(f"API {method} {path} returned invalid JSON") from exc


def seed_demo(client: DemoClient) -> dict[str, int]:
    hives = ensure_demo_structure(client)
    if os.getenv("DIGITAL_HIVE_LOCAL_DEMO") == "1":
        from sqlmodel import Session
        from . import db
        from .models import PesticideField
        with Session(db.engine) as session:
            for index, polygon in enumerate((
                [[54.721, 56.212], [54.721, 56.220], [54.726, 56.220], [54.726, 56.212]],
                [[54.713, 56.224], [54.713, 56.230], [54.718, 56.230], [54.718, 56.224]],
                [[54.707, 56.231], [54.707, 56.238], [54.712, 56.238], [54.712, 56.231]],
            ), start=1):
                name = f"Демо-обработка · поле {index}"
                field = session.exec(select(PesticideField).where(PesticideField.name == name)).first()
                if not field:
                    field = PesticideField(name=name, owner="Демо-агрохозяйство", chemical="Средство защиты растений (демо)", hazard_class=1 + index % 3, treated_at=datetime.now(timezone.utc) - timedelta(hours=index * 4), safe_after=datetime.now(timezone.utc) + timedelta(days=index))
                field.polygon = polygon
                session.add(field)
            session.commit()
    apiaries = {item["name"]: item for item in client.get("/api/apiaries")}
    for name, region, lat, lon, address, description, honey_plants in (
        ("Пасека Уфа", "Республика Башкортостан", 54.7388, 55.9721, "Полевой участок · Уфа (демо)", "Полевой демонстрационный участок среди медоносов", ["липа", "гречиха", "разнотравье"]),
        ("Пасека Иглинский район", "Республика Башкортостан", 54.8312, 56.4128, "Иглинский район · поле (демо)", "Полевой участок у липовой рощи", ["липа", "разнотравье"]),
    ):
        if name not in apiaries:
            apiaries[name] = client.post("/api/apiaries", {
                "name": name, "region": region, "lat": lat, "lon": lon,
                "address": address, "description": description, "honey_plants": honey_plants,
            })
        elif name.startswith("Пасека "):
            apiaries[name] = client.request("PATCH", f"/api/apiaries/{apiaries[name]['id']}", {
                "region": region, "lat": lat, "lon": lon, "address": address,
                "description": description, "honey_plants": honey_plants,
            })
    if os.getenv("DIGITAL_HIVE_LOCAL_DEMO") == "1":
        _seed_local_marketplace()
    for index, hive in enumerate(hives):
        profile = client.get(f"/api/hives/{hive.id}/profile")
        if profile.get("queen_year") is None:
            client.request("PUT", f"/api/hives/{hive.id}/profile", {
                "frame_count": 8 + index % 5, "colony_strength": round(6 + index % 5 * .7, 1),
                "brood_frames": 3 + index % 4, "inspection_tags": ["демо", "осмотр пройден"],
                "queen_year": 2023 + index % 4, "queen_mark": f"D{index + 1:02}",
                "queen_breed": ("Карника", "Бакфаст", "Среднерусская")[index % 3],
            })
        if not profile.get("devices"):
            client.post(f"/api/hives/{hive.id}/devices", {
                "name": "Датчик улья", "status": "active", "battery_percent": 65 + index % 36,
            })
        if not profile.get("audio"):
            client.post(f"/api/hives/{hive.id}/media", {
                "kind": "audio", "url": "https://www.soundhelix.com/examples/mp3/SoundHelix-Song-1.mp3",
                "title": "Аудиозапись осмотра",
            })
    apiaries = {item["name"]: item for item in client.get("/api/apiaries")}
    apiary_ids = [apiaries[f"Demo Apiary {number}"]["id"] for number in range(1, 4)]
    now = datetime.now(timezone.utc).replace(minute=0, second=0, microsecond=0)
    reading_timestamp = datetime.now(timezone.utc).replace(minute=0, second=0, microsecond=0)
    readings = []
    for index, hive in enumerate(hives):
        timestamp = reading_timestamp - timedelta(minutes=15 * index)
        for hour in range(11, -1, -1):
            sample_time = timestamp - timedelta(hours=hour)
            wave = ((hour * 7 + index * 3) % 9) - 4
            readings.append({
                "hive_id": hive.id, "ts": sample_time.isoformat().replace("+00:00", "Z"),
                "temp_in": round((38.2 if index == 0 else 33.8 + (index % 9) * 0.24) + wave * 0.14, 2),
                "temp_out": round(18.0 + (index % 11) * 0.9 + wave * 0.4, 1),
                "humidity": round(52.0 + (index % 8) * 2.1 + wave * 0.65, 1),
                "co2_ppm": 3900.0 + (index % 10) * 175.0 + wave * 68.0,
                "weight_kg": round(41.0 + (index % 13) * 0.83 + (11 - hour) * (0.025 + (index % 4) * 0.009), 2),
                "sound_db": round((72.0 if index == 1 else 41.0 + (index % 8) * 1.3) + wave * 0.5, 1),
                "sound_freq_hz": round((450.0 if index == 1 else 185.0 + (index % 12) * 13.0) + wave * 4.0, 1),
                "tilt_deg": round(0.6 + (index % 7) * 0.42 + abs(wave) * 0.08, 2), "lid_open": False,
            })
    existing_readings: set[tuple[int, str]] = set()
    for hive in hives:
        hive_readings = [item for item in readings if item["hive_id"] == hive.id]
        start_stamp, end_stamp = hive_readings[0]["ts"], hive_readings[-1]["ts"]
        existing_readings.update(
            (int(item["hive_id"]), item["ts"].replace("+00:00", "Z"))
            for item in client.get(f"/api/hives/{hive.id}/readings?from={start_stamp}&to={end_stamp}&bucket=raw")
        )
    missing_readings = [item for item in readings if (item["hive_id"], item["ts"]) not in existing_readings]
    readings_result = client.post("/api/readings", {"readings": missing_readings}) if missing_readings else {"accepted": 0}

    existing_tasks = client.get("/api/tasks")
    task_titles = {item["title"] for item in existing_tasks}
    task_specs = [
        (hives[0].id, "[ДЕМО] Осмотр после перегрева", now + timedelta(hours=2)),
        (hives[1].id, "[ДЕМО] Проверить признаки роения", now + timedelta(hours=4)),
        (hives[2].id, "[ДЕМО] Подготовить корпус к медосбору", now + timedelta(days=1)),
    ]
    created_tasks = 0
    for hive_id, title, due_at in task_specs:
        if title not in task_titles:
            client.post("/api/tasks", {"hive_id": hive_id, "title": title, "due_at": due_at.isoformat(), "assignee": "Пасечник"})
            created_tasks += 1

    existing_journal = client.get("/api/journal")
    journal_texts = {item["text"] for item in existing_journal}
    journal_specs = [
        (hives[0].id, "inspection", "[ДЕМО] Осмотр улья: семья активна, требуется проверить вентиляцию."),
        (hives[1].id, "note", "[ДЕМО] Зафиксирована повышенная звуковая активность 450 Гц."),
        (hives[2].id, "feeding", "[ДЕМО] Контроль кормовых запасов перед медосбором."),
    ]
    created_journal = 0
    for hive_id, kind, text in journal_specs:
        if text not in journal_texts:
            client.post("/api/journal", {"hive_id": hive_id, "kind": kind, "text": text, "author": "Демо-пасечник"})
            created_journal += 1

    created_listings = 0
    listing_for_order = None
    for index, status, title in [
        (3, "approved", "[ДЕМО] Улей для аренды на сезон"),
        (4, "pending", "[ДЕМО] Пасека для семейного отдыха"),
    ]:
        listings = [
            item for current_status in ("draft", "pending", "approved", "rejected")
            for item in client.get(f"/api/rentals/listings?status={current_status}")
        ]
        found = next((item for item in listings if item["title"] == title), None)
        created_listing_id = None
        if not found:
            listing = client.post("/api/rentals/listings", {
                "apiary_id": hives[index].apiary_id, "hive_id": hives[index].id,
                "title": title, "description": "Демонстрационное объявление для показа каталога и модерации.",
                "price_rub": 4500 + index * 500,
            })
            if status == "pending":
                listing = client.request("POST", f"/api/rentals/listings/{listing['id']}/submit")
            elif status == "approved":
                listing = client.request("POST", f"/api/rentals/listings/{listing['id']}/submit")
                listing = client.request("POST", f"/api/rentals/listings/{listing['id']}/moderate", {"status": "approved"})
            found = listing
            created_listing_id = listing["id"]
            created_listings += 1
        photo_urls = {photo.get("url") for photo in found.get("photos", [])}
        for photo_index, url in enumerate(DEMO_PHOTOS[:2]):
            if url not in photo_urls:
                client.post(f"/api/rentals/listings/{found['id']}/photos", {
                    "url": url,
                    "caption": "Полевой вид пасеки" if photo_index == 0 else "Медоносы рядом с пасекой",
                })
        if status == "approved":
            listing_for_order = found

    created_orders = 0
    if listing_for_order:
        order_result = client.post(f"/api/rentals/listings/{listing_for_order['id']}/orders", {
            "renter_name": "Демо-арендатор", "renter_email": "demo-renter@example.com",
            "label_text": "Пасека Демонстрационная",
        })
        created_orders = int(bool(order_result.get("created")))
        if order_result.get("access_token"):
            client.access_token = order_result["access_token"]

    mercury_payload = {
        "apiary_id": apiary_ids[0], "recipient": "Демо-магазин мёда",
        "batch_number": "DEMO-HONEY-2026", "product_name": "Мёд цветочный (демо)",
        "weight_kg": 24.5, "production_date": "2026-06-01", "expiry_date": "2027-06-01",
        "examination_conclusion": "Демонстрационный пример ветеринарно-санитарной экспертизы.",
    }
    mercury = client.post("/api/fgis/mercury/vsd", mercury_payload)
    result = {
        "apiaries": len(apiary_ids), "hives": len(hives),
        "readings_accepted": readings_result.get("accepted", 0),
        "tasks_created": created_tasks, "journal_entries_created": created_journal,
        "listings_created": created_listings, "orders_created": created_orders,
        "mercury_document_created": int(bool(mercury.get("document_id"))),
    }
    if getattr(client, "access_token", None):
        print(f"Демо-токен арендатора: {client.access_token}", file=sys.stderr)
    return result


def _seed_local_marketplace() -> None:
    from . import db
    from .main import _password_hash
    from .models import Apiary, ApiaryRental, Hive, RentalListing, RentalListingPhoto, User
    from datetime import date

    names = [
        ("Анна Соколова", "Липовый берег", "Башкортостан", "Пасека на опушке липового леса с подъездом для легкового автомобиля."),
        ("Илья Морозов", "Медовая поляна", "Татарстан", "Небольшая пасека рядом с разнотравьем и чистым ручьём."),
        ("Мария Воронцова", "Тихая долина", "Удмуртия", "Семейная пасека с наблюдением за ульями и сбором сезонного мёда."),
        ("Сергей Кузнецов", "Гречишный склон", "Оренбургская область", "Участок у полей гречихи, доступен на период главного медосбора."),
        ("Елена Павлова", "Сосновый мёд", "Пермский край", "Пасека рядом с сосновым бором и большим лугом медоносов."),
        ("Дмитрий Фёдоров", "Речной луг", "Чувашия", "Ульи на луговом участке у реки, можно арендовать несколько семей."),
    ]
    with Session(db.engine) as session:
        all_apiaries = session.exec(select(Apiary).order_by(Apiary.id)).all()
        hives_by_apiary = {apiary.id: session.exec(select(Hive).where(Hive.apiary_id == apiary.id).order_by(Hive.number)).first() for apiary in all_apiaries}
        apiaries = [apiary for apiary in all_apiaries if hives_by_apiary[apiary.id]]
        if not apiaries:
            return
        for index, (full_name, apiary_name, region, description) in enumerate(names):
            email = f"demo.seller{index + 1}@digital-hive.local"
            user = session.exec(select(User).where(User.email == email)).first()
            if not user:
                user = User(email=email, full_name=full_name, role="user", password_hash=_password_hash("DemoHive!2026"), bio=f"Пчеловод. {description}")
                session.add(user)
                session.flush()
            apiary = apiaries[index % len(apiaries)]
            title = f"{apiary_name}: аренда ульев на сезон"
            listing = session.exec(select(RentalListing).where(RentalListing.owner_id == user.id, RentalListing.title == title)).first()
            if not listing:
                hive = hives_by_apiary[apiary.id]
                listing = RentalListing(owner_id=user.id, apiary_id=apiary.id, hive_id=hive.id,
                    title=title, description=description, price_rub=4800 + index * 375, price_per_day=160 + index * 12,
                    status="approved", terms="Демонстрационное объявление. Условия согласуются с владельцем.",
                    address=f"{region}, демонстрационный участок", hives_available=2 + index % 4)
                session.add(listing)
                session.flush()
                photo_urls = (DEMO_PHOTOS[index % len(DEMO_PHOTOS)], DEMO_PHOTOS[(index + 1) % len(DEMO_PHOTOS)])
                session.add_all([RentalListingPhoto(listing_id=listing.id, url=url, caption="Фото пасеки (демо)") for url in photo_urls])
        base_user = session.exec(select(User).where(User.email == "user@digital-hive.local")).first()
        if base_user:
            rental_title = "Демонстрационная аренда пасеки на сезон"
            existing = session.exec(select(ApiaryRental).where(ApiaryRental.owner_id == base_user.id, ApiaryRental.title == rental_title)).first()
            if not existing:
                owned_apiary = next((apiary for apiary in apiaries if apiary.owner_id == base_user.id), apiaries[0])
                session.add(ApiaryRental(owner_id=base_user.id, apiary_id=owned_apiary.id, title=rental_title,
                    provider="Илья Морозов", address="Башкортостан, демонстрационный участок",
                    start_date=date.today(), end_date=date.today() + timedelta(days=90), price_rub=28750,
                    status="active", note="Демо-договор для показа кабинета."))
        session.commit()


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Seed complete Digital Hive demo records")
    parser.add_argument("--url", default="http://127.0.0.1:8000", help="API base URL")
    parser.add_argument("--dry-run", action="store_true", help="Show the planned demo entities without contacting the API")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    if args.dry_run:
        print(json.dumps({"apiaries": 3, "hives": 45, "readings": 540, "tasks": 3, "journal_entries": 3, "rental_listings": 2, "orders": 1, "mercury_documents": 1}, ensure_ascii=False, indent=2))
        return 0
    try:
        print(json.dumps(seed_demo(DemoClient(args.url)), ensure_ascii=False))
        return 0
    except (ApiError, KeyError, TypeError, ValueError) as exc:
        print(f"Demo seed failed: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
