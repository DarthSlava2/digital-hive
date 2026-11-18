"""Rule-based hive alerts derived from the latest reading and recent history."""

from ..models import Reading
from .happiness import _max_hourly_drop


def evaluate(latest: Reading, history: list[Reading]) -> list[dict[str, str]]:
    alerts: list[dict[str, str]] = []

    def add(kind: str, severity: str, message: str) -> None:
        alerts.append({"kind": kind, "severity": severity, "message": message})

    if latest.temp_in < 30 or latest.temp_in > 37:
        add("overheat", "critical", f"Критическая температура в гнезде: {latest.temp_in:g} °C.")
    elif latest.temp_in < 33 or latest.temp_in > 36:
        add("overheat", "warn", f"Температура в гнезде вне нормы: {latest.temp_in:g} °C.")

    if latest.humidity < 40 or latest.humidity > 80:
        add("humidity", "critical", f"Критическая влажность: {latest.humidity:g} %.")
    elif latest.humidity < 50 or latest.humidity > 70:
        add("humidity", "warn", f"Влажность вне нормы: {latest.humidity:g} %.")

    if latest.co2_ppm > 10000:
        add("co2", "critical", f"Критический уровень CO₂: {latest.co2_ppm:g} ppm.")
    elif latest.co2_ppm > 8000:
        add("co2", "warn", f"Повышенный уровень CO₂: {latest.co2_ppm:g} ppm.")

    if 400 <= latest.sound_freq_hz <= 500:
        add("swarm", "critical", f"Доминанта звука {latest.sound_freq_hz:g} Гц может указывать на роение.")
    if latest.sound_db > 65:
        add("stress", "critical", f"Критически высокий уровень шума: {latest.sound_db:g} дБ.")
    elif latest.sound_db > 55:
        add("stress", "warn", f"Повышенный уровень шума: {latest.sound_db:g} дБ.")

    if latest.lid_open:
        add("lid_open", "critical", "Крышка улья открыта.")

    if latest.tilt_deg > 15:
        add("fall", "critical", f"Критический наклон улья: {latest.tilt_deg:g}°.")
    elif latest.tilt_deg >= 5:
        add("fall", "warn", f"Наклон улья выше нормы: {latest.tilt_deg:g}°.")

    drop = _max_hourly_drop([*history, latest])
    if drop > 1:
        add("weight_drop", "critical", f"Вес улья снизился на {drop:.1f} кг за час или меньше.")
    elif drop > 0.5:
        add("weight_drop", "warn", f"Вес улья быстро снижается: {drop:.1f} кг за час или меньше.")

    return alerts
