import time
from threading import Lock
from typing import Callable

import httpx

OPEN_METEO_URL = "https://api.open-meteo.com/v1/forecast"
TIMEOUT_SECONDS = 5.0
CACHE_SECONDS = 600
MAX_CACHE_ENTRIES = 128


class WeatherProviderError(Exception):
    pass


_cache: dict[tuple[float, float], tuple[float, dict]] = {}
_cache_lock = Lock()


def _request_json(url: str, params: dict, timeout: float) -> dict:
    with httpx.Client(timeout=timeout) as client:
        response = client.get(url, params=params)
        response.raise_for_status()
        return response.json()


def get_weather(lat: float, lon: float, request_json: Callable | None = None) -> dict:
    key = (round(lat, 4), round(lon, 4))
    now = time.monotonic()
    with _cache_lock:
        cached = _cache.get(key)
        if cached and cached[0] > now:
            return cached[1]
        stale = cached

    try:
        data = (request_json or _request_json)(OPEN_METEO_URL, {
            "latitude": lat,
            "longitude": lon,
            "current": "temperature_2m,relative_humidity_2m,apparent_temperature,is_day,precipitation,weather_code,wind_speed_10m,wind_direction_10m,surface_pressure",
            "daily": "weather_code,temperature_2m_max,temperature_2m_min,precipitation_probability_max",
            "forecast_days": 10,
            "timezone": "auto",
        }, TIMEOUT_SECONDS)
        result = _normalize_response(data)
    except WeatherProviderError:
        if stale:
            return {**stale[1], "stale": True}
        with _cache_lock:
            _cache.pop(key, None)
        raise
    except Exception as exc:
        if stale:
            return {**stale[1], "stale": True}
        with _cache_lock:
            _cache.pop(key, None)
        raise WeatherProviderError("Weather provider is unavailable") from exc

    with _cache_lock:
        if len(_cache) >= MAX_CACHE_ENTRIES:
            _cache.pop(next(iter(_cache)))
        _cache[key] = (time.monotonic() + CACHE_SECONDS, result)
    return result


def _normalize_response(data: dict) -> dict:
    try:
        current = data["current"]
        daily = data["daily"]
        times = daily["time"]
        fields = ("weather_code", "temperature_2m_max", "temperature_2m_min", "precipitation_probability_max")
        if not times or any(len(daily[name]) != len(times) for name in fields):
            raise ValueError
        if len(times) < 10:
            raise ValueError
        current_fields = ("temperature_2m", "relative_humidity_2m", "apparent_temperature", "is_day", "precipitation", "weather_code", "wind_speed_10m", "wind_direction_10m")
        if any(name not in current for name in current_fields):
            raise ValueError
        pressure = current.get("surface_pressure")
        if pressure is None:
            raise ValueError
        return {
            "current": {"time": current["time"], **{name: current[name] for name in current_fields}, "pressure_hpa": pressure, "pressure_mmhg": round(pressure * 0.750061683, 1)},
            "daily": [{"date": times[i], **{name: daily[name][i] for name in fields}} for i in range(len(times))],
            "timezone": data.get("timezone", "UTC"),
        }
    except (KeyError, TypeError, ValueError, IndexError) as exc:
        raise WeatherProviderError("Weather provider returned invalid data") from exc
