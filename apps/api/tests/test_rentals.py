from sqlmodel import Session
from sqlalchemy import inspect

from app import db
from app.models import RentalEmailOrder
from sqlmodel import SQLModel, create_engine


def create_listing(client, hive):
    headers = getattr(client, "auth_headers", {})
    return client.post("/api/rentals/listings", headers=headers, json={
        "apiary_id": hive["apiary_id"], "hive_id": hive["id"],
        "title": "Hive for rent", "description": "Test apiary", "price_rub": 2500,
    })


def approve_listing(client, listing):
    headers = {"X-Moderator-Token": "test-secret"}
    path = f"/api/rentals/listings/{listing['id']}"
    assert client.post(f"{path}/submit", headers=headers).status_code == 200
    assert client.post(f"{path}/moderate", headers=headers, json={"status": "approved"}).status_code == 200
    return path


def test_listing_lifecycle_and_public_visibility(client, hive, monkeypatch):
    monkeypatch.setenv("RENTAL_MODERATOR_TOKEN", "test-secret")
    created = create_listing(client, hive)
    assert created.status_code == 201
    listing = created.json()
    assert listing["status"] == "draft"
    assert client.get("/api/rentals/listings").json() == []
    assert client.get("/api/rentals/listings", params={"status": "draft"}).status_code == 403
    headers = {"X-Moderator-Token": "test-secret"}
    assert client.get("/api/rentals/listings", params={"status": "draft"}, headers=headers).json()[0]["id"] == listing["id"]
    url = f"/api/rentals/listings/{listing['id']}"
    assert client.post(f"{url}/moderate", json={"status": "approved"}, headers=headers).status_code == 409
    assert client.post(f"{url}/submit").status_code == 403
    assert client.post(f"{url}/submit", headers=headers).json()["status"] == "pending"
    assert client.post(f"{url}/submit", headers=headers).status_code == 409
    assert client.post(f"{url}/moderate", json={"status": "approved"}, headers=headers).json()["status"] == "approved"
    assert client.post(f"{url}/moderate", json={"status": "rejected"}, headers=headers).status_code == 409


def test_listing_validates_apiary_hive_relationship_and_content(client, hive):
    payload = {"apiary_id": hive["apiary_id"], "hive_id": hive["id"], "title": "T", "price_rub": 100}
    headers = client.auth_headers
    assert client.post("/api/rentals/listings", headers=headers, json=payload | {"apiary_id": 999}).status_code == 404
    other = client.post("/api/apiaries", json={"name": "Other", "region": "Region", "lat": 0, "lon": 0}).json()
    assert client.post("/api/rentals/listings", headers=headers, json=payload | {"apiary_id": other["id"]}).status_code == 422
    assert client.post("/api/rentals/listings", headers=headers, json=payload | {"title": "  "}).status_code == 422
    assert client.post("/api/rentals/listings", headers=headers, json=payload | {"price_rub": -1}).status_code == 422


def test_listing_not_found_and_moderator_unconfigured(client):
    assert client.post("/api/rentals/listings/999/submit").status_code == 403
    assert client.post("/api/rentals/listings/999/submit", headers={"X-Moderator-Token": "x"}).status_code == 403
    assert client.post("/api/rentals/listings/999/moderate", json={"status": "approved"}, headers={"X-Moderator-Token": "x"}).status_code == 403


def test_email_order_is_new_and_sends_code(client, hive, monkeypatch):
    monkeypatch.setenv("RENTAL_MODERATOR_TOKEN", "test-secret")
    sent = []
    monkeypatch.setattr("app.main.send_verification_code", lambda email, code: sent.append((email, code)))
    listing = create_listing(client, hive).json()
    path = approve_listing(client, listing)
    response = client.post(f"{path}/orders", json={
        "renter_name": "  Renter  ", "label_text": "My apiary", "renter_email": "Renter@example.com",
    })
    assert response.status_code == 201
    result = response.json()
    assert result["status"] == "new" and result["listing_id"] == listing["id"]
    assert "renter_name" not in result and "renter_email" not in result
    assert sent[0][0] == "renter@example.com" and len(sent[0][1]) == 6
    with Session(db.engine) as session:
        order = session.get(RentalEmailOrder, result["id"])
        assert order.renter_name == "Renter"
        assert order.email_verified_at is None
        assert order.verification_code_hash != sent[0][1]
        assert order.status == "new"
    assert client.post(f"{path}/orders", json={"renter_name": "R", "renter_email": "bad"}).status_code == 422
    assert client.post(f"{path}/orders", json={"renter_name": "  ", "renter_email": "a@b.com"}).status_code == 422


