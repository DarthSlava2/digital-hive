"""API workflows from docs/demo-scenario.md.

Voice STT/LLM is not reliably automatable without external integrations, so
the journal API is covered directly. The label builder is frontend-only.
"""

from datetime import datetime, timezone

from sqlmodel import Session

from app import db
from app.models import PesticideField
from conftest import make_reading


def test_monitoring_demo_workflow(client, monkeypatch):
    client.headers.pop("Authorization", None)
    client.headers["X-Demo-Seed"] = "true"
    apiary = client.post(
        "/api/apiaries",
        json={"name": "Демо-пасека", "region": "Башкортостан", "lat": 54.7, "lon": 55.9},
    ).json()
    calm_hive = client.post(
        "/api/hives", json={"apiary_id": apiary["id"], "number": 1, "scheme_x": 0.2, "scheme_y": 0.3}
    ).json()
    alert_hive = client.post(
        "/api/hives", json={"apiary_id": apiary["id"], "number": 2, "scheme_x": 0.7, "scheme_y": 0.4}
    ).json()

    assert [item["id"] for item in client.get("/api/apiaries").json()] == [apiary["id"]]
    assert [item["number"] for item in client.get(f"/api/apiaries/{apiary['id']}/hives").json()] == [1, 2]

    readings = [
        make_reading(calm_hive["id"], "2026-06-01T12:00:00Z", weight_kg=48.0),
        make_reading(calm_hive["id"], "2026-06-01T12:10:00Z", weight_kg=48.2),
        make_reading(alert_hive["id"], "2026-06-01T12:00:00Z", temp_in=38.0),
    ]
    assert client.post("/api/readings", json={"readings": readings}).json() == {"accepted": 3}

    summary = client.get(f"/api/hives/{calm_hive['id']}/summary").json()
    assert summary["latest"]["weight_kg"] == 48.2
    assert summary["status"] == "ok"
    assert 0 <= summary["index"] <= 5
    assert len(client.get(f"/api/hives/{calm_hive['id']}/readings").json()) == 2

    alerts = client.get("/api/alerts", params={"hive_id": alert_hive["id"], "resolved": False}).json()
    assert len(alerts) == 1
    assert alerts[0]["kind"] == "overheat"
    assert client.post(f"/api/alerts/{alerts[0]['id']}/resolve").json()["resolved"] is True

    task_response = client.post(
        "/api/tasks",
        json={"hive_id": alert_hive["id"], "title": "Проверить вентиляцию", "due_at": "2026-06-02T09:00:00Z"},
    )
    assert task_response.status_code == 201
    task_id = task_response.json()["id"]
    assert client.get("/api/tasks", params={"hive_id": alert_hive["id"]}).json()[0]["id"] == task_id
    assert client.post(f"/api/tasks/{task_id}/complete").json()["done"] is True

    journal = client.post(
        "/api/journal",
        json={"hive_id": alert_hive["id"], "kind": "inspection", "text": "Осмотр после тревоги", "author": "Демо"},
    )
    assert journal.status_code == 201
    assert client.get("/api/journal", params={"hive_id": alert_hive["id"]}).json()[0]["id"] == journal.json()["id"]

    monkeypatch.setattr(
        "app.main.get_weather",
        lambda lat, lon: {
            "timezone": "Europe/Moscow",
            "current": {"temperature_2m": 21.0, "relative_humidity_2m": 58},
            "daily": [],
        },
    )
    weather = client.get(f"/api/apiaries/{apiary['id']}/weather")
    assert weather.status_code == 200
    assert weather.json()["current"]["temperature_2m"] == 21.0
    assert weather.json()["coordinates"] == {"lat": 54.7, "lon": 55.9}

    with Session(db.engine) as session:
        session.add(
            PesticideField(
                name="Поле у пасеки",
                owner="Хозяйство",
                chemical="Препарат демо",
                hazard_class=2,
                polygon=[[54.7005, 55.9005], [54.7005, 55.9015], [54.7015, 55.9015]],
                treated_at=datetime(2026, 6, 1, tzinfo=timezone.utc),
                safe_after=datetime(2026, 6, 3, tzinfo=timezone.utc),
            )
        )
        session.commit()
    monkeypatch.setattr("app.main.datetime", type("FixedDateTime", (), {"now": staticmethod(lambda tz=None: datetime(2026, 6, 2, tzinfo=timezone.utc))}))
    risks = client.get(f"/api/apiaries/{apiary['id']}/risks").json()
    assert risks["radius_m"] == 3000
    assert len(risks["warnings"]) == 1
    assert risks["warnings"][0]["chemical"] == "Препарат демо"


def test_rental_cabinet_and_mercury_demo_workflow(client, monkeypatch):
    monkeypatch.setenv("RENTAL_MODERATOR_TOKEN", "REDACTED")
    apiary = client.post(
        "/api/apiaries",
        json={"name": "Пасека для аренды", "region": "Татарстан", "lat": 55.7, "lon": 49.1},
    ).json()
    hive = client.post("/api/hives", json={"apiary_id": apiary["id"], "number": 7}).json()
    listing = client.post(
        "/api/rentals/listings",
        headers=client.auth_headers,
        json={
            "apiary_id": apiary["id"],
            "hive_id": hive["id"],
            "title": "Улей №7",
            "description": "Демо-объявление",
            "price_rub": 2500,
        },
    ).json()
    moderator = {"X-Moderator-Token": "REDACTED"}
    listing_path = f"/api/rentals/listings/{listing['id']}"
    assert client.get("/api/rentals/listings").json() == []
    assert client.post(f"{listing_path}/submit", headers=moderator).json()["status"] == "pending"
    assert client.post(
        f"{listing_path}/moderate", headers=moderator, json={"status": "approved"}
    ).json()["status"] == "approved"
    catalogue = client.get("/api/rentals/listings").json()
    assert [item["id"] for item in catalogue] == [listing["id"]]

    order = client.post(
        f"{listing_path}/orders",
        headers={"X-Demo-Seed": "true"},
        json={"renter_name": "Демо-арендатор", "renter_email": "demo@example.com", "label_text": "Демо"},
    )
    assert order.status_code == 201
    assert order.json()["status"] == "new"
    token = order.json()["access_token"]
    cabinet = client.get("/api/rentals/orders", headers={"Authorization": f"Bearer {token}"})
    assert cabinet.status_code == 200
    assert len(cabinet.json()) == 1
    assert cabinet.json()[0]["id"] == order.json()["id"]
    assert client.get("/api/rentals/orders").status_code == 401

    vsd = client.post(
        "/api/fgis/mercury/vsd",
        json={
            "apiary_id": apiary["id"],
            "recipient": "ООО Демо",
            "product_name": "Мёд цветочный",
            "weight_kg": 12.5,
            "batch_number": "DEMO-LOT-1",
            "production_date": "2026-06-01",
            "expiry_date": "2028-06-01",
            "examination_conclusion": "Демонстрационная ветсанэкспертиза",
        },
    )
    assert vsd.status_code == 200
    assert vsd.json()["document_type"] == "DEMO_VSD"
    pdf = client.get(f"/api/fgis/mercury/vsd/{vsd.json()['document_id']}/pdf")
    assert pdf.status_code == 200
    assert pdf.headers["content-type"] == "application/pdf"
    assert pdf.content.startswith(b"%PDF-")
