"""Rule-based alerts for a hive reading and its recent history."""

from ..models import Reading
from .happiness import _max_hourly_drop


def evaluate(latest: Reading, history: list[Reading]) -> list[dict[str, str]]:
    alerts: list[dict[str, str]] = []

    def add(kind: str, severity: str, message: str) -> None:
        alerts.append({"kind": kind, "severity": severity, "message": message})

    if latest.temp_in < 33:
        severity = "critical" if latest.temp_in < 30 else "warn"
        add("overheat", severity, f"Температура в гнезде ниже нормы: {latest.temp_in:g} °C.")
    elif latest.temp_in > 36:
        severity = "critical" if latest.temp_in > 37 else "warn"
        add("overheat", severity, f"Температура в гнезде выше нормы: {latest.temp_in:g} °C.")

    if latest.humidity < 50:
        severity = "critical" if latest.humidity < 40 else "warn"
        add("humidity", severity, f"Влажность ниже нормы: {latest.humidity:g} %.")
    elif latest.humidity > 70:
        severity = "critical" if latest.humidity > 80 else "warn"
        add("humidity", severity, f"Влажность выше нормы: {latest.humidity:g} %.")

    if latest.co2_ppm > 8000:
        severity = "critical" if latest.co2_ppm > 10000 else "warn"
        add("co2", severity, f"Повышенная концентрация CO₂: {latest.co2_ppm:g} ppm.")

    if 400 <= latest.sound_freq_hz <= 500:
        add("swarm", "critical", f"Признаки роения: доминанта звука {latest.sound_freq_hz:g} Гц.")
    elif not 150 <= latest.sound_freq_hz <= 300:
        add("swarm", "warn", f"Доминанта звука вне нормы: {latest.sound_freq_hz:g} Гц.")

    if latest.sound_db > 65:
        add("stress", "critical", f"Высокий уровень шума, возможен стресс пчёл: {latest.sound_db:g} дБ.")
    elif latest.sound_db > 55:
        add("stress", "warn", f"Уровень шума выше нормы: {latest.sound_db:g} дБ.")

    if latest.lid_open:
        add("lid_open", "warn", "Крышка улья открыта.")

    if latest.tilt_deg >= 5:
        severity = "critical" if latest.tilt_deg > 15 else "warn"
        add("fall", severity, f"Наклон улья превышает норму: {latest.tilt_deg:g}°.")

    drop = _max_hourly_drop([*history, latest])
    if drop > 0.5:
        severity = "critical" if drop > 1 else "warn"
        add("weight_drop", severity, f"Вес улья снизился на {drop:.2f} кг за последний час.")

    return alerts
