from datetime import datetime, timezone

from simulator.simulator import SCENARIOS, SensorSimulator, demo_hives, generate_payload


def test_demo_structure_has_three_apiaries_and_fifteen_hives_each():
    hives = demo_hives()
    assert len(hives) == 45
    assert {hive.apiary_id for hive in hives} == {1, 2, 3}
    assert all(sum(h.apiary_id == apiary_id for h in hives) == 15 for apiary_id in (1, 2, 3))


def test_seed_makes_payload_reproducible():
    timestamp = datetime(2026, 1, 1, tzinfo=timezone.utc)
    assert generate_payload(demo_hives(), 12, timestamp) == generate_payload(demo_hives(), 12, timestamp)


def test_each_scenario_hits_the_expected_signal():
    readings = SensorSimulator(demo_hives(), 1).generate_readings(datetime.now(timezone.utc))
    by_scenario = dict(zip(SCENARIOS, readings[:5]))
    assert 400 <= by_scenario["swarm"]["sound_freq_hz"] <= 500
    assert by_scenario["overheat"]["temp_in"] > 37
    assert by_scenario["co2"]["co2_ppm"] > 10000
    assert by_scenario["lid_open"]["lid_open"] is True
    assert by_scenario["fall"]["tilt_deg"] > 15


def test_payload_matches_reading_contract():
    payload = generate_payload(demo_hives(), 3)
    required = {"hive_id", "ts", "temp_in", "temp_out", "humidity", "co2_ppm", "weight_kg", "sound_db", "sound_freq_hz", "tilt_deg", "lid_open"}
    assert set(payload) == {"readings"}
    assert len(payload["readings"]) == 45
    assert set(payload["readings"][0]) == required
