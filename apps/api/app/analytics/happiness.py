"""Индекс счастья пчёл (0–5) — этап 2.1. Нормы — таблица в AGENTS.md.

Контракт:
    happiness_index(latest: Reading, history: list[Reading]) -> dict
        {"index": float 0..5 (1 знак), "components": {metric: float 0..1}, "status": "ok"|"warn"|"critical"}
    history — показания за последние 24 ч по возрастанию ts (может быть пустым).
    components: temp_in, humidity, co2_ppm, weight_trend, sound, tilt, lid.
"""

from datetime import timedelta

from ..models import Reading

COMPONENTS = ("temp_in", "humidity", "co2_ppm", "weight_trend", "sound", "tilt", "lid")


def _clamp(value: float) -> float:
    return max(0.0, min(1.0, value))


def _weight_score(latest: Reading, history: list[Reading]) -> float:
    cutoff = latest.ts - timedelta(hours=24)
    candidates = [r for r in history if r.ts <= cutoff]
    if not candidates:
        return 0.5
    baseline = max(candidates, key=lambda r: r.ts)
    change = latest.weight_kg - baseline.weight_kg
    # Stable or increasing weight is healthy; a loss of 1 kg or more is zero.
    return _clamp(1.0 + change)


def happiness_index(latest: Reading, history: list[Reading]) -> dict:
    temp = latest.temp_in
    temp_score = _clamp((temp - 30) / 3) if temp < 33 else _clamp((37 - temp) / 3) if temp > 36 else 1.0
    humidity = latest.humidity
    humidity_score = _clamp((humidity - 40) / 10) if humidity < 50 else _clamp((80 - humidity) / 10) if humidity > 70 else 1.0
    co2_score = _clamp(1 - latest.co2_ppm / 10000)
    weight_score = _weight_score(latest, history)
    freq_score = _clamp(1 - max(150 - latest.sound_freq_hz, latest.sound_freq_hz - 300, 0) / 200)
    db_score = _clamp(1 - max(40 - latest.sound_db, latest.sound_db - 55, 0) / 25)
    sound_score = (freq_score + db_score) / 2
    tilt_score = _clamp(1 - latest.tilt_deg / 15)
    lid_score = 0.0 if latest.lid_open else 1.0
    components = {
        "temp_in": temp_score, "humidity": humidity_score, "co2_ppm": co2_score,
        "weight_trend": weight_score, "sound": sound_score, "tilt": tilt_score, "lid": lid_score,
    }
    index = round(sum(components.values()) / len(components) * 5, 1)
    critical = temp < 30 or temp > 37 or humidity < 40 or humidity > 80 or latest.co2_ppm > 10000 or latest.tilt_deg > 15 or latest.sound_db > 65 or (latest.sound_freq_hz >= 400 and latest.sound_freq_hz <= 500)
    warn = temp < 33 or temp > 36 or humidity < 50 or humidity > 70 or latest.co2_ppm >= 8000 or latest.tilt_deg >= 5 or latest.sound_db > 55 or not 150 <= latest.sound_freq_hz <= 300 or latest.lid_open or weight_score < 0.5
    status = "critical" if critical else "warn" if warn else "ok"
    return {"index": index, "components": components, "status": status}
