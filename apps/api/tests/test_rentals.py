from sqlmodel import Session

from app import db
from app.models import RentalOrder


def create_listing(client, hive):
    return client.post("/api/rentals/listings", json={
        "apiary_id": hive["apiary_id"], "hive_id": hive["id"],
        "title": "Улей для аренды", "description": "Семья карпатки", "price_rub": 2500,
    })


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
    submitted = client.post(f"{url}/submit", headers=headers)
    assert submitted.status_code == 200 and submitted.json()["status"] == "pending"
    assert client.post(f"{url}/submit", headers=headers).status_code == 409
    assert client.post(f"{url}/moderate", json={"status": "approved"}).status_code == 403
    approved = client.post(f"{url}/moderate", json={"status": "approved"}, headers=headers)
    assert approved.status_code == 200 and approved.json()["status"] == "approved"
    assert client.get("/api/rentals/listings").json()[0]["id"] == listing["id"]
    assert client.post(f"{url}/moderate", json={"status": "rejected"}, headers=headers).status_code == 409


def test_listing_validates_apiary_hive_relationship_and_content(client, hive):
    payload = {"apiary_id": hive["apiary_id"], "hive_id": hive["id"], "title": "T", "price_rub": 100}
    assert client.post("/api/rentals/listings", json=payload | {"apiary_id": 999}).status_code == 404
    other_apiary = client.post("/api/apiaries", json={"name": "Другая", "region": "Регион", "lat": 0, "lon": 0}).json()
    assert client.post("/api/rentals/listings", json=payload | {"apiary_id": other_apiary["id"]}).status_code == 422
    assert client.post("/api/rentals/listings", json=payload | {"title": "  "}).status_code == 422
    assert client.post("/api/rentals/listings", json=payload | {"price_rub": -1}).status_code == 422


def test_listing_not_found_and_moderator_unconfigured(client):
    assert client.post("/api/rentals/listings/999/submit").status_code == 403
    assert client.post("/api/rentals/listings/999/submit", headers={"X-Moderator-Token": "x"}).status_code == 403
    assert client.post("/api/rentals/listings/999/moderate", json={"status": "approved"}, headers={"X-Moderator-Token": "x"}).status_code == 403


def test_public_catalog_detail_and_order(client, hive, monkeypatch):
    monkeypatch.setenv("RENTAL_MODERATOR_TOKEN", "secret")
    listing = create_listing(client, hive).json()
    path = f"/api/rentals/listings/{listing['id']}"
    assert client.get(path).status_code == 404
    assert client.post(f"{path}/orders", json={"renter_name": "Иван"}).status_code == 404
    headers = {"X-Moderator-Token": "secret"}
    client.post(f"{path}/submit", headers=headers)
    client.post(f"{path}/moderate", headers=headers, json={"status": "approved"})

    detail = client.get(path)
    assert detail.status_code == 200
    assert detail.json()["apiary_name"]
    assert detail.json()["hive_number"] == hive["number"]
    assert "status" not in detail.json() and "photos" not in detail.json()
    response = client.post(f"{path}/orders", json={"renter_name": "  Иван  ", "label_text": "Моя пасека"})
    assert response.status_code == 201
    result = response.json()
    assert result["status"] == "new"
    assert result["listing_id"] == listing["id"]
    assert result["id"]
    assert result["created_at"]
    assert "renter_name" not in result and "label_text" not in result
    with Session(db.engine) as session:
        order = session.get(RentalOrder, result["id"])
        assert order is not None
        assert order.listing_id == listing["id"]
        assert order.renter_name == "Иван"
        assert order.label_text == "Моя пасека"
        assert order.status == "new"
    assert client.post(f"{path}/orders", json={"renter_name": "  "}).status_code == 422
    assert client.post(f"{path}/orders", json={"renter_name": f"  {'A' * 120}  "}).status_code == 201
    assert client.post(f"{path}/orders", json={"renter_name": "Иван", "label_text": f"  {'М' * 80}  "}).status_code == 201
    assert client.post(f"{path}/orders", json={"renter_name": "A" * 121}).status_code == 422
    assert client.post(f"{path}/orders", json={"renter_name": "Иван", "label_text": "М" * 81}).status_code == 422
    assert client.get("/api/rentals/listings").json()[0]["id"] == listing["id"]
