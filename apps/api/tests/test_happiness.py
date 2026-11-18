from conftest import make_reading


def test_summary_happy_and_not_found(client, hive):
    missing = client.get(f"/api/hives/{hive['id']}/summary")
    assert missing.status_code == 404
    client.post("/api/readings", json={"readings": [make_reading(hive["id"], "2026-06-01T10:00:00Z")]})
    response = client.get(f"/api/hives/{hive['id']}/summary")
    assert response.status_code == 200
    data = response.json()
    assert data["hive_id"] == hive["id"] and data["status"] == "ok"
    assert data["index"] == 4.3
    assert set(data["components"]) == {"temp_in", "humidity", "co2_ppm", "weight_trend", "sound", "tilt", "lid"}
    assert data["latest"]["weight_kg"] == 48.0


def test_summary_flags_critical_measurements(client, hive):
    client.post("/api/readings", json={"readings": [make_reading(hive["id"], "2026-06-01T10:00:00Z", temp_in=38, co2_ppm=11000)]})
    data = client.get(f"/api/hives/{hive['id']}/summary").json()
    assert data["status"] == "critical"
    assert data["components"]["temp_in"] == 0
    assert data["components"]["co2_ppm"] == 0
