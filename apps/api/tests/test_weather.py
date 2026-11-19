import pytest

from app import weather


@pytest.fixture(autouse=True)
def clear_weather_cache():
    weather._cache.clear()


def provider_data():
    return {
        "timezone": "Europe/Moscow",
        "current": {"time": "2026-06-01T12:00", "temperature_2m": 21.4, "relative_humidity_2m": 58,
                    "apparent_temperature": 20.8, "is_day": 1, "precipitation": 0, "weather_code": 1,
                    "wind_speed_10m": 12.3, "wind_direction_10m": 180, "surface_pressure": 1000},
        "daily": {"time": [f"2026-06-{day:02}" for day in range(1, 11)], "weather_code": [1] * 10,
                  "temperature_2m_max": [24.0] * 10, "temperature_2m_min": [12.0] * 10,
                  "precipitation_probability_max": [10] * 10},
    }


def test_weather_uses_open_meteo_and_caches_result(monkeypatch):
    calls = []

    def request(url, params, timeout):
        calls.append((url, params, timeout))
        return provider_data()

    monkeypatch.setattr(weather, "_request_json", request)
    first = weather.get_weather(54.7, 55.9)
    second = weather.get_weather(54.70001, 55.90001)

    assert first == second
    assert len(calls) == 1
    assert calls[0][0] == weather.OPEN_METEO_URL
    assert calls[0][1]["forecast_days"] == 10
    assert "surface_pressure" in calls[0][1]["current"]
    assert calls[0][2] == 5
    assert first["current"]["temperature_2m"] == 21.4
    assert first["daily"][1]["precipitation_probability_max"] == 10
    assert first["current"]["pressure_hpa"] == 1000
    assert first["current"]["pressure_mmhg"] == 750.1


@pytest.mark.parametrize("failure", [TimeoutError(), OSError("offline")])
def test_weather_provider_errors_are_normalized(failure):
    with pytest.raises(weather.WeatherProviderError, match="unavailable"):
        weather.get_weather(54.7, 55.9, lambda *args: (_ for _ in ()).throw(failure))


def test_weather_uses_stale_cache_when_provider_is_offline():
    weather._cache[(54.7,55.9)] = (0, {"daily": [], "current": {}, "timezone": "UTC"})
    result = weather.get_weather(54.7,55.9,lambda *args: (_ for _ in ()).throw(OSError("offline")))
    assert result["stale"] is True


def test_weather_rejects_invalid_provider_payload():
    with pytest.raises(weather.WeatherProviderError, match="invalid data"):
        weather.get_weather(54.7, 55.9, lambda *args: {})


def test_weather_endpoint_uses_apiary_coordinates(client, hive, monkeypatch):
    calls = []

    def fake_weather(lat, lon):
        calls.append((lat, lon))
        return {"current": provider_data()["current"], "daily": [], "timezone": "Europe/Moscow"}

    monkeypatch.setattr("app.main.get_weather", fake_weather)
    response = client.get(f"/api/apiaries/{hive['apiary_id']}/weather")

    assert response.status_code == 200
    assert response.json()["coordinates"] == {"lat": 54.7, "lon": 55.9}
    assert calls == [(54.7, 55.9)]


def test_weather_endpoint_reports_unknown_apiary(client):
    assert client.get("/api/apiaries/999/weather").status_code == 404


@pytest.mark.parametrize("lat,lon", [(91, 0), (0, 181), (-91, 0), (0, -181)])
def test_apiary_creation_rejects_invalid_coordinates(client, lat, lon):
    response = client.post("/api/apiaries", json={"name": "Некорректная", "region": "Россия", "lat": lat, "lon": lon})

    assert response.status_code == 422


def test_weather_endpoint_maps_provider_failure_to_502(client, hive, monkeypatch):
    monkeypatch.setattr("app.main.get_weather", lambda *args: (_ for _ in ()).throw(weather.WeatherProviderError("Weather provider is unavailable")))

    response = client.get(f"/api/apiaries/{hive['apiary_id']}/weather")

    assert response.status_code == 502
    assert response.json()["detail"] == "Weather provider is unavailable"
