from datetime import datetime, timedelta, timezone

import pytest
from sqlmodel import Session, select

from app.analytics.alerts import evaluate
from app.models import Alert, Reading
from conftest import make_reading


def reading(**values):
    data = make_reading(1, "2026-06-01T12:00:00Z", **values)
    data["ts"] = datetime.fromisoformat(data["ts"].replace("Z", "+00:00"))
    return Reading(**data)


@pytest.mark.parametrize(
    ("values", "kind", "severity"),
    [
        ({"temp_in": 38}, "overheat", "critical"),
        ({"humidity": 35}, "humidity", "critical"),
        ({"co2_ppm": 11000}, "co2", "critical"),
        ({"sound_freq_hz": 450}, "swarm", "critical"),
        ({"sound_db": 66}, "stress", "critical"),
        ({"lid_open": True}, "lid_open", "warn"),
        ({"tilt_deg": 16}, "fall", "critical"),
        ({"temp_in": 32}, "overheat", "warn"),
        ({"humidity": 45}, "humidity", "warn"),
        ({"co2_ppm": 9000}, "co2", "warn"),
        ({"sound_freq_hz": 350}, "swarm", "warn"),
        ({"sound_db": 60}, "stress", "warn"),
        ({"tilt_deg": 10}, "fall", "warn"),
    ],
)
def test_each_rule_fires_with_expected_severity(values, kind, severity):
    result = evaluate(reading(**values), [])
    assert {item["kind"]: item["severity"] for item in result}[kind] == severity
    assert all(item["message"] for item in result)


def test_normal_reading_has_no_alerts():
    assert evaluate(reading(), []) == []


def test_weight_drop_detects_any_window_up_to_one_hour():
    earlier = reading(weight_kg=48)
    latest = reading(weight_kg=46.8)
    latest.ts = earlier.ts + timedelta(minutes=59)
    assert {item["kind"]: item["severity"] for item in evaluate(latest, [earlier])}["weight_drop"] == "critical"


def test_weight_drop_warns_between_half_and_one_kg():
    earlier = reading(weight_kg=48)
    latest = reading(weight_kg=47.25)
    latest.ts = earlier.ts + timedelta(hours=1)
    assert {item["kind"]: item["severity"] for item in evaluate(latest, [earlier])}["weight_drop"] == "warn"


def test_reading_ingest_creates_alerts_and_prevents_active_duplicates(client, hive):
    first = make_reading(hive["id"], "2026-06-01T12:00:00Z", temp_in=38)
    second = make_reading(hive["id"], "2026-06-01T12:05:00Z", temp_in=39)
    assert client.post("/api/readings", json={"readings": [first]}).status_code == 201
    assert client.post("/api/readings", json={"readings": [second]}).status_code == 201
    alerts = client.get("/api/alerts").json()
    assert len(alerts) == 1
    assert alerts[0]["kind"] == "overheat"


def test_resolved_alert_can_be_created_again(client, hive):
    payload = {"readings": [make_reading(hive["id"], "2026-06-01T12:00:00Z", lid_open=True)]}
    client.post("/api/readings", json=payload)
    alert_id = client.get("/api/alerts").json()[0]["id"]
    assert client.post(f"/api/alerts/{alert_id}/resolve").json()["resolved"] is True
    payload["readings"][0]["ts"] = "2026-06-01T12:05:00Z"
    client.post("/api/readings", json=payload)
    assert len(client.get("/api/alerts").json()) == 2


def test_alert_filters_by_hive_and_resolved(client, hive):
    client.post(
        "/api/readings",
        json={"readings": [make_reading(hive["id"], "2026-06-01T12:00:00Z", lid_open=True)]},
    )
    other_apiary = client.post(
        "/api/apiaries", json={"name": "Вторая", "region": "Регион", "lat": 1, "lon": 1}
    ).json()
    other_hive = client.post("/api/hives", json={"apiary_id": other_apiary["id"], "number": 2}).json()
    client.post(
        "/api/readings",
        json={"readings": [make_reading(other_hive["id"], "2026-06-01T12:01:00Z", lid_open=True)]},
    )
    first_alert_id = client.get(f"/api/alerts?hive_id={hive['id']}").json()[0]["id"]
    client.post(f"/api/alerts/{first_alert_id}/resolve")
    assert len(client.get(f"/api/alerts?hive_id={hive['id']}&resolved=true").json()) == 1
    assert len(client.get("/api/alerts?resolved=false").json()) == 1
    assert len(client.get("/api/alerts").json()) == 2


def test_resolve_missing_alert_returns_404(client):
    assert client.post("/api/alerts/999/resolve").status_code == 404


def test_alerts_are_returned_newest_first(client, hive):
    for timestamp in ("2026-06-01T12:00:00Z", "2026-06-01T12:05:00Z"):
        client.post(
            "/api/readings",
            json={"readings": [make_reading(hive["id"], timestamp, lid_open=True)]},
        )
        alerts = client.get("/api/alerts").json()
        if len(alerts) == 1:
            client.post(f"/api/alerts/{alerts[0]['id']}/resolve")
    alerts = client.get("/api/alerts").json()
    assert alerts[0]["ts"] > alerts[1]["ts"]
