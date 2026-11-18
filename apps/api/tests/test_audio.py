import numpy as np
import pytest

from app.analytics.audio import analyze_audio


def tone(frequency_hz: float, sample_rate_hz: int = 4000, size: int = 4000) -> list[float]:
    times = np.arange(size) / sample_rate_hz
    return np.sin(2 * np.pi * frequency_hz * times).tolist()


def test_detects_dominant_normal_tone():
    result = analyze_audio(tone(250), 4000)

    assert result["dominant_frequency_hz"] == pytest.approx(250)
    assert result["swarm_detected"] is False


def test_detects_swarm_band_tone():
    result = analyze_audio(tone(450), 4000)

    assert result["dominant_frequency_hz"] == pytest.approx(450)
    assert result["swarm_detected"] is True


def test_silence_has_no_dominant_frequency():
    assert analyze_audio([0.0] * 128, 4000) == {
        "dominant_frequency_hz": None,
        "swarm_detected": False,
    }


@pytest.mark.parametrize("samples", [[], [1.0, float("nan")], [1.0, float("inf")], [[0.0, 1.0]]])
def test_rejects_empty_or_invalid_samples(samples):
    with pytest.raises(ValueError):
        analyze_audio(samples, 4000)


@pytest.mark.parametrize("sample_rate", [0, -1, float("nan"), float("inf"), "bad"])
def test_rejects_invalid_sample_rate(sample_rate):
    with pytest.raises(ValueError):
        analyze_audio([0.0, 1.0], sample_rate)
