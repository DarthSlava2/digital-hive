from app import db
from app.models import RentalListing, TrustedDevice, User
import hashlib
from sqlmodel import Session
import os


def approved_listing(client, hive):
    os.environ["RENTAL_MODERATOR_TOKEN"] = "test"
    result = client.post("/api/rentals/listings", headers=client.auth_headers, json={
        "apiary_id": hive["apiary_id"], "hive_id": hive["id"], "title": "Цветущий луг",
        "description": "Липа и гречиха", "price_rub": 9000,
    })
    listing = result.json()
    client.post(f"/api/rentals/listings/{listing['id']}/submit", headers={"X-Moderator-Token": "test"})
    client.post(f"/api/rentals/listings/{listing['id']}/moderate", headers={"X-Moderator-Token": "test"}, json={"status": "approved"})
    return listing


def test_create_pending_listing_with_photos_and_catalog_filter(client, hive):
    response = client.post("/api/rentals/listings", headers=client.auth_headers, json={
        "apiary_id": hive["apiary_id"], "hive_id": hive["id"], "title": "Липовый мёд",
        "description": "Пасека у липовой рощи", "price_rub": 1000,
        "terms": "Доставка включена", "photo_urls": ["/static/uploads/1.jpg"],
    })
    assert response.status_code == 201
    assert response.json()["status"] == "pending"
    assert response.json()["photos"][0]["url"] == "/static/uploads/1.jpg"
    assert client.get("/api/rentals/listings").json() == []
    assert client.get("/api/rentals/listings/my", headers=client.auth_headers).json()[0]["id"] == response.json()["id"]


def test_review_photos_rating_restriction_and_report(client, hive):
    listing = approved_listing(client, hive)
    path = f"/api/rentals/listings/{listing['id']}"
    with Session(db.engine) as session:
        reviewer = User(email="reviewer@example.com", full_name="Reviewer")
        session.add(reviewer)
        session.commit()
        session.refresh(reviewer)
        reviewer_id = reviewer.id
        session.add(TrustedDevice(user_id=reviewer_id, device_token_hash=hashlib.sha256(b"reviewer-token").hexdigest(), session_token_hash=hashlib.sha256(b"reviewer-token").hexdigest(), ip_address="testclient"))
        session.commit()
    reviewer_headers = {"Authorization": "Bearer reviewer-token"}
    review = client.post(path + "/reviews", headers=reviewer_headers, json={
        "rating": 5, "comment": "Отличная пасека", "photo_urls": ["/photo.jpg"],
    })
    assert review.status_code == 201
    assert review.json()["photos"] == ["/photo.jpg"]
    card = client.get(path).json()
    assert card["rating_avg"] == 5 and card["reviews_count"] == 1
    assert client.get(path + "/reviews").json()[0]["author"]["id"] == reviewer_id
    assert client.post(path + "/reviews", headers=client.auth_headers, json={"rating": 4, "comment": "Self"}).status_code == 400
    assert client.post(path + "/reviews", headers=client.auth_headers, json={"rating": 4, "comment": "Self"}).status_code == 400
    report = client.post("/api/reports", headers=reviewer_headers, json={
        "target_user_id": client.test_user_id, "listing_id": listing["id"], "reason": "fraud", "description": "Проверить",
    })
    assert report.status_code == 201 and report.json()["status"] == "open"
