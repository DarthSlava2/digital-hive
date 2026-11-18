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
