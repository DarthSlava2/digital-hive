from datetime import date, datetime, timedelta, timezone
from io import BytesIO

from PIL import Image

from sqlmodel import Session, select

from app import db
from app.models import Apiary, BusinessEntry, Hive, Task, User, Worker, WorkShift
from conftest import make_reading


def test_worker_login_dashboard_and_task_isolation(client, hive, monkeypatch, tmp_path):
    from app import main

    monkeypatch.setattr(main, "UPLOAD_DIR", tmp_path)
    client.headers.pop("Authorization", None)
    monkeypatch.setattr("app.main.send_verification_code", lambda *_: (_ for _ in ()).throw(AssertionError("email must not be used")))
    worker_response = client.post("/api/worker-portal/register", json={
        "full_name": "Иван Пчелов", "login": "ivan", "password": "StrongHive!2026",
    })
    assert worker_response.status_code == 201
    invite_code = worker_response.json()["invite_code"]
    connected = client.post("/api/workers/connect", headers=client.auth_headers, json={
        "invite_code": invite_code, "apiary_id": hive["apiary_id"], "position": "Пчеловод", "salary_per_shift": 2500,
    })
    assert connected.status_code == 200
    worker = connected.json()
    assert worker["login"] == "ivan"

    task_response = client.post("/api/workers/tasks", headers=client.auth_headers, json={
        "worker_id": worker["id"], "hive_id": hive["id"], "title": "Осмотреть улей",
        "description": "Проверить крышку", "due_at": (datetime.now(timezone.utc) + timedelta(hours=4)).isoformat(),
    })
    assert task_response.status_code == 201
    headers = {"Authorization": f"Bearer {worker_response.json()['access_token']}"}
    subscription = {"endpoint": "https://push.example/subscription/worker-1", "keys": {"p256dh": "public-key", "auth": "auth-key"}}
    assert client.post("/api/push/subscriptions", headers=headers, json=subscription).status_code == 201
    assert client.post("/api/push/subscriptions", headers=headers, json=subscription).status_code == 201
    assert client.get("/api/push/public-key").status_code == 200
    notifications = client.get("/api/notifications", headers=headers)
    assert notifications.status_code == 200
    assert notifications.json()["unread_count"] == 1
    assert notifications.json()["items"][0]["kind"] == "task"
    notification_id = notifications.json()["items"][0]["id"]
    assert client.patch(f"/api/notifications/{notification_id}", headers=headers, json={"read": True}).json()["read_at"]
    login = client.post("/api/auth/worker", json={"login": "IVAN", "password": "StrongHive!2026"})
    assert login.status_code == 200
    assert login.json()["user"]["role"] == "worker"
    token = login.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}
    dashboard = client.get("/api/worker/dashboard", headers=headers)
    assert dashboard.status_code == 200
    assert [item["id"] for item in dashboard.json()["tasks"]] == [task_response.json()["id"]]
    task_id = task_response.json()["id"]
    assert client.post(f"/api/workers/tasks/{task_id}/complete-with-photo", headers=headers,
                       files={"file": ("report.jpg", b"not an image", "image/jpeg")}).status_code == 415
    assert client.post(f"/api/workers/tasks/{task_id}/complete-with-photo", headers=headers,
                       files={"file": ("report.png", b"x" * (8 * 1024 * 1024 + 1), "image/png")}).status_code == 413
    image = BytesIO()
    Image.new("RGB", (1800, 1200), "#ff4f12").save(image, format="PNG")
    completed = client.post(f"/api/workers/tasks/{task_id}/complete-with-photo", headers=headers,
                            files={"file": ("report.png", image.getvalue(), "image/png")})
    assert completed.status_code == 200
    assert completed.json()["done"] is True
    assert completed.json()["photo_report_url"].endswith(".jpg")
    report_path = tmp_path / completed.json()["photo_report_url"].rsplit("/", 1)[-1]
    with Image.open(report_path) as report:
        assert report.format == "JPEG"
        assert report.width <= 1280 and report.height <= 1280
    assert client.get("/api/tasks", headers=client.auth_headers).json()[0]["photo_report_url"] == completed.json()["photo_report_url"]
    assert client.post("/api/workers/tasks/9999/complete-with-photo", headers=headers,
                       files={"file": ("report.png", b"not an image", "image/png")}).status_code == 404
    assert client.post(f"/api/workers/tasks/{task_response.json()['id']}/complete-with-photo", headers=client.auth_headers,
                       files={"file": ("report.png", b"not an image", "image/png")}).status_code == 404
    assert client.post("/api/workers/tasks/9999/complete-with-photo", headers=headers,
                       files={"file": ("report.gif", b"GIF89a", "image/gif")}).status_code == 404
    duplicate_image = BytesIO()
    Image.new("RGB", (8, 8), "#ffffff").save(duplicate_image, format="JPEG")
    assert client.post(f"/api/workers/tasks/{task_id}/complete-with-photo", headers=headers,
                       files={"file": ("report.jpg", duplicate_image.getvalue(), "image/jpeg")}).status_code == 409
    assert client.post("/api/work-shifts", headers=headers, json={
        "worker_id": worker["id"], "apiary_id": hive["apiary_id"],
        "worked_at": datetime.now(timezone.utc).isoformat(), "amount": 1000,
    }).status_code == 403
    assert client.get("/api/tasks", headers=headers).json()[0]["worker_id"] == worker["id"]
    profile = client.get("/api/worker-portal/me", headers=headers)
    assert profile.status_code == 200 and profile.json()["connected"] is True
    updated_profile = client.patch("/api/worker-portal/me", headers=headers, json={
        "full_name": "Иван Новый", "login": "ivan_new", "avatar_url": "/static/uploads/worker.png",
    })
    assert updated_profile.status_code == 200
    assert updated_profile.json()["avatar_url"] == "/static/uploads/worker.png"
    assert client.post("/api/auth/worker", json={"login": "ivan_new", "password": "StrongHive!2026"}).status_code == 200

    outsider = client.patch("/api/workers/tasks/9999", headers=headers, json={"status": "done"})
    assert outsider.status_code == 404
    other_apiary = client.post("/api/apiaries", headers=client.auth_headers, json={
        "name": "Чужая точка", "region": "Уфа", "lat": 54.7, "lon": 55.9,
    }).json()
    assert client.get(f"/api/apiaries/{other_apiary['id']}/hives", headers=headers).status_code == 404


