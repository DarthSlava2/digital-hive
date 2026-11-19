import smtplib
from datetime import datetime, timezone

import pytest
from sqlmodel import Session, select

from app import db
from app.models import Alert, ApiaryRental, JournalEntry, PesticideField, RentalEmailOrder, RentalListing, RentalListingPhoto, Reading, Task, User
from app.seed_demo import DemoClient, seed_demo


class LocalDemoClient(DemoClient):
    def __init__(self):
        self.base_url = "http://testserver"
        self.timeout = 10
        self.access_token = "digital-hive-demo-renter-session"

    def request(self, method, path, body=None):
        from fastapi.testclient import TestClient
        from app.main import app

        headers = {"X-Demo-Seed": "true", "X-Moderator-Token": "seed-secret"}
        if path == "/api/rentals/orders":
            headers["Authorization"] = f"Bearer {self.access_token}"
        with TestClient(app) as client:
            response = client.request(method, path, json=body, headers=headers)
        if response.status_code >= 400:
            raise AssertionError(f"{method} {path}: {response.status_code} {response.text}")
        return response.json() if response.content else None


def test_demo_seed_is_complete_and_idempotent(client, monkeypatch):
    from app.seed_demo import DemoClient

    monkeypatch.setattr(DemoClient, "request", LocalDemoClient.request)
    monkeypatch.setenv("RENTAL_MODERATOR_TOKEN", "seed-secret")
    monkeypatch.setenv("DIGITAL_HIVE_LOCAL_DEMO", "1")
    monkeypatch.setattr("app.main.send_verification_code", lambda *_: (_ for _ in ()).throw(AssertionError("SMTP called")))
    demo = LocalDemoClient()
    first = seed_demo(demo)
    assert first == {
        "apiaries": 3, "hives": 45, "readings_accepted": 540,
        "tasks_created": 3, "journal_entries_created": 3,
        "listings_created": 2, "orders_created": 1, "mercury_document_created": 1,
    }
    second = seed_demo(demo)
    assert second["apiaries"] == 3 and second["hives"] == 45
    assert {item["name"] for item in demo.get("/api/apiaries")} >= {"Пасека Уфа", "Пасека Иглинский район"}
    with Session(db.engine) as session:
        readings = session.exec(select(Reading)).all()
        assert len(readings) == 540
        assert len({reading.hive_id for reading in readings}) == 45
        assert abs((max(reading.ts for reading in readings) - datetime.now(timezone.utc)).total_seconds()) < 3600
        assert len(session.exec(select(Alert).where(Alert.resolved.is_(False))).all()) >= 1
        assert len(session.exec(select(Task)).all()) == 3
        assert len(session.exec(select(JournalEntry)).all()) == 3
        assert len(session.exec(select(RentalListing)).all()) == 8
        listings = session.exec(select(RentalListing)).all()
        assert all(session.exec(select(RentalListingPhoto).where(RentalListingPhoto.listing_id == item.id)).all() for item in listings)
        sellers = session.exec(select(User).where(User.email.like("demo.seller%@digital-hive.local"))).all()
        assert len(sellers) == 6
        assert all(len(session.exec(select(RentalListing).where(RentalListing.owner_id == seller.id)).all()) == 1 for seller in sellers)
        demo_user = session.exec(select(User).where(User.email == "user@digital-hive.local")).first()
        assert len(session.exec(select(ApiaryRental).where(ApiaryRental.owner_id == demo_user.id)).all()) == 1
        assert len(session.exec(select(PesticideField)).all()) == 3
        pesticide = session.exec(select(PesticideField).where(PesticideField.name == "Демо-обработка · поле 3")).first()
        assert pesticide is not None
        # The treatment plot is roughly 1.5-2 km from the first demo apiary.
        first_apiary = next(item for item in demo.get("/api/apiaries") if item["name"] == "Demo Apiary 1")
        center = pesticide.polygon[0]
        north_m = (center[0] - first_apiary["lat"]) * 111_000
        east_m = (center[1] - first_apiary["lon"]) * 111_000 * 0.58
        assert (north_m**2 + east_m**2) ** 0.5 < 3000
        orders = session.exec(select(RentalEmailOrder)).all()
        assert len(orders) == 1 and orders[0].email_verified_at is not None
    assert demo.get("/api/rentals/orders")[0]["listing"]["title"] == "[ДЕМО] Улей для аренды на сезон"
    assert second["readings_accepted"] == second["tasks_created"] == 0
    assert second["journal_entries_created"] == second["listings_created"] == 0
    assert second["orders_created"] == 0


def test_demo_seed_header_cannot_skip_email_for_remote_clients(client, hive, monkeypatch):
    monkeypatch.setenv("RENTAL_MODERATOR_TOKEN", "moderator")
    listing = client.post("/api/rentals/listings", json={
        "apiary_id": hive["apiary_id"], "hive_id": hive["id"], "title": "Test", "price_rub": 100,
    }, headers=client.auth_headers).json()
    headers = {"X-Moderator-Token": "moderator"}
    client.post(f"/api/rentals/listings/{listing['id']}/submit", headers=headers)
    client.post(f"/api/rentals/listings/{listing['id']}/moderate", headers=headers, json={"status": "approved"})
    monkeypatch.setattr("app.main.send_verification_code", lambda *_: (_ for _ in ()).throw(smtplib.SMTPException("SMTP required")))
    from app.main import create_rental_order
    from app.main import RentalOrderCreate
    from unittest.mock import Mock

    fake_request = Mock(client=Mock(host="203.0.113.10"))
    from fastapi import HTTPException
    with Session(db.engine) as session, pytest.raises(HTTPException) as error:
        create_rental_order(
            listing["id"], RentalOrderCreate(renter_name="Demo", renter_email="demo@example.com"),
            fake_request, "true", "198.51.100.1", session,
        )
    assert error.value.status_code == 502
