import json

from app import llm


def _configure_llm(monkeypatch):
    monkeypatch.setenv("LLM_API_KEY", "test-key")
    monkeypatch.setenv("LLM_BASE_URL", "https://llm.example/v1")
    monkeypatch.setenv("LLM_MODEL", "test-model")


def test_voice_rejects_unsupported_audio(client, hive):
    response = client.post("/api/voice", data={"hive_id": hive["id"]}, files={"audio": ("note.txt", b"audio", "text/plain")})
    assert response.status_code == 415


def test_voice_rejects_oversized_audio(client, hive, monkeypatch):
    monkeypatch.setattr("app.main.VOICE_MAX_AUDIO_BYTES", 4)
    response = client.post("/api/voice", data={"hive_id": hive["id"]}, files={"audio": ("note.wav", b"12345", "audio/wav")})
    assert response.status_code == 413


def test_voice_rejects_unknown_hive(client):
    response = client.post("/api/voice", data={"hive_id": 999}, files={"audio": ("note.wav", b"audio", "audio/wav")})
    assert response.status_code == 404


def test_voice_missing_llm_configuration(client, hive, monkeypatch):
    monkeypatch.setattr("app.main.transcribe_audio", lambda path: "осмотр улья")
    for name in ("LLM_API_KEY", "LLM_BASE_URL", "LLM_MODEL"):
        monkeypatch.delenv(name, raising=False)
    response = client.post("/api/voice", data={"hive_id": hive["id"]}, files={"audio": ("note.wav", b"audio", "audio/wav")})
    assert response.status_code == 503
    assert client.get("/api/journal").json() == []


def test_voice_rejects_invalid_llm_json(client, hive, monkeypatch):
    _configure_llm(monkeypatch)
    monkeypatch.setattr("app.main.transcribe_audio", lambda path: "осмотр улья")
    monkeypatch.setattr(llm, "_request_json", lambda *args: {"choices": [{"message": {"content": '{"kind":"delete","text":"x","data":{}}'}}]})
    response = client.post("/api/voice", data={"hive_id": hive["id"]}, files={"audio": ("note.wav", b"audio", "audio/wav")})
    assert response.status_code == 502
    assert client.get("/api/journal").json() == []


def test_voice_transcribes_and_persists_validated_journal(client, hive, monkeypatch):
    _configure_llm(monkeypatch)
    seen = {}

    def transcribe(path):
        seen["exists_during_stt"] = path.exists()
        return "Провел осмотр, расплода достаточно"

    def request(url, headers, payload, timeout):
        assert payload["response_format"] == {"type": "json_object"}
        assert json.loads(payload["messages"][1]["content"]) == {"transcript": "Провел осмотр, расплода достаточно"}
        return {"choices": [{"message": {"content": json.dumps({
            "kind": "inspection", "text": "Осмотр: расплода достаточно", "data": {"brood": "достаточно"},
        })}}]}

    monkeypatch.setattr("app.main.transcribe_audio", transcribe)
    monkeypatch.setattr(llm, "_request_json", request)
    response = client.post("/api/voice", data={"hive_id": hive["id"]}, files={"audio": ("note.wav", b"audio", "audio/wav")})

    assert response.status_code == 201
    assert response.json()["kind"] == "inspection"
    assert response.json()["data"] == {"brood": "достаточно"}
    assert response.json()["author"] == "voice"
    assert seen["exists_during_stt"]
    assert client.get("/api/journal", params={"hive_id": hive["id"]}).json()[0]["id"] == response.json()["id"]
