def test_create_list_and_complete_task(client, hive):
    created = client.post("/api/tasks", json={
        "hive_id": hive["id"], "title": "Осмотреть рамки", "due_at": "2026-06-02T09:30:00+03:00",
        "assignee": "Анна",
    })
    assert created.status_code == 201
    task = created.json()
    assert task["title"] == "Осмотреть рамки" and task["done"] is False
    assert task["due_at"] == "2026-06-02T06:30:00Z"

    assert client.get("/api/tasks", params={"hive_id": hive["id"], "from": "2026-06-02T00:00:00Z", "to": "2026-06-03T00:00:00Z"}).json() == [task]
    assert client.get("/api/tasks", params={"hive_id": hive["id"], "from": "2026-06-03T00:00:00Z"}).json() == []

    completed = client.post(f"/api/tasks/{task['id']}/complete")
    assert completed.status_code == 200 and completed.json()["done"] is True


def test_task_validates_hive_and_title(client):
    assert client.post("/api/tasks", json={"hive_id": 999, "title": "Осмотр", "due_at": "2026-06-02T09:30:00Z"}).status_code == 404
    assert client.post("/api/tasks", json={"hive_id": 1, "title": "", "due_at": "2026-06-02T09:30:00Z"}).status_code == 422


def test_complete_missing_task(client):
    assert client.post("/api/tasks/999/complete").status_code == 404