def test_business_summary_combines_manual_entries_sensor_estimate_and_payroll(client, hive):
    headers = client.auth_headers
    apiary_id = hive["apiary_id"]
    registration = client.post("/api/worker-portal/register", json={
        "full_name": "Мария Работница", "login": "maria", "password": "StrongHive!2026",
    }).json()
    worker = client.post("/api/workers/connect", headers=headers, json={
        "invite_code": registration["invite_code"], "apiary_id": apiary_id, "position": "Помощник", "salary_per_shift": 1800,
    }).json()
    now = datetime.now(timezone.utc)
    client.post("/api/readings", json={"readings": [
        make_reading(hive["id"], (now - timedelta(hours=3)).isoformat(), weight_kg=42),
        make_reading(hive["id"], (now - timedelta(hours=2)).isoformat(), weight_kg=43.5),
    ]})
    entry = client.post("/api/business/entries", headers=headers, json={
        "apiary_id": apiary_id, "kind": "income", "category": "Продажа мёда",
        "amount": 10000, "quantity_kg": None, "note": "Партия №1", "occurred_at": now.isoformat(),
    })
    assert entry.status_code == 201
    expense = client.post("/api/business/entries", headers=headers, json={
        "apiary_id": apiary_id, "kind": "expense", "category": "Корм",
        "amount": 1500, "quantity_kg": None, "note": "", "occurred_at": now.isoformat(),
    })
    assert expense.status_code == 201
    shift = client.post("/api/work-shifts", headers=headers, json={
        "worker_id": worker["id"], "apiary_id": apiary_id, "started_at": now.isoformat(),
        "amount": 0, "note": "Дневная смена",
    })
    assert shift.status_code == 201
    closed = client.patch(f"/api/work-shifts/{shift.json()['id']}", headers=headers, json={"status": "closed", "amount": 1800})
    assert closed.status_code == 200
    payout = client.post("/api/worker-payments", headers=headers, json={"shift_id": shift.json()["id"], "note": "Выплата за смену"})
    assert payout.status_code == 201
    assert payout.json()["amount"] == 1800
    assert client.post("/api/worker-payments", headers=headers, json={"shift_id": shift.json()["id"], "note": "Дубликат"}).status_code == 409
    marked_paid = client.patch(f"/api/worker-payments/{payout.json()['id']}", headers=headers, json={"status": "paid"})
    assert marked_paid.status_code == 200
    assert marked_paid.json()["status"] == "paid"
    assert client.patch(f"/api/work-shifts/{shift.json()['id']}", headers=headers, json={"status": "closed"}).status_code == 409
    params = {"apiary_id": apiary_id, "from": (now - timedelta(days=1)).isoformat(), "to": (now + timedelta(days=1)).isoformat()}
    summary = client.get("/api/business/summary", headers=headers, params=params)
    assert summary.status_code == 200
    result = summary.json()
    assert result["income_rub"] == 10000
    assert result["expense_rub"] == 1500
    assert result["payroll_rub"] == 1800
    assert result["profit_rub"] == 6700
    assert result["estimated_honey_kg"] == 1.5


def test_multiple_whole_apiary_rentals_and_bad_dates(client, hive):
    apiary_id = hive["apiary_id"]
    base = {"apiary_id": apiary_id, "provider": "Хозяйство", "address": "Участок 4", "start_date": "2026-06-01", "end_date": "2026-09-01", "price_rub": 25000, "status": "active", "note": ""}
    first = client.post("/api/apiary-rentals", headers=client.auth_headers, json=base | {"title": "Летняя пасека"})
    second = client.post("/api/apiary-rentals", headers=client.auth_headers, json=base | {"title": "Соседняя пасека", "price_rub": 30000})
    assert first.status_code == second.status_code == 201
    assert len(client.get("/api/apiary-rentals", headers=client.auth_headers).json()) == 2
    assert client.post("/api/apiary-rentals", headers=client.auth_headers, json=base | {"title": "Bad", "start_date": "2026-10-01"}).status_code == 422
