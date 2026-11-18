def test_create_and_filter_journal(client, hive):
    response = client.post("/api/journal", json={
        "hive_id": hive["id"], "kind": "feeding", "text": "Добавлено 500 г сиропа",
        "data": {"amount_g": 500}, "author": "Ирина", "ts": "2026-06-01T10:00:00Z",
    })
    assert response.status_code == 201
    entry = response.json()
    assert entry["data"] == {"amount_g": 500}
    assert entry["author"] == "Ирина"
    assert client.get("/api/journal", params={"hive_id": hive["id"], "from": "2026-06-01T00:00:00Z", "to": "2026-06-02T00:00:00Z"}).json() == [entry]
    assert client.get("/api/journal", params={"from": "2026-06-02T00:00:00Z"}).json() == []


def test_journal_validation(client):
    assert client.post("/api/journal", json={"hive_id": 999, "kind": "note", "text": "Осмотр"}).status_code == 404
    assert client.post("/api/journal", json={"hive_id": 1, "kind": "unknown", "text": "Текст"}).status_code == 422
    assert client.post("/api/journal", json={"hive_id": 1, "kind": "note", "text": ""}).status_code == 422
