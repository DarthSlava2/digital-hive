import pytest

from app.analytics.alerts import evaluate
from app.models import ReadingIn
from conftest import make_reading


def _reading(**changes):
    return ReadingIn.model_validate(make_reading(1, "2026-11-18T10:00:00Z") | changes)


@pytest.mark.parametrize(
    ("changes", "expected"),
    [
        ({"temp_in": 38}, "overheat"),
        ({"humidity": 85}, "humidity"),
        ({"co2_ppm": 11000}, "co2"),
        ({"sound_freq_hz": 450}, "swarm"),
        ({"sound_db": 66}, "stress"),
        ({"tilt_deg": 16}, "fall"),
        ({"weight_kg": 48.9}, "weight_drop"),
        ({"lid_open": True}, "lid_open"),
    ],
)
def test_each_alert_kind_is_detected(changes, expected):
    alerts = evaluate(_reading(**changes), [_reading(weight_kg=50)])
    assert expected in {alert["kind"] for alert in alerts}


def test_normal_reading_has_no_alerts():
    assert evaluate(_reading(), []) == []


def test_warning_bands_are_warn():
    cases = [
        (_reading(temp_in=32), "overheat"),
        (_reading(humidity=45), "humidity"),
        (_reading(co2_ppm=9000), "co2"),
        (_reading(sound_db=60), "stress"),
        (_reading(tilt_deg=10), "fall"),
        (_reading(weight_kg=49.4), "weight_drop"),
    ]
    for reading, kind in cases:
        alert = next(item for item in evaluate(reading, [_reading(weight_kg=50)]) if item["kind"] == kind)
        assert alert["severity"] == "warn"


def test_weight_drop_accumulates_across_readings_in_hour():
    history = [
        _reading(ts="2026-11-18T09:20:00Z", weight_kg=50),
        _reading(ts="2026-11-18T09:50:00Z", weight_kg=49.4),
    ]
    alerts = evaluate(_reading(weight_kg=48.8), history)
    assert next(a for a in alerts if a["kind"] == "weight_drop")["severity"] == "critical"


def test_ingest_creates_alert_and_does_not_duplicate_unresolved(client, hive):
    payload = make_reading(hive["id"], "2026-11-18T10:00:00Z", temp_in=38)
    for _ in range(2):
        assert client.post("/api/readings", json={"readings": [payload]}).status_code == 201
    alerts = client.get("/api/alerts", params={"hive_id": hive["id"]}).json()
    assert len([a for a in alerts if a["kind"] == "overheat"]) == 1


def test_resolved_alert_can_be_created_again(client, hive):
    payload = make_reading(hive["id"], "2026-11-18T10:00:00Z", temp_in=38)
    client.post("/api/readings", json={"readings": [payload]})
    alert_id = client.get("/api/alerts").json()[0]["id"]
    assert client.post(f"/api/alerts/{alert_id}/resolve").json()["resolved"] is True
    payload["ts"] = "2026-11-18T10:01:00Z"
    client.post("/api/readings", json={"readings": [payload]})
    assert len(client.get("/api/alerts", params={"hive_id": hive["id"]}).json()) == 2


def test_alert_filters_and_newest_first(client, hive):
    for minute, temp in [(0, 38), (1, 29)]:
        payload = make_reading(hive["id"], f"2026-11-18T10:0{minute}:00Z", temp_in=temp)
        client.post("/api/readings", json={"readings": [payload]})
    alerts = client.get("/api/alerts", params={"hive_id": hive["id"], "resolved": "false"}).json()
    assert alerts
    assert alerts == sorted(alerts, key=lambda a: (a["ts"], a["id"]), reverse=True)
    assert client.get("/api/alerts", params={"resolved": "true"}).json() == []


def test_resolve_missing_alert_returns_404(client):
    assert client.post("/api/alerts/999/resolve").status_code == 404


def test_alert_list_can_filter_by_hive(client, hive):
    other_apiary = client.post("/api/apiaries", json={"name": "Другая", "region": "Алтай", "lat": 52, "lon": 85}).json()
    other = client.post("/api/hives", json={"apiary_id": other_apiary["id"], "number": 1}).json()
    for hive_id, minute in [(hive["id"], "00"), (other["id"], "01")]:
        payload = make_reading(hive_id, f"2026-11-18T10:{minute}:00Z", temp_in=38)
        client.post("/api/readings", json={"readings": [payload]})
    results = client.get("/api/alerts", params={"hive_id": hive["id"]}).json()
    assert results and {item["hive_id"] for item in results} == {hive["id"]}
