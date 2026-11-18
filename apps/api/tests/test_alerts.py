from datetime import datetime, timezone

from app.analytics.alerts import evaluate
from app.models import Alert, Reading
from conftest import make_reading


def _reading(**overrides):
    data = make_reading(1, "2026-11-18T10:00:00Z") | overrides
    if isinstance(data["ts"], str):
        data["ts"] = datetime.fromisoformat(data["ts"].replace("Z", "+00:00"))
    return Reading(**data)


def _kinds(items):
    return {item["kind"] for item in items}


def test_each_alert_rule_fires():
    cases = [
        ({"temp_in": 38}, "overheat"),
        ({"humidity": 81}, "humidity"),
        ({"co2_ppm": 10001}, "co2"),
        ({"sound_freq_hz": 450}, "swarm"),
        ({"sound_db": 66}, "stress"),
        ({"lid_open": True}, "lid_open"),
        ({"tilt_deg": 16}, "fall"),
    ]
    for overrides, kind in cases:
        assert kind in _kinds(evaluate(_reading(**overrides), []))

    earlier = _reading(weight_kg=50, ts=datetime(2026, 11, 18, 9, 30, tzinfo=timezone.utc))
    assert "weight_drop" in _kinds(evaluate(_reading(weight_kg=48.8), [earlier]))


def test_normal_reading_has_no_alerts():
    assert evaluate(_reading(), []) == []


def test_warn_zones_and_critical_boundaries():
    assert {a["kind"]: a["severity"] for a in evaluate(_reading(temp_in=32, humidity=45, co2_ppm=9000, sound_db=60, tilt_deg=8), [])} == {
        "overheat": "warn", "humidity": "warn", "co2": "warn", "stress": "warn", "fall": "warn"
    }
    assert {a["kind"]: a["severity"] for a in evaluate(_reading(temp_in=29, humidity=39, co2_ppm=10001), [])} == {
        "overheat": "critical", "humidity": "critical", "co2": "critical"
    }


def test_weight_drop_ignores_readings_outside_hour():
    earlier = _reading(weight_kg=50, ts=datetime(2026, 11, 18, 8, 59, tzinfo=timezone.utc))
    assert "weight_drop" not in _kinds(evaluate(_reading(weight_kg=48), [earlier]))


def test_ingest_creates_alert_and_suppresses_unresolved_duplicate(client, hive):
    payload = make_reading(hive["id"], "2026-11-18T10:00:00Z", temp_in=38)
    assert client.post("/api/readings", json={"readings": [payload]}).status_code == 201
    payload["ts"] = "2026-11-18T10:01:00Z"
    assert client.post("/api/readings", json={"readings": [payload]}).status_code == 201
    alerts = client.get("/api/alerts").json()
    assert len([a for a in alerts if a["kind"] == "overheat"]) == 1


def test_resolved_alert_can_be_created_again(client, hive):
    payload = make_reading(hive["id"], "2026-11-18T10:00:00Z", temp_in=38)
    client.post("/api/readings", json={"readings": [payload]})
    alert = client.get("/api/alerts").json()[0]
    assert client.post(f"/api/alerts/{alert['id']}/resolve").json()["resolved"] is True
    payload["ts"] = "2026-11-18T10:01:00Z"
    client.post("/api/readings", json={"readings": [payload]})
    assert len(client.get("/api/alerts").json()) == 2


def test_alert_filters_and_newest_first(client, hive):
    first = make_reading(hive["id"], "2026-11-18T10:00:00Z", temp_in=38)
    second = make_reading(hive["id"], "2026-11-18T11:00:00Z", humidity=85)
    client.post("/api/readings", json={"readings": [first, second]})
    alerts = client.get("/api/alerts").json()
    assert alerts[0]["kind"] == "humidity"
    assert client.get(f"/api/alerts?hive_id={hive['id']}&resolved=false").json() == alerts
    assert client.get("/api/alerts?resolved=true").json() == []
    assert client.get("/api/alerts?hive_id=999").json() == []


def test_resolve_missing_alert_returns_404(client):
    assert client.post("/api/alerts/999/resolve").status_code == 404
