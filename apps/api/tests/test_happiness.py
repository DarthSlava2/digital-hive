from datetime import datetime, timedelta, timezone

import pytest

from app.analytics.happiness import happiness_index
from conftest import make_reading
from app.models import Reading


def reading(**values):
    data = make_reading(1, "2026-06-01T12:00:00Z", **values)
    data["ts"] = datetime.fromisoformat(data["ts"].replace("Z", "+00:00"))
    return Reading(**data)


def test_normal_reading_scores_high_and_ok():
    result = happiness_index(reading(), [])
    assert result["index"] >= 4.5
    assert result["status"] == "ok"
    assert all(0 <= score <= 1 for score in result["components"].values())


@pytest.mark.parametrize(
    ("changes", "component"),
    [
        ({"temp_in": 38}, "temp_in"),
        ({"co2_ppm": 12000}, "co2_ppm"),
        ({"tilt_deg": 16}, "tilt"),
        ({"sound_freq_hz": 450}, "sound"),
    ],
)
def test_critical_measurement_has_zero_component(changes, component):
    result = happiness_index(reading(**changes), [])
    assert result["components"][component] == 0
    assert result["status"] == "critical"


def test_rapid_weight_drop_is_critical():
    previous = reading(weight_kg=48)
    latest = reading(weight_kg=46.9)
    latest.ts = datetime(2026, 6, 1, 12, 30, tzinfo=timezone.utc)
    result = happiness_index(latest, [previous])
    assert result["components"]["weight_trend"] == 0
    assert result["status"] == "critical"


@pytest.mark.parametrize(
    ("changes", "component", "expected"),
    [
        ({"temp_in": 30}, "temp_in", 0),
        ({"temp_in": 31.5}, "temp_in", 0.5),
        ({"humidity": 40}, "humidity", 0),
        ({"humidity": 45}, "humidity", 0.5),
        ({"co2_ppm": 9000}, "co2_ppm", 0.5),
        ({"tilt_deg": 10}, "tilt", 0.5),
    ],
)
def test_threshold_boundaries_and_interpolation(changes, component, expected):
    result = happiness_index(reading(**changes), [])
    assert result["components"][component] == expected


def test_empty_history_has_neutral_weight_trend():
    assert happiness_index(reading(), [])["components"]["weight_trend"] == 1


def test_open_lid_is_half_score_and_not_critical_by_itself():
    result = happiness_index(reading(lid_open=True), [])
    assert result["components"]["lid"] == 0.5
    assert result["status"] == "ok"


def test_summary_returns_latest_and_components(client, hive):
    client.post(
        "/api/readings",
        json={"readings": [make_reading(hive["id"], "2026-06-01T12:00:00Z")]},
    )
    response = client.get(f"/api/hives/{hive['id']}/summary")
    assert response.status_code == 200
    body = response.json()
    assert body["hive_id"] == hive["id"]
    assert body["latest"]["weight_kg"] == 48
    assert body["index"] >= 4.5
    assert body["status"] == "ok"


def test_summary_returns_404_for_missing_hive_or_readings(client, hive):
    assert client.get("/api/hives/98765/summary").status_code == 404
    assert client.get(f"/api/hives/{hive['id']}/summary").status_code == 404


def at(minutes: int, **values):
    item = reading(**values)
    item.ts = datetime(2026, 6, 1, 12, 0, tzinfo=timezone.utc) + timedelta(minutes=minutes)
    return item


def test_gradual_drop_within_hour_is_critical():
    history = [at(0, weight_kg=48.0), at(20, weight_kg=47.6), at(40, weight_kg=47.2)]
    result = happiness_index(at(55, weight_kg=46.8), history)
    assert result["components"]["weight_trend"] == 0
    assert result["status"] == "critical"


def test_slow_daily_drop_is_not_alarming():
    history = [at(-60 * h, weight_kg=48.0 + 0.1 * h) for h in range(24, 0, -1)]
    assert happiness_index(at(0, weight_kg=48.0), history)["components"]["weight_trend"] == 1


def test_moderate_hourly_drop_scores_partially():
    result = happiness_index(at(60, weight_kg=47.25), [at(0, weight_kg=48.0)])
    assert result["components"]["weight_trend"] == 0.5


def test_loud_stress_noise_zeroes_sound():
    result = happiness_index(reading(sound_db=66), [])
    assert result["components"]["sound"] == 0
    assert result["status"] == "critical"


def test_component_below_half_gives_warn():
    result = happiness_index(reading(temp_in=31), [])
    assert 0 < result["components"]["temp_in"] < 0.5
    assert result["index"] >= 4
    assert result["status"] == "warn"


def test_summary_uses_history_for_weight_trend(client, hive):
    readings = [
        make_reading(hive["id"], "2026-06-01T11:00:00Z", weight_kg=48.0),
        make_reading(hive["id"], "2026-06-01T11:30:00Z", weight_kg=47.4),
        make_reading(hive["id"], "2026-06-01T11:50:00Z", weight_kg=46.8),
    ]
    client.post("/api/readings", json={"readings": readings})
    body = client.get(f"/api/hives/{hive['id']}/summary").json()
    assert body["components"]["weight_trend"] == 0
    assert body["status"] == "critical"
