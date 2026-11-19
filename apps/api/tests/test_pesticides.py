from datetime import datetime, timezone

from sqlmodel import Session

from app import db
from app.models import PesticideField


def add_field(client, **overrides):
    values = {
        "name": "Поле у реки",
        "owner": "Фермерское хозяйство",
        "chemical": "Препарат X",
        "hazard_class": 2,
        "polygon": [[54.7005, 55.9005], [54.7005, 55.9015], [54.7015, 55.9015], [54.7015, 55.9005]],
        "treated_at": datetime(2026, 11, 18, tzinfo=timezone.utc),
        "safe_after": datetime(2026, 11, 18, tzinfo=timezone.utc),
    }
    values.update(overrides)
    with Session(db.engine) as session:
        field = PesticideField(**values)
        session.add(field)
        session.commit()


def test_pesticides_are_read_from_existing_fields_only(client, hive):
    assert client.get("/api/pesticides").json() == []
    add_field(client)

    response = client.get("/api/pesticides")

    assert response.status_code == 200
    assert response.json()[0]["chemical"] == "Препарат X"
    assert response.json()[0]["is_active"] is False


def test_apiary_risks_measure_polygon_distance_and_safe_after(client, hive):
    add_field(client)

    response = client.get(f"/api/apiaries/{hive['apiary_id']}/risks")

    assert response.status_code == 200
    payload = response.json()
    assert payload["radius_m"] == 3000
    assert len(payload["fields"]) == 1
    assert 60 < payload["fields"][0]["distance_m"] < 70
    assert payload["fields"][0]["risk_level"] == "warning"
    assert payload["warnings"] == []


def test_apiary_risks_warn_for_active_treatment(client, hive):
    add_field(client, safe_after=datetime(2026, 11, 20, tzinfo=timezone.utc))

    payload = client.get(f"/api/apiaries/{hive['apiary_id']}/risks").json()

    assert len(payload["warnings"]) == 1
    assert payload["warnings"][0]["is_active"] is True


def test_apiary_risks_ignore_invalid_polygons_and_distant_fields(client, hive):
    add_field(client, polygon=[[54.7, 55.9], [54.7, 55.91]], name="Неполный контур")
    add_field(client, polygon=[[55.0, 56.0], [55.0, 56.01], [55.01, 56.01]], name="Далёкое поле")

    response = client.get(f"/api/apiaries/{hive['apiary_id']}/risks")

    assert response.status_code == 200
    assert response.json()["fields"] == []


def test_apiary_risks_validate_apiary_and_not_found(client, hive):
    assert client.get("/api/apiaries/999/risks").status_code == 404


def test_local_demo_apiary_gets_visible_pesticide_field(client, hive, monkeypatch):
    monkeypatch.setenv("DIGITAL_HIVE_LOCAL_DEMO", "1")
    apiary = client.post("/api/apiaries", json={
        "name": "Demo Apiary pesticide", "region": "Demo", "lat": 54.7, "lon": 55.9,
    }).json()

    response = client.get(f"/api/apiaries/{apiary['id']}/risks")

    assert response.status_code == 200
    payload = response.json()
    assert len(payload["fields"]) == 1
    assert payload["fields"][0]["name"].startswith("Демо-обработка")
    assert payload["fields"][0]["is_active"] is True
    assert payload["fields"][0]["distance_m"] < payload["radius_m"]

