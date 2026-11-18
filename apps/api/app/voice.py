"""Voice transcription with lazily initialized faster-whisper."""

import os
from functools import lru_cache
from pathlib import Path


class STTConfigurationError(Exception):
    pass


class STTProviderError(Exception):
    pass


@lru_cache(maxsize=1)
def _model(model_name: str, device: str, compute_type: str):
    try:
        from faster_whisper import WhisperModel

        return WhisperModel(model_name, device=device, compute_type=compute_type)
    except Exception as exc:
        raise STTProviderError("Speech recognition model is unavailable") from exc


def transcribe_audio(path: Path) -> str:
    model_name = os.getenv("STT_MODEL", "small")
    language = os.getenv("STT_LANGUAGE", "ru")
    device = os.getenv("STT_DEVICE", "cpu")
    compute_type = os.getenv("STT_COMPUTE_TYPE", "int8")
    if (not model_name or len(model_name) > 100 or any(c in model_name for c in "\\/:")
            or not language or len(language) > 20 or not language.isascii()
            or device not in {"cpu", "cuda"} or compute_type not in {"int8", "int8_float16", "float16", "float32"}):
        raise STTConfigurationError("Speech recognition configuration is invalid")
    try:
        segments, _ = _model(model_name, device, compute_type).transcribe(str(path), language=language)
        transcript = " ".join(segment.text.strip() for segment in segments).strip()
    except STTProviderError:
        raise
    except Exception as exc:
        raise STTProviderError("Speech recognition failed") from exc
    if not transcript:
        raise STTProviderError("Speech recognition returned empty transcription")
    return transcript
