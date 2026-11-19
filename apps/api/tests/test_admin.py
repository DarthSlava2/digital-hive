import hashlib

from sqlmodel import Session

from app import db
from app.models import RentalEmailOrder, RentalListing, TrustedDevice, User, UserReport


def _admin_headers(client):
    token = "admin-test-session"
    with Session(db.engine) as session:
        admin = User(email="admin-test@example.com", full_name="Admin", role="admin")
        session.add(admin)
        session.commit()
        session.refresh(admin)
        session.add(TrustedDevice(user_id=admin.id, device_token_hash=hashlib.sha256(b"admin-device").hexdigest(),
                                 session_token_hash=hashlib.sha256(token.encode()).hexdigest(), ip_address="testclient"))
        session.commit()
        return {"Authorization": f"Bearer {token}"}, admin.id


def test_admin_authentication_distinguishes_guest_and_user(client):
    guest = client.__class__(client.app)
    guest.headers.clear()
    guest.cookies.clear()
    assert guest.get("/api/admin/stats").status_code == 401
    assert client.get("/api/admin/stats", headers=client.auth_headers).status_code == 403
    headers, _ = _admin_headers(client)
    assert client.get("/api/admin/stats", headers=headers).status_code == 200


def test_listing_moderation_stats_and_validation(client):
    headers, _ = _admin_headers(client)
    with Session(db.engine) as session:
        listing = RentalListing(title="Hive", description="Demo", status="pending")
        session.add(listing)
        session.commit()
        session.refresh(listing)
        listing_id = listing.id
    assert client.get("/api/admin/listings?status=pending", headers=headers).json()[0]["id"] == listing_id
    result = client.patch(f"/api/admin/listings/{listing_id}", headers=headers,
                          json={"status": "rejected", "comment": "Нужны уточнения"})
    assert result.status_code == 200
    assert result.json()["moderation_comment"] == "Нужны уточнения"
    assert client.patch(f"/api/admin/listings/{listing_id}", headers=headers, json={"status": "approved"}).status_code == 409
    assert client.get("/api/admin/listings?status=unknown", headers=headers).status_code == 422


def test_booking_moderation(client):
    headers, _ = _admin_headers(client)
    with Session(db.engine) as session:
        listing = RentalListing(title="Hive", description="Demo")
        session.add(listing)
        session.commit()
        session.refresh(listing)
        order = RentalEmailOrder(listing_id=listing.id, renter_name="Buyer", renter_email="buyer@example.com")
        session.add(order)
        session.commit()
        session.refresh(order)
        order_id = order.id
    assert client.get("/api/admin/bookings", headers=headers).json()[0]["renter_email"] == "buyer@example.com"
    response = client.patch(f"/api/admin/bookings/{order_id}", headers=headers, json={"status": "paid"})
    assert response.status_code == 200 and response.json()["status"] == "paid"
    assert client.get("/api/admin/bookings?status=bad", headers=headers).status_code == 422


def test_report_resolution_and_user_block(client):
    headers, _ = _admin_headers(client)
    with Session(db.engine) as session:
        reporter = session.get(User, client.test_user_id)
        target = User(email="target@example.com", full_name="Target")
        session.add(target)
        session.commit()
        session.refresh(target)
        report = UserReport(reporter_id=reporter.id, target_user_id=target.id, reason="spam", description="Review")
        session.add(report)
        session.commit()
        session.refresh(report)
        target_id, report_id = target.id, report.id
    updated = client.patch(f"/api/admin/reports/{report_id}", headers=headers,
                           json={"status": "resolved", "admin_note": "Checked",
                                 "block_target_user": True, "block_reason": "spam"})
    assert updated.status_code == 200 and updated.json()["status"] == "resolved"
    blocked = client.get("/api/admin/users?q=target", headers=headers).json()[0]
    assert blocked["id"] == target_id and blocked["is_blocked"] is True
    target_token = "target-session"
    with Session(db.engine) as session:
        session.add(TrustedDevice(user_id=target_id, device_token_hash=hashlib.sha256(b"target-device").hexdigest(),
                                  session_token_hash=hashlib.sha256(target_token.encode()).hexdigest(), ip_address="testclient"))
        session.commit()
    assert client.post("/api/reports", headers={"Authorization": f"Bearer {target_token}"},
                       json={"target_user_id": client.test_user_id, "reason": "spam", "description": "x"}).status_code == 403
    assert client.get("/api/admin/users?q=target", headers=headers).json()[0]["id"] == target_id
    assert client.patch(f"/api/admin/users/{target_id}/block", headers=headers,
                        json={"is_blocked": False}).json()["block_reason"] is None


def test_admin_cannot_block_self(client):
    headers, admin_id = _admin_headers(client)
    response = client.patch(f"/api/admin/users/{admin_id}/block", headers=headers,
                            json={"is_blocked": True})
    assert response.status_code == 400


def test_user_write_requires_active_authenticated_user(client):
    guest = client.__class__(client.app)
    guest.headers.clear()
    guest.cookies.clear()
    response = guest.post("/api/reports", json={"target_user_id": 1, "reason": "spam", "description": "x"})
    assert response.status_code == 401
