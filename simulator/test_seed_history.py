from datetime import datetime, timezone

import pytest

from simulator.seed_history import generate_history, seed_history, timestamps
from simulator.simulator import HiveRef


def hives():
    return [HiveRef(i, 1, i, scenario) for i, scenario in enumerate(
        ("swarm", "overheat", "co2", "lid_open", "fall"), 1)]


def test_grid_range_and_count():
    end = datetime(2026, 1, 3, tzinfo=timezone.utc)
    grid = timestamps(end, 2, 360)
    assert len(grid) == 9
    assert grid[0].isoformat() == "2026-01-01T00:00:00+00:00"
    assert grid[-1] == end


def test_grid_rejects_step_that_does_not_reach_end_cleanly():
    with pytest.raises(ValueError, match="divisor"):
        timestamps(datetime(2026, 1, 3, tzinfo=timezone.utc), 2, 100)


def test_generation_is_deterministic_and_scenarios_trigger_signals():
    kwargs = dict(days=2, step_minutes=360, end=datetime(2026, 1, 3, tzinfo=timezone.utc))
    first = generate_history(hives(), 7, **kwargs)
    assert first == generate_history(hives(), 7, **kwargs)
    assert len(first) == 45
    assert first[0]["sound_freq_hz"] >= 400
    assert first[1]["temp_in"] > 37
    assert first[2]["co2_ppm"] > 10000
    assert first[3]["lid_open"] is True
    assert first[4]["tilt_deg"] > 15


class FakeClient:
    def __init__(self, existing=()):
        self.existing = list(existing)
        self.posts = []

    def get(self, path):
        hive_id = int(path.split("/hives/")[1].split("/")[0])
        return [item for item in self.existing if item["hive_id"] == hive_id]

    def post(self, path, body):
        self.posts.append(body["readings"])
        return {"accepted": len(body["readings"])}


def test_existing_hive_timestamp_pairs_are_skipped():
    readings = generate_history(hives(), 3, days=1, step_minutes=720,
                                end=datetime(2026, 1, 2, tzinfo=timezone.utc))
    client = FakeClient(readings[:5])
    result = seed_history(client, hives(), readings)
    assert result == {"generated": 15, "skipped": 5, "sent": 10}
    assert sum(map(len, client.posts)) == 10
