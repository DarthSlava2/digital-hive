import json

import pytest

from app import llm
from app.models import Alert


def _alert() -> Alert:
    return Alert(hive_id=7, kind="overheat", severity="critical", message="Слишком жарко")


def _transport(content):
    def request(url, headers, payload, timeout):
        assert url == "https://llm.example/v1/chat/completions"
        assert headers["Authorization"] == "Bearer test-key"
        assert payload["response_format"] == {"type": "json_object"}
        assert timeout == 10.0
        return {"choices": [{"message": {"content": content}}]}

    return request


def test_generate_advice_uses_mocked_transport(monkeypatch):
    monkeypatch.setenv("LLM_API_KEY", "test-key")
    monkeypatch.setenv("LLM_BASE_URL", "https://llm.example/v1")
    monkeypatch.setenv("LLM_MODEL", "test-model")

    result = llm.generate_advice(_alert(), _transport(json.dumps({"advice": "Проверьте вентиляцию."})))

    assert result == "Проверьте вентиляцию."


def test_generate_advice_rejects_extra_json_fields(monkeypatch):
    monkeypatch.setenv("LLM_API_KEY", "test-key")
    monkeypatch.setenv("LLM_BASE_URL", "https://llm.example/v1")
    monkeypatch.setenv("LLM_MODEL", "test-model")

    with pytest.raises(llm.LLMProviderError, match="invalid advice JSON"):
        llm.generate_advice(_alert(), _transport(json.dumps({"advice": "ok", "action": "open"})))


def test_generate_advice_requires_all_environment_variables(monkeypatch):
    monkeypatch.delenv("LLM_API_KEY", raising=False)
    monkeypatch.delenv("LLM_BASE_URL", raising=False)
    monkeypatch.delenv("LLM_MODEL", raising=False)

    with pytest.raises(llm.LLMConfigurationError):
        llm.generate_advice(_alert(), _transport(json.dumps({"advice": "ok"})))


def test_advice_endpoint_persists_advice(client, hive, monkeypatch):
    monkeypatch.setenv("LLM_API_KEY", "test-key")
    monkeypatch.setenv("LLM_BASE_URL", "https://llm.example/v1")
    monkeypatch.setenv("LLM_MODEL", "test-model")
    client.post(
        "/api/readings",
        json={"readings": [{
            "hive_id": hive["id"], "ts": "2026-06-01T12:00:00Z", "temp_in": 38,
            "temp_out": 15, "humidity": 60, "co2_ppm": 4000, "weight_kg": 48,
            "sound_db": 47, "sound_freq_hz": 240, "tilt_deg": 1, "lid_open": False,
        }]},
    )
    alert_id = client.get("/api/alerts").json()[0]["id"]

    monkeypatch.setattr(
        llm,
        "_request_json",
        _transport(json.dumps({"advice": "Проверьте вентиляцию."})),
    )
    response = client.post(f"/api/alerts/{alert_id}/advice")

    assert response.status_code == 200
    assert response.json()["advice"] == "Проверьте вентиляцию."


def test_advice_endpoint_reports_missing_configuration(client, hive, monkeypatch):
    monkeypatch.delenv("LLM_API_KEY", raising=False)
    monkeypatch.delenv("LLM_BASE_URL", raising=False)
    monkeypatch.delenv("LLM_MODEL", raising=False)
    alert = Alert(hive_id=hive["id"], kind="overheat", severity="warn", message="Жарко")
    from app.db import engine
    from sqlmodel import Session

    with Session(engine) as session:
        session.add(alert)
        session.commit()
        session.refresh(alert)
        alert_id = alert.id

    response = client.post(f"/api/alerts/{alert_id}/advice")

    assert response.status_code == 503
    assert response.json()["detail"] == "LLM provider is not configured"


def test_advice_endpoint_reports_invalid_provider_json(client, hive, monkeypatch):
    for name, value in {
        "LLM_API_KEY": "test-key",
        "LLM_BASE_URL": "https://llm.example/v1",
        "LLM_MODEL": "test-model",
    }.items():
        monkeypatch.setenv(name, value)
    alert = Alert(hive_id=hive["id"], kind="overheat", severity="warn", message="Жарко")
    from app.db import engine
    from sqlmodel import Session

    with Session(engine) as session:
        session.add(alert)
        session.commit()
        session.refresh(alert)
        alert_id = alert.id
    monkeypatch.setattr(llm, "_request_json", _transport("not-json"))

    response = client.post(f"/api/alerts/{alert_id}/advice")

    assert response.status_code == 502
    assert response.json()["detail"] == "LLM provider returned invalid advice JSON"


def test_advice_endpoint_reports_unavailable_provider(client, hive, monkeypatch):
    for name, value in {
        "LLM_API_KEY": "fixture-value",
        "LLM_BASE_URL": "https://llm.example/v1",
        "LLM_MODEL": "test-model",
    }.items():
        monkeypatch.setenv(name, value)
    alert = Alert(hive_id=hive["id"], kind="overheat", severity="warn", message="Жарко")
    from app.db import engine
    from sqlmodel import Session

    with Session(engine) as session:
        session.add(alert)
        session.commit()
        session.refresh(alert)
        alert_id = alert.id
    monkeypatch.setattr(llm, "_request_json", lambda *args: (_ for _ in ()).throw(
        llm.LLMProviderError("LLM provider is unavailable")
    ))

    response = client.post(f"/api/alerts/{alert_id}/advice")

    assert response.status_code == 502
    assert response.json()["detail"] == "LLM provider is unavailable"