def test_email_verification_and_private_order_lists(client, hive, monkeypatch):
    monkeypatch.setenv("RENTAL_MODERATOR_TOKEN", "test-secret")
    sent = []
    monkeypatch.setattr("app.main.send_verification_code", lambda email, code: sent.append((email, code)))
    listing = create_listing(client, hive).json()
    path = approve_listing(client, listing)
    for email in ("one@example.com", "two@example.com"):
        assert client.post(f"{path}/orders", json={"renter_name": "Renter", "renter_email": email}).status_code == 201
    assert client.get("/api/rentals/orders").status_code == 401
    assert client.post("/api/rentals/email/request-code", json={"email": "unknown@example.com"}).status_code == 404
    invalid = client.post("/api/rentals/email/verify", json={"email": "one@example.com", "code": "000000"})
    assert invalid.status_code == 400
    one = client.post("/api/rentals/email/verify", json={"email": "one@example.com", "code": sent[0][1]})
    two = client.post("/api/rentals/email/verify", json={"email": "two@example.com", "code": sent[1][1]})
    assert one.status_code == two.status_code == 200
    mine = client.get("/api/rentals/orders", headers={"Authorization": f"Bearer {one.json()['access_token']}"})
    theirs = client.get("/api/rentals/orders", headers={"Authorization": f"Bearer {two.json()['access_token']}"})
    assert mine.status_code == theirs.status_code == 200
    assert len(mine.json()) == len(theirs.json()) == 1
    assert mine.json()[0]["id"] != theirs.json()[0]["id"]
    assert mine.json()[0]["listing"]["hive_id"] == hive["id"]
    assert mine.json()[0]["listing"]["apiary_id"] == hive["apiary_id"]
    assert client.get("/api/rentals/orders", headers={"Authorization": "Bearer invalid"}).status_code == 401


def test_email_code_attempt_limit(client, hive, monkeypatch):
    sent = []
    monkeypatch.setattr("app.main.send_verification_code", lambda email, code: sent.append(code))
    # Codes cannot be requested for arbitrary addresses without an existing order.
    assert client.post("/api/rentals/email/request-code", json={"email": "user@example.com"}).status_code == 404
    monkeypatch.setenv("RENTAL_MODERATOR_TOKEN", "test-secret")
    listing = create_listing(client, hive).json()
    path = approve_listing(client, listing)
    assert client.post(f"{path}/orders", json={"renter_name": "Renter", "renter_email": "user@example.com"}).status_code == 201
    sent.clear()
    assert client.post("/api/rentals/email/request-code", json={"email": "user@example.com"}).status_code == 202
    for _ in range(5):
        assert client.post("/api/rentals/email/verify", json={"email": "user@example.com", "code": "000000"}).status_code == 400
    assert client.post("/api/rentals/email/verify", json={"email": "user@example.com", "code": sent[0]}).status_code == 400


def test_create_all_preserves_legacy_rental_order_table():
    engine = create_engine("sqlite://")
    with engine.begin() as connection:
        connection.exec_driver_sql(
            "CREATE TABLE rentalorder (id INTEGER PRIMARY KEY, listing_id INTEGER NOT NULL, "
            "renter_name VARCHAR NOT NULL, label_text VARCHAR NOT NULL, status VARCHAR NOT NULL, created_at DATETIME NOT NULL)"
        )
        connection.exec_driver_sql(
            "INSERT INTO rentalorder (id, listing_id, renter_name, label_text, status, created_at) "
            "VALUES (1, 7, 'Legacy', '', 'new', '2026-01-01 00:00:00')"
        )
    SQLModel.metadata.create_all(engine)
    with engine.connect() as connection:
        columns = {column["name"] for column in inspect(connection).get_columns("rentalorder")}
        row = connection.exec_driver_sql("SELECT renter_name, status FROM rentalorder WHERE id = 1").one()
    assert columns == {"id", "listing_id", "renter_name", "label_text", "status", "created_at"}
    assert row == ("Legacy", "new")
