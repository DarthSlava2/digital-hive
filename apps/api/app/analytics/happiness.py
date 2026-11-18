"""Индекс счастья пчёл (0–5) — этап 2.1. Нормы — таблица в AGENTS.md.

Контракт:
    happiness_index(latest: Reading, history: list[Reading]) -> dict
        {"index": float 0..5 (1 знак), "components": {metric: float 0..1}, "status": "ok"|"warn"|"critical"}
    history — показания за последние 24 ч по возрастанию ts (может быть пустым).
    components: temp_in, humidity, co2_ppm, weight_trend, sound, tilt, lid.
"""

from ..models import Reading

# Environment, gas, weight, sound, and tilt carry distinct risks; lid state
# is deliberately lower-weighted because an open lid is not critical alone.
WEIGHTS = {
    "temp_in": 0.20,
    "humidity": 0.15,
    "co2_ppm": 0.15,
    "weight_trend": 0.15,
    "sound": 0.15,
    "tilt": 0.15,
    "lid": 0.05,
}


def _clamp(value: float) -> float:
    return max(0.0, min(1.0, value))


def _range_score(value: float, normal_low: float, normal_high: float, alert_low: float, alert_high: float) -> float:
    if normal_low <= value <= normal_high:
        return 1.0
    if value < normal_low:
        return 0.0 if value <= alert_low else _clamp((value - alert_low) / (normal_low - alert_low))
    return 0.0 if value >= alert_high else _clamp((alert_high - value) / (alert_high - normal_high))


def _max_hourly_drop(readings: list[Reading]) -> float:
    """Наибольшее падение веса (кг) внутри любого окна длиной ≤1 ч.

    Ловит и резкий скачок между соседними точками, и постепенное падение
    из нескольких мелких шагов. Падение до 0.5 кг/ч — норма (лётная активность),
    далее линейно до 0 при 1 кг/ч (роение/кража).
    """
    points = sorted(readings, key=lambda reading: reading.ts)
    worst = 0.0
    start = 0
    for i, current in enumerate(points):
        while (current.ts - points[start].ts).total_seconds() > 3600:
            start += 1
        peak = max(p.weight_kg for p in points[start : i + 1])
        worst = max(worst, peak - current.weight_kg)
    return worst


def happiness_index(latest: Reading, history: list[Reading]) -> dict:
    temp_score = _range_score(latest.temp_in, 33, 36, 30, 37)
    humidity_score = _range_score(latest.humidity, 50, 70, 40, 80)
    co2_score = 1.0 if latest.co2_ppm <= 8000 else _clamp((10000 - latest.co2_ppm) / 2000)

    weight_score = _clamp((1.0 - _max_hourly_drop([*history, latest])) / 0.5)

    if 400 <= latest.sound_freq_hz <= 500 or latest.sound_db > 65:
        sound_score = 0.0
    else:
        freq_score = _range_score(latest.sound_freq_hz, 150, 300, 0, 500)
        db_score = 1.0 if latest.sound_db <= 55 else _clamp((65 - latest.sound_db) / 10)
        sound_score = min(freq_score, db_score)

    tilt_score = 1.0 if latest.tilt_deg < 5 else _clamp((15 - latest.tilt_deg) / 10)
    components = {
        "temp_in": round(temp_score, 3),
        "humidity": round(humidity_score, 3),
        "co2_ppm": round(co2_score, 3),
        "weight_trend": round(weight_score, 3),
        "sound": round(sound_score, 3),
        "tilt": round(tilt_score, 3),
        "lid": 0.5 if latest.lid_open else 1.0,
    }
    index = round(sum(components[key] * weight for key, weight in WEIGHTS.items()) * 5, 1)
    if 0 in components.values() or index < 2.5:
        status = "critical"
    elif index < 4 or any(score < 0.5 for score in components.values()):
        status = "warn"
    else:
        status = "ok"
    return {"index": index, "components": components, "status": status}
