"""Индекс счастья пчёл (0–5) — этап 2.1. Нормы — таблица в AGENTS.md.

Контракт:
    happiness_index(latest: Reading, history: list[Reading]) -> dict
        {"index": float 0..5 (1 знак), "components": {metric: float 0..1}, "status": "ok"|"warn"|"critical"}
    history — показания за последние 24 ч по возрастанию ts (может быть пустым).
    components: temp_in, humidity, co2_ppm, weight_trend, sound, tilt, lid.
"""

from ..models import Reading


def happiness_index(latest: Reading, history: list[Reading]) -> dict:
    raise NotImplementedError
