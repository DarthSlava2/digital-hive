from datetime import datetime, timezone

import pytest
from sqlmodel import SQLModel

from app.analytics.happiness import happiness_index
from app.models import Reading
from conftest import make_reading


def reading(ts="2026-06-01T10:00:00Z", **overrides):
    return Reading.model_validate(make_reading(1, ts, **overrides))


def test_hive_summary_happy_and_components(client, hive):
    rs = [
        make_reading(hive["id"], "2026-06-01T09:00:00Z", weight_kg=48.5),
        make_reading(hive["id"], "2026-06-01T10:00:00Z", weight_kg=48.0),
    ]
    client.post("/api/readings", json={"readings": rs})
    result = client.get(f"/api/hives/{hive['id']}/summary")
    assert result.status_code == 200
    data = result.json()
    assert data["hive_id"] == hive["id"] and data["index"] == 4.6
    assert data["status"] == "ok"
    assert data["components"] == {
        "temp_in": 1.0, "humidity": 1.0, "co2_ppm": 1.0,
        "weight_trend": 0.5, "sound": 1.0, "tilt": 1.0, "lid": 1.0,
    }
    assert data["latest"]["weight_kg"] == 48.0


def test_hive_summary_empty_and_critical(client, hive):
    assert client.get(f"/api/hives/{hive['id']}/summary").status_code == 404
    client.post("/api/readings", json={"readings": [make_reading(hive["id"], "2026-06-01T10:00:00Z", temp_in=38)]})
    assert client.get(f"/api/hives/{hive['id']}/summary").json()["status"] == "critical"


@pytest.mark.parametrize(("field", "value", "expected"), [
    ("temp_in", 33, 1), ("temp_in", 31.5, 0.5), ("temp_in", 30, 0),
    ("temp_in", 37, 0), ("humidity", 45, 0.5),
    ("humidity", 35, 0), ("co2_ppm", 8000, 1),
    ("co2_ppm", 9000, 0.5), ("co2_ppm", 10000, 0),
])
def test_component_thresholds(field, value, expected):
    result = happiness_index(reading(**{field: value}), [])
    assert result["components"][field] == expected


@pytest.mark.parametrize(("overrides", "status"), [
    ({}, "ok"), ({"temp_in": 31.5}, "ok"), ({"temp_in": 31.49}, "warn"),
    ({"lid_open": True}, "critical"), ({"tilt_deg": 16}, "critical"),
])
def test_status_thresholds(overrides, status):
    assert happiness_index(reading(**overrides), [])["status"] == status


def test_weight_score_uses_earliest_prior_reading_even_if_unsorted():
    latest = reading(weight_kg=48)
    newest_prior = reading("2026-06-01T09:30:00Z", weight_kg=48.2)
    oldest_prior = reading("2026-06-01T08:00:00Z", weight_kg=49)
    score = happiness_index(latest, [newest_prior, oldest_prior])
    assert score["components"]["weight_trend"] == 0.5


def test_naive_and_aware_timestamps_are_compared_as_utc():
    latest = reading()
    prior = reading("2026-06-01T09:00:00Z", weight_kg=48.5)
    prior.ts = datetime(2026, 6, 1, 9, tzinfo=timezone.utc).replace(tzinfo=None)
    assert happiness_index(latest, [prior])["components"]["weight_trend"] == 0.5


def test_happiness_components_stay_in_range():
    result = happiness_index(reading(temp_in=-500, humidity=500, co2_ppm=999999, tilt_deg=999), [])
    assert all(0 <= value <= 1 for value in result["components"].values())
    assert 0 <= result["index"] <= 5
