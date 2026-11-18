from datetime import datetime, timedelta, timezone

import pytest

from app.analytics.alerts import evaluate
from app.models import Reading
from conftest import make_reading


def reading(**changes):
    values = dict(
        hive_id=1,
        ts=datetime(2026, 11, 18, 10, tzinfo=timezone.utc),
        temp_in=34.8,
        temp_out=15,
        humidity=60,
        co2_ppm=4000,
        weight_kg=48,
        sound_db=47,
        sound_freq_hz=240,
        tilt_deg=1,
        lid_open=False,
    )
    return Reading(**(values | changes))


@pytest.mark.parametrize(
    ("changes", "kind", "severity"),
    [
        ({"temp_in": 38}, "overheat", "critical"),
        ({"humidity": 85}, "humidity", "critical"),
        ({"co2_ppm": 10001}, "co2", "critical"),
        ({"sound_freq_hz": 450}, "swarm", "critical"),
        ({"sound_db": 66}, "stress", "critical"),
        ({"lid_open": True}, "lid_open", "critical"),
        ({"tilt_deg": 16}, "fall", "critical"),
    ],
)
def test_each_sensor_rule_fires(changes, kind, severity):
    alerts = evaluate(reading(**changes), [])

    assert any(alert["kind"] == kind and alert["severity"] == severity for alert in alerts)
    assert all(alert["message"] for alert in alerts)


def test_normal_reading_has_no_alerts():
    assert evaluate(reading(), []) == []


def test_warning_ranges_are_reported_as_warn():
    alerts = evaluate(reading(temp_in=32, humidity=45, co2_ppm=9000, sound_db=60, tilt_deg=10), [])

    assert {alert["kind"] for alert in alerts} == {"overheat", "humidity", "co2", "stress", "fall"}
    assert all(alert["severity"] == "warn" for alert in alerts)


def test_weight_drop_over_one_kg_inside_hour_is_critical():
    earlier = reading(weight_kg=50)
    latest = reading(ts=earlier.ts + timedelta(minutes=50), weight_kg=48.8)

    alerts = evaluate(latest, [earlier])

    assert any(alert["kind"] == "weight_drop" and alert["severity"] == "critical" for alert in alerts)


def test_gradual_weight_drop_inside_hour_is_detected():
    start = reading(weight_kg=50)
    middle = reading(ts=start.ts + timedelta(minutes=20), weight_kg=49.4)
    latest = reading(ts=start.ts + timedelta(minutes=40), weight_kg=48.8)

    alerts = evaluate(latest, [start, middle])

    assert any(alert["kind"] == "weight_drop" for alert in alerts)


def test_reading_endpoint_creates_alerts_and_avoids_unresolved_duplicates(client, hive):
    first = make_reading(hive["id"], "2026-11-18T10:00:00Z", temp_in=38)
    second = make_reading(hive["id"], "2026-11-18T10:05:00Z", temp_in=39)

    assert client.post("/api/readings", json={"readings": [first]}).status_code == 201
    assert client.post("/api/readings", json={"readings": [second]}).status_code == 201
    alerts = client.get("/api/alerts", params={"hive_id": hive["id"]}).json()

    assert len(alerts) == 1
    assert alerts[0]["kind"] == "overheat"


def test_resolved_alert_allows_a_new_alert_of_same_kind(client, hive):
    for minute in (0, 5):
        payload = make_reading(hive["id"], f"2026-11-18T10:{minute:02d}:00Z", lid_open=True)
        assert client.post("/api/readings", json={"readings": [payload]}).status_code == 201
        if minute == 0:
            alert = client.get("/api/alerts").json()[0]
            assert client.post(f"/api/alerts/{alert['id']}/resolve").json()["resolved"] is True

    assert len(client.get("/api/alerts").json()) == 2


def test_alert_filters_and_newest_first(client, hive):
    for ts, lid_open in (("2026-11-18T10:00:00Z", True), ("2026-11-18T10:05:00Z", False)):
        payload = make_reading(hive["id"], ts, temp_in=38, lid_open=lid_open)
        assert client.post("/api/readings", json={"readings": [payload]}).status_code == 201
    alerts = client.get("/api/alerts", params={"hive_id": hive["id"], "resolved": "false"}).json()

    assert len(alerts) == 2
    assert alerts[0]["ts"] >= alerts[1]["ts"]
    assert {alert["kind"] for alert in alerts} == {"overheat", "lid_open"}
    assert client.get("/api/alerts", params={"hive_id": -1}).json() == []


def test_resolve_missing_alert_returns_404(client):
    assert client.post("/api/alerts/999/resolve").status_code == 404


def test_out_of_order_batch_evaluates_weight_trend_chronologically(client, hive):
    later = make_reading(hive["id"], "2026-11-18T10:40:00Z", weight_kg=48.8)
    earlier = make_reading(hive["id"], "2026-11-18T10:00:00Z", weight_kg=50)

    response = client.post("/api/readings", json={"readings": [later, earlier]})

    assert response.status_code == 201
    alerts = client.get("/api/alerts").json()
    assert any(alert["kind"] == "weight_drop" for alert in alerts)
