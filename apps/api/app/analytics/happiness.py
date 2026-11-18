"""Индекс счастья пчёл (0–5) — этап 2.1. Нормы — таблица в AGENTS.md.

Контракт:
    happiness_index(latest: Reading, history: list[Reading]) -> dict
        {"index": float 0..5 (1 знак), "components": {metric: float 0..1}, "status": "ok"|"warn"|"critical"}
    history — показания за последние 24 ч по возрастанию ts (может быть пустым).
    components: temp_in, humidity, co2_ppm, weight_trend, sound, tilt, lid.
"""

from datetime import datetime, timezone

from ..models import Reading


def _utc(dt: datetime) -> datetime:
    return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt.astimezone(timezone.utc)


def happiness_index(latest: Reading, history: list[Reading]) -> dict:
    """Score current conditions and recent weight trend on a 0..5 scale.

    Each component is bounded to [0, 1]. Conditions inside the stated normal
    band score 1; scores fall linearly toward zero at the alarm boundary (and
    remain zero beyond it).
    """
    def band(value: float, low: float, high: float, alarm_low: float, alarm_high: float) -> float:
        if value < low:
            return max(0.0, min(1.0, (value - alarm_low) / (low - alarm_low)))
        if value > high:
            return max(0.0, min(1.0, (alarm_high - value) / (alarm_high - high)))
        return 1.0

    temp = band(latest.temp_in, 33, 36, 30, 37)
    humidity = band(latest.humidity, 50, 70, 40, 80)
    co2 = 1.0 if latest.co2_ppm <= 8000 else max(0.0, min(1.0, (10000 - latest.co2_ppm) / 2000))

    # Compare with the oldest available sample. The summary endpoint supplies
    # the 24-hour window in chronological order; normalizing here also makes
    # direct callers safe when history arrives out of order.
    candidates = [r for r in history if _utc(r.ts) < _utc(latest.ts)]
    weight_score = 1.0
    if candidates:
        prior = min(candidates, key=lambda r: _utc(r.ts))
        elapsed_hours = (_utc(latest.ts) - _utc(prior.ts)).total_seconds() / 3600
        if elapsed_hours > 0:
            drop_per_hour = (prior.weight_kg - latest.weight_kg) / elapsed_hours
            weight_score = max(0.0, min(1.0, 1.0 - max(0.0, drop_per_hour)))

    # Normal acoustic activity is 150–300 Hz and 40–55 dB. Swarm tones and
    # loud activity reduce this component independently.
    sound_freq = band(latest.sound_freq_hz, 150, 300, 100, 500)
    sound_level = band(latest.sound_db, 40, 55, 30, 65)
    sound = min(sound_freq, sound_level)
    if 400 <= latest.sound_freq_hz <= 500:
        sound = min(sound, 0.25)

    tilt = 1.0 if latest.tilt_deg <= 5 else max(0.0, min(1.0, (15 - latest.tilt_deg) / 10))
    lid = 0.0 if latest.lid_open else 1.0
    components = {
        "temp_in": round(temp, 3), "humidity": round(humidity, 3),
        "co2_ppm": round(co2, 3), "weight_trend": round(weight_score, 3),
        "sound": round(sound, 3), "tilt": round(tilt, 3), "lid": round(lid, 3),
    }
    index = round(sum(components.values()) / len(components) * 5, 1)

    critical = (latest.temp_in < 30 or latest.temp_in > 37 or latest.humidity < 40 or latest.humidity > 80
                or latest.co2_ppm > 10000 or latest.tilt_deg > 15 or latest.sound_db > 65
                or 400 <= latest.sound_freq_hz <= 500 or latest.lid_open)
    status = "critical" if critical else "warn" if any(v < 0.5 for v in components.values()) else "ok"
    return {"index": index, "components": components, "status": status}
