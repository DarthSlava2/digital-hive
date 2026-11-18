from datetime import datetime, timezone

from app.analytics.happiness import happiness_index
from conftest import make_reading
from app.models import Reading


def reading(**kwargs):
    data = make_reading(1, "2026-11-18T10:00:00Z", **kwargs)
    return Reading.model_validate(data)


def test_normal_reading_is_happy():
    result = happiness_index(reading(), [])
    assert result["index"] >= 4.5
    assert result["status"] == "ok"


def test_overheat_component_and_status():
    result = happiness_index(reading(temp_in=38), [])
    assert result["components"]["temp_in"] == 0
    assert result["status"] == "critical"


def test_co2_alarm_component_and_status():
    result = happiness_index(reading(co2_ppm=11000), [])
    assert result["components"]["co2_ppm"] == 0
    assert result["status"] == "critical"


def test_tilt_fall_component_and_status():
    result = happiness_index(reading(tilt_deg=16), [])
    assert result["components"]["tilt"] == 0
    assert result["status"] == "critical"


def test_swarm_frequency_component_and_status():
    result = happiness_index(reading(sound_freq_hz=450), [])
    assert result["components"]["sound"] == 0
    assert result["status"] == "critical"


def test_sharp_weight_drop_component_and_status():
    old = Reading.model_validate(make_reading(1, "2026-11-18T09:30:00Z", weight_kg=50))
    latest = reading(weight_kg=48.8)
    result = happiness_index(latest, [old])
    assert result["components"]["weight_trend"] == 0
    assert result["status"] == "critical"


def test_comfort_and_alarm_boundaries():
    assert happiness_index(reading(temp_in=33), [])["components"]["temp_in"] == 1
    assert happiness_index(reading(temp_in=30), [])["components"]["temp_in"] == 0
    assert happiness_index(reading(humidity=40), [])["components"]["humidity"] == 0


def test_co2_comfort_and_alert_boundaries():
    assert happiness_index(reading(co2_ppm=8000), [])["components"]["co2_ppm"] == 1
    assert happiness_index(reading(co2_ppm=10000), [])["components"]["co2_ppm"] == 0


def test_empty_history_has_neutral_weight_trend():
    assert happiness_index(reading(), [])["components"]["weight_trend"] == 1


def test_open_lid_is_half_score_without_critical_status():
    result = happiness_index(reading(lid_open=True), [])
    assert result["components"]["lid"] == 0.5
    assert result["status"] == "ok"


def test_summary_endpoint_and_missing_hive_or_readings(client, hive):
    base = "2026-11-18T10:00:00Z"
    assert client.get("/api/hives/999/summary").status_code == 404
    assert client.get(f"/api/hives/{hive['id']}/summary").status_code == 404
    client.post("/api/readings", json={"readings": [make_reading(hive["id"], base)]})
    response = client.get(f"/api/hives/{hive['id']}/summary")
    assert response.status_code == 200
    assert response.json()["hive_id"] == hive["id"]
    assert response.json()["status"] == "ok"
    assert response.json()["latest"]["temp_in"] == 34.8
