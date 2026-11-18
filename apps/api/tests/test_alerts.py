from datetime import datetime, timezone

from app.analytics.alerts import evaluate
from app.models import Reading
from conftest import make_reading


def reading(**values):
    data = make_reading(1, "2026-11-18T10:00:00Z", **values)
    data["ts"] = datetime(2026, 11, 18, 10, 0, tzinfo=timezone.utc)
    return Reading(**data)


def kinds(result):
    return {item["kind"] for item in result}


def test_overheat_triggers_critical():
    assert evaluate(reading(temp_in=38), []) == [
        {"kind": "overheat", "severity": "critical", "message": "Перегрев гнезда: 38 °C"}
    ]


def test_humidity_triggers_critical():
    assert "humidity" in kinds(evaluate(reading(humidity=81), []))


def test_co2_triggers_critical():
    assert "co2" in kinds(evaluate(reading(co2_ppm=10001), []))


def test_swarm_frequency_triggers():
    assert "swarm" in kinds(evaluate(reading(sound_freq_hz=450), []))


def test_stress_noise_triggers():
    assert "stress" in kinds(evaluate(reading(sound_db=66), []))


def test_open_lid_triggers():
    assert "lid_open" in kinds(evaluate(reading(lid_open=True), []))


def test_fall_tilt_triggers():
    assert "fall" in kinds(evaluate(reading(tilt_deg=16), []))


def test_weight_drop_triggers_in_one_hour_window():
    earlier = reading(weight_kg=50)
    earlier.ts = datetime(2026, 11, 18, 9, 30, tzinfo=timezone.utc)
    assert "weight_drop" in kinds(evaluate(reading(weight_kg=48.9), [earlier]))


def test_normal_reading_has_no_alerts():
    assert evaluate(reading(), []) == []


def test_intermediate_values_are_warnings():
    result = evaluate(reading(temp_in=36.5, humidity=45, co2_ppm=9000, sound_db=60, tilt_deg=10), [])
    assert {item["kind"] for item in result} == {"overheat", "humidity", "co2", "stress", "fall"}
    assert {item["severity"] for item in result} == {"warn"}


def test_reading_endpoint_does_not_duplicate_unresolved_alert(client, hive):
    payload = {"readings": [
        make_reading(hive["id"], "2026-11-18T10:00:00Z", temp_in=38),
        make_reading(hive["id"], "2026-11-18T10:01:00Z", temp_in=39),
    ]}
    assert client.post("/api/readings", json=payload).status_code == 201
    assert client.post("/api/readings", json={"readings": [
        make_reading(hive["id"], "2026-11-18T10:02:00Z", temp_in=39),
    ]}).status_code == 201
    alerts = client.get("/api/alerts?hive_id=" + str(hive["id"])).json()
    assert [item["kind"] for item in alerts] == ["overheat"]


def test_resolve_alert_and_filter_resolved(client, hive):
    client.post("/api/readings", json={"readings": [
        make_reading(hive["id"], "2026-11-18T10:00:00Z", temp_in=38),
    ]})
    alert = client.get("/api/alerts").json()[0]
    response = client.post(f"/api/alerts/{alert['id']}/resolve")
    assert response.status_code == 200
    assert response.json()["resolved"] is True
    assert client.get("/api/alerts?resolved=false").json() == []
    assert len(client.get("/api/alerts?resolved=true").json()) == 1


def test_alert_filters_by_hive_and_newest_first(client, hive):
    other_apiary = client.post("/api/apiaries", json={
        "name": "Другая пасека", "region": "Алтай", "lat": 52, "lon": 85,
    }).json()
    other_hive = client.post("/api/hives", json={"apiary_id": other_apiary["id"], "number": 2}).json()
    client.post("/api/readings", json={"readings": [
        make_reading(hive["id"], "2026-11-18T10:00:00Z", temp_in=38),
        make_reading(other_hive["id"], "2026-11-18T10:01:00Z", co2_ppm=11000),
    ]})
    filtered = client.get(f"/api/alerts?hive_id={hive['id']}").json()
    all_alerts = client.get("/api/alerts").json()
    assert len(filtered) == 1
    assert [item["ts"] for item in all_alerts] == sorted(
        [item["ts"] for item in all_alerts], reverse=True
    )


def test_resolve_missing_alert_returns_404(client):
    assert client.post("/api/alerts/999/resolve").status_code == 404
