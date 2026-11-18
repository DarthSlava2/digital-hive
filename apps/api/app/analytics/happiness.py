from ..models import Reading

# Temperature and humidity are core welfare signals; acute gas/sound and weight
# trends matter next, with tilt and lid as less continuous secondary signals.
WEIGHTS = {"temp_in": 0.20, "humidity": 0.15, "co2_ppm": 0.15, "weight_trend": 0.15, "sound": 0.15, "tilt": 0.10, "lid": 0.10}


def _range_score(value: float, good_low: float, good_high: float, alert_low: float, alert_high: float) -> float:
    if good_low <= value <= good_high:
        return 1.0
    if value < good_low:
        return max(0.0, min(1.0, (value - alert_low) / (good_low - alert_low)))
    return max(0.0, min(1.0, (alert_high - value) / (alert_high - good_high)))


def happiness_index(latest: Reading, history: list[Reading]) -> dict:
    temp = _range_score(latest.temp_in, 33, 36, 30, 37)
    humidity = _range_score(latest.humidity, 50, 70, 40, 80)
    co2 = 1.0 if latest.co2_ppm <= 8000 else max(0.0, min(1.0, (10000 - latest.co2_ppm) / 2000))

    rows = sorted([*history, latest], key=lambda reading: reading.ts)
    weight_trend = 1.0
    if len(rows) >= 2:
        elapsed = (rows[-1].ts - rows[0].ts).total_seconds()
        drop = rows[0].weight_kg - latest.weight_kg
        if 0 < elapsed <= 3600 and drop > 1:
            weight_trend = 0.0
        elif drop > 0:
            weight_trend = max(0.0, min(1.0, 1 - drop / 2))

    # Swarm-band dominance is a hard signal; outside the normal band, apply a
    # moderate penalty, and let extreme loudness reach zero at 75 dB.
    sound = 0.0 if 400 <= latest.sound_freq_hz <= 500 else (1.0 if 150 <= latest.sound_freq_hz <= 300 else 0.5)
    if latest.sound_db > 65:
        sound = min(sound, max(0.0, (75 - latest.sound_db) / 10))
    tilt = 1.0 if latest.tilt_deg < 5 else max(0.0, min(1.0, (15 - latest.tilt_deg) / 10))

    components = {
        "temp_in": temp,
        "humidity": humidity,
        "co2_ppm": co2,
        "weight_trend": weight_trend,
        "sound": sound,
        "tilt": tilt,
        "lid": 0.5 if latest.lid_open else 1.0,
    }
    index = round(sum(components[key] * WEIGHTS[key] for key in WEIGHTS) * 5, 1)
    if any(score == 0 for score in components.values()) or index < 2.5:
        status = "critical"
    elif index < 4 or any(score < 0.5 for score in components.values()):
        status = "warn"
    else:
        status = "ok"
    return {"index": index, "components": components, "status": status}
