import json

import pytest

from app import llm


def _context_transport(content):
    def request(url, headers, payload, timeout):
        assert url == "https://llm.example/v1/chat/completions"
        assert headers["Authorization"] == "Bearer test-key"
        assert payload["response_format"] == {"type": "json_object"}
        user_data = json.loads(payload["messages"][1]["content"])
        assert user_data["question"] == "Check hive?"
        assert user_data["context"]["latest_reading"]["temp_in"] == 38
        assert user_data["context"]["active_alerts"][0]["kind"] == "overheat"
        assert user_data["context"]["recent_journal"][0]["text"] == "Inspection"
        return {"choices": [{"message": {"content": content}}]}

    return request


def test_assistant_endpoint_uses_hive_context_without_side_effects(client, hive, monkeypatch):
    for name, value in {
        "LLM_API_KEY": "test-key",
        "LLM_BASE_URL": "https://llm.example/v1",
        "LLM_MODEL": "test-model",
    }.items():
        monkeypatch.setenv(name, value)
    client.post("/api/readings", json={"readings": [{
        "hive_id": hive["id"], "ts": "2026-06-01T12:00:00Z", "temp_in": 38,
        "temp_out": 15, "humidity": 60, "co2_ppm": 4000, "weight_kg": 48,
        "sound_db": 47, "sound_freq_hz": 240, "tilt_deg": 1, "lid_open": False,
    }]})
    assert client.post("/api/journal", json={
        "hive_id": hive["id"], "kind": "inspection", "text": "Inspection",
    }).status_code == 201
    monkeypatch.setattr(
        llm, "_request_json",
        _context_transport(json.dumps({"answer": "Check ventilation."})),
    )

    response = client.post(f"/api/hives/{hive['id']}/assistant", json={"question": "Check hive?"})

    assert response.status_code == 200
    assert response.json()["answer"] == "Check ventilation."
    assert response.json()["disclaimer"]
    assert len(client.get(f"/api/journal?hive_id={hive['id']}").json()) == 1


def test_assistant_validates_question_and_hive(client, hive):
    assert client.post(f"/api/hives/{hive['id']}/assistant", json={"question": "  "}).status_code == 422
    assert client.post("/api/hives/99999/assistant", json={"question": "Question"}).status_code == 404


def test_assistant_rejects_invalid_provider_json(monkeypatch, hive):
    monkeypatch.setenv("LLM_API_KEY", "test-key")
    monkeypatch.setenv("LLM_BASE_URL", "https://llm.example/v1")
    monkeypatch.setenv("LLM_MODEL", "test-model")
    transport = lambda *args: {"choices": [{"message": {"content": '{"answer":"ok","command":"change"}'}}]}
    with pytest.raises(llm.LLMProviderError, match="invalid assistant JSON"):
        llm.answer_beekeeping_question("Question", llm.Hive.model_validate(hive), None, [], [], transport)


def test_assistant_requires_environment_configuration(monkeypatch, hive):
    for name in ("LLM_API_KEY", "LLM_BASE_URL", "LLM_MODEL"):
        monkeypatch.delenv(name, raising=False)
    with pytest.raises(llm.LLMConfigurationError):
        llm.answer_beekeeping_question("Question", llm.Hive.model_validate(hive), None, [], [])
