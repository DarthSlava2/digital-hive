"""OpenAI-compatible, information-only advice for alerts."""

import json
import os
from collections.abc import Callable
from typing import Any

import httpx
from pydantic import BaseModel, ConfigDict, ValidationError

from .models import Alert

LLM_TIMEOUT_SECONDS = 10.0


class LLMConfigurationError(Exception):
    pass


class LLMProviderError(Exception):
    pass


class AdviceResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    advice: str


Transport = Callable[[str, dict[str, str], dict[str, Any], float], dict[str, Any]]


def _config() -> tuple[str, str, str]:
    key = os.getenv("LLM_API_KEY")
    base_url = os.getenv("LLM_BASE_URL")
    model = os.getenv("LLM_MODEL")
    if not key or not base_url or not model:
        raise LLMConfigurationError("LLM provider is not configured")
    return key, base_url.rstrip("/"), model


def _request_json(
    url: str, headers: dict[str, str], payload: dict[str, Any], timeout: float
) -> dict[str, Any]:
    try:
        response = httpx.post(url, headers=headers, json=payload, timeout=timeout)
        response.raise_for_status()
        data = response.json()
    except (httpx.HTTPError, ValueError) as exc:
        raise LLMProviderError("LLM provider is unavailable") from exc
    if not isinstance(data, dict):
        raise LLMProviderError("LLM provider returned an invalid response")
    return data


def generate_advice(alert: Alert, transport: Transport | None = None) -> str:
    api_key, base_url, model = _config()
    payload = {
        "model": model,
        "temperature": 0.2,
        "response_format": {"type": "json_object"},
        "messages": [
            {
                "role": "system",
                "content": (
                    "Ты информационный помощник пчеловода. Дай краткий практический совет "
                    "по тревоге. Не выполняй и не предлагай автоматических действий, "
                    "которые система должна выполнить сама. Верни строго JSON-объект "
                    "только с непустым строковым полем advice."
                ),
            },
            {
                "role": "user",
                "content": json.dumps(
                    {
                        "kind": alert.kind,
                        "severity": alert.severity,
                        "message": alert.message,
                        "hive_id": alert.hive_id,
                        "timestamp": alert.ts.isoformat(),
                    },
                    ensure_ascii=False,
                ),
            },
        ],
    }
    headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}
    data = (transport or _request_json)(
        f"{base_url}/chat/completions", headers, payload, LLM_TIMEOUT_SECONDS
    )
    try:
        content = data["choices"][0]["message"]["content"]
        parsed = json.loads(content) if isinstance(content, str) else content
        advice = AdviceResponse.model_validate(parsed).advice.strip()
        if not advice:
            raise ValueError("advice must not be empty")
        return advice
    except (KeyError, IndexError, TypeError, json.JSONDecodeError, ValidationError, ValueError) as exc:
        raise LLMProviderError("LLM provider returned invalid advice JSON") from exc
