from conftest import make_reading
from app import db
from app.models import Apiary
from sqlmodel import Session


def test_health(client):
    assert client.get("/api/health").json() == {"status": "ok"}


def test_hive_requires_apiary(client):
    assert client.post("/api/hives", json={"apiary_id": 999, "number": 1}).status_code == 404


def test_apiary_crud_ownership_photos_and_happiness(client):
    data = {"name": "Моя пасека", "region": "Карелия", "lat": 61.2, "lon": 33.8,
            "address": "Лесная, 1", "description": "Северная точка", "honey_plants": ["кипрей"],
            "contacts": {"phone": "+70000000000"}}
    created = client.post("/api/apiaries", json=data)
    assert created.status_code == 201
    apiary = created.json()
    assert apiary["owner_id"] == client.test_user_id and apiary["address"] == data["address"]
    second = client.post("/api/apiaries", json=data | {"name": "Вторая"}).json()
    assert [item["id"] for item in client.get("/api/apiaries").json()] == [apiary["id"], second["id"]]
    hive = client.post("/api/hives", json={"apiary_id": apiary["id"], "number": 1}).json()
    from conftest import make_reading
    client.post("/api/readings", json={"readings": [make_reading(hive["id"], "2026-06-01T10:00:00Z")]})
    photo = client.post(f"/api/apiaries/{apiary['id']}/photos", json={"url": "https://example.test/apiary.jpg", "title": "Пасека"})
    assert photo.status_code == 201
    detail = client.get(f"/api/apiaries/{apiary['id']}").json()
    assert detail["photos"][0]["id"] == photo.json()["id"]
    assert detail["happiness"][0]["hive_id"] == hive["id"]
    assert client.patch(f"/api/apiaries/{apiary['id']}", json={"description": "Обновлено"}).json()["description"] == "Обновлено"
    assert client.delete(f"/api/apiaries/{apiary['id']}/photos/{photo.json()['id']}").status_code == 204
    assert client.delete(f"/api/apiaries/{apiary['id']}").status_code == 409
    assert client.get(f"/api/apiaries/{apiary['id']}/hives").status_code == 200


def test_apiary_data_is_isolated_between_owners(client):
    first = client.post("/api/apiaries", json={"name": "Первая", "region": "R", "lat": 1, "lon": 2}).json()
    from app.models import TrustedDevice, User
    import hashlib
    with Session(db.engine) as session:
        other = User(email="other@example.test", full_name="Other")
        session.add(other)
        session.commit()
        session.refresh(other)
        session.add(TrustedDevice(user_id=other.id, device_token_hash=hashlib.sha256(b"other-device").hexdigest(), session_token_hash=hashlib.sha256(b"other").hexdigest(), ip_address="testclient"))
        session.commit()
    headers = {"Authorization": "Bearer other"}
    assert client.get("/api/apiaries", headers=headers).json() == []
    assert client.get(f"/api/apiaries/{first['id']}", headers=headers).status_code == 404
    assert client.patch(f"/api/apiaries/{first['id']}", headers=headers, json={"name": "Hijack"}).status_code == 404
    assert client.delete(f"/api/apiaries/{first['id']}", headers=headers).status_code == 404


def test_hive_profile_devices_and_media(client, hive):
    profile_url = f"/api/hives/{hive['id']}/profile"
    profile = client.get(profile_url)
    assert profile.status_code == 200
    assert profile.json()["frame_count"] == 10
    updated = client.put(profile_url, json={
        "frame_count": 9, "colony_strength": 8.5, "brood_frames": 4,
        "inspection_tags": ["здоровая семья"], "queen_year": 2024,
        "queen_mark": "A7", "queen_breed": "Карника",
    })
    assert updated.status_code == 200
    assert updated.json()["queen_breed"] == "Карника"
    device = client.post(f"/api/hives/{hive['id']}/devices", json={
        "name": "Весы", "status": "warning", "battery_percent": 32,
    })
    assert device.status_code == 201
    for kind in ("photo", "audio"):
        response = client.post(f"/api/hives/{hive['id']}/media", json={
            "kind": kind, "url": f"https://example.test/{kind}", "title": kind,
        })
        assert response.status_code == 201
    result = client.get(profile_url).json()
    assert result["devices"][0]["battery_percent"] == 32
    assert result["photos"][0]["kind"] == "photo"
    assert result["audio"][0]["kind"] == "audio"


def test_hive_profile_media_unknown_hive(client):
    assert client.get("/api/hives/999/profile").status_code == 404


def test_ingest_and_raw(client, hive):
    rs = [make_reading(hive["id"], f"2026-06-01T10:{m:02d}:00Z", temp_in=34 + m / 10) for m in range(0, 30, 10)]
    assert client.post("/api/readings", json={"readings": rs}).json() == {"accepted": 3}
    raw = client.get(f"/api/hives/{hive['id']}/readings").json()
    assert len(raw) == 3 and raw[0]["temp_in"] == 34.0


def test_ingest_unknown_hive(client):
    r = client.post("/api/readings", json={"readings": [make_reading(42, "2026-06-01T10:00:00Z")]})
    assert r.status_code == 422


def test_hour_bucket(client, hive):
    rs = [
        make_reading(hive["id"], "2026-06-01T10:05:00Z", temp_in=34, weight_kg=48.0),
        make_reading(hive["id"], "2026-06-01T10:45:00Z", temp_in=36, weight_kg=48.4, lid_open=True),
        make_reading(hive["id"], "2026-06-01T11:10:00Z", temp_in=35, weight_kg=48.5),
    ]
    client.post("/api/readings", json={"readings": rs})
    pts = client.get(f"/api/hives/{hive['id']}/readings", params={"bucket": "hour"}).json()
    assert len(pts) == 2
    assert pts[0]["temp_in"] == 35.0 and pts[0]["weight_kg"] == 48.4 and pts[0]["lid_open"] is True
    assert pts[0]["count"] == 2


def test_range_filter_and_latest(client, hive):
    rs = [make_reading(hive["id"], f"2026-06-0{d}T12:00:00Z", weight_kg=40 + d) for d in (1, 2, 3)]
    client.post("/api/readings", json={"readings": rs})
    got = client.get(f"/api/hives/{hive['id']}/readings", params={"from": "2026-06-02T00:00:00Z"}).json()
    assert [g["weight_kg"] for g in got] == [42, 43]
    assert client.get(f"/api/hives/{hive['id']}/latest").json()["weight_kg"] == 43


def test_latest_empty(client, hive):
    assert client.get(f"/api/hives/{hive['id']}/latest").status_code == 404
