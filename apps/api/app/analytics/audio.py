"""Frequency analysis for short audio sample windows."""

from collections.abc import Iterable
from math import isfinite

import numpy as np


SWARM_FREQUENCY_MIN_HZ = 400.0
SWARM_FREQUENCY_MAX_HZ = 500.0


def analyze_audio(samples: Iterable[float], sample_rate_hz: float) -> dict[str, float | bool | None]:
    """Return the dominant non-DC frequency and whether it is in the swarm band."""
    try:
        sample_rate = float(sample_rate_hz)
    except (TypeError, ValueError) as exc:
        raise ValueError("sample_rate_hz must be a finite positive number") from exc
    if not isfinite(sample_rate) or sample_rate <= 0:
        raise ValueError("sample_rate_hz must be a finite positive number")

    try:
        signal = np.asarray(list(samples), dtype=np.float64)
    except (TypeError, ValueError) as exc:
        raise ValueError("samples must be a non-empty one-dimensional sequence of finite numbers") from exc
    if signal.ndim != 1 or signal.size == 0 or not np.isfinite(signal).all():
        raise ValueError("samples must be a non-empty one-dimensional sequence of finite numbers")

    signal = signal - signal.mean()
    windowed = signal * np.hanning(signal.size)
    spectrum = np.abs(np.fft.rfft(windowed))
    if spectrum.size <= 1 or not np.any(spectrum[1:] > np.finfo(np.float64).eps):
        return {"dominant_frequency_hz": None, "swarm_detected": False}

    peak_index = int(np.argmax(spectrum[1:]) + 1)
    frequency = peak_index * sample_rate / signal.size
    return {
        "dominant_frequency_hz": float(frequency),
        "swarm_detected": SWARM_FREQUENCY_MIN_HZ <= frequency <= SWARM_FREQUENCY_MAX_HZ,
    }
