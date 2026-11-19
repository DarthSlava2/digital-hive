from sqlmodel import Session, select

from app import db
from app.models import AuthOtpCode, RentalListing, TrustedDevice, User


def test_otp_login_profile_logout(client, monkeypatch):
    client.headers.pop("Authorization", None)
    sent = []
    monkeypatch.setattr("app.main.send_verification_code", lambda email, code: sent.append((email, code)))
    requested = client.post("/api/auth/otp/request", json={"email": "  New@Example.com "})
    assert requested.status_code == 202
    assert sent
    assert sent[0][0] == "new@example.com"
    with Session(db.engine) as session:
        assert session.exec(select(User).where(User.email == "new@example.com")).first() is None
        otp = session.exec(select(AuthOtpCode)).first()
        assert otp.code_hash != sent[0][1]
    response = client.post("/api/auth/otp/verify", headers={"X-Device-ID": "browser-a"}, json={"email": "new@example.com", "code": sent[0][1], "full_name": "New User"})
    assert response.status_code == 200
    assert response.cookies.get("dh_session") and response.cookies.get("dh_device_token")
    token = response.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}
    assert client.get("/api/auth/me", headers=headers).json()["email"] == "new@example.com"
    assert client.patch("/api/auth/profile", headers=headers, json={"name": "Bee Keeper", "phone": "+1"}).json()["full_name"] == "Bee Keeper"
    with Session(db.engine) as session:
        device = session.exec(select(TrustedDevice).where(TrustedDevice.user_id == response.json()["user"]["id"])).first()
        from app.rental_email import digest
        assert device.device_token_hash == digest(response.json()["device_token"])
        assert device.session_token_hash == digest(token) and device.device_id == "browser-a"
    assert client.post("/api/auth/logout", headers=headers).status_code == 200
    assert client.get("/api/auth/me", headers=headers).status_code == 401
    with Session(db.engine) as session:
        device = session.exec(select(TrustedDevice).where(TrustedDevice.user_id == response.json()["user"]["id"])).first()
        assert device.session_token_hash == "" and device.device_token_hash == digest(response.json()["device_token"])
    client.cookies.set("dh_device_token", response.json()["device_token"])
    reauth = client.post("/api/auth/request-code", json={"email": "new@example.com"})
    assert reauth.status_code == 200 and reauth.json()["requires_code"] is False
    assert reauth.cookies.get("dh_session")
    assert client.get("/api/users/me").json()["email"] == "new@example.com"


def test_otp_limits_and_blocked_user(client, monkeypatch):
    client.headers.pop("Authorization", None)
    sent = []
    monkeypatch.setattr("app.main.send_verification_code", lambda email, code: sent.append(code))
    requested = client.post("/api/auth/otp/request", json={"email": "blocked@example.com"})
    assert requested.status_code == 202
    assert client.post("/api/auth/otp/request", json={"email": "blocked@example.com"}).status_code == 429
    with Session(db.engine) as session:
        user = User(email="blocked@example.com", full_name="Blocked")
        session.add(user)
        session.commit()
    with Session(db.engine) as session:
        user = session.exec(select(User).where(User.email == "blocked@example.com")).first()
        user.is_blocked = True
        session.add(user)
        session.commit()
    assert client.post("/api/auth/otp/verify", json={"email": "blocked@example.com", "code": sent[0]}).status_code == 403


def test_rental_listing_requires_user_and_binds_owner(client, hive):
    client.headers.pop("Authorization", None)
    payload = {"apiary_id": hive["apiary_id"], "hive_id": hive["id"], "title": "Owned", "price_rub": 50}
    assert client.post("/api/auth/logout", headers=client.auth_headers).status_code == 200
    assert client.post("/api/rentals/listings", json=payload).status_code == 401
    with Session(db.engine) as session:
        user = User(email="owner@example.com", full_name="Owner")
        session.add(user)
        session.commit()
        session.refresh(user)
        owner_id = user.id
        import hashlib
        session.add(TrustedDevice(user_id=owner_id, device_token_hash=hashlib.sha256(b"owner-token").hexdigest(), session_token_hash=hashlib.sha256(b"owner-token").hexdigest(), ip_address="testclient"))
        session.commit()
    response = client.post("/api/rentals/listings", headers={"Authorization": "Bearer owner-token"}, json=payload)
    assert response.status_code == 201
    with Session(db.engine) as session:
        assert session.get(RentalListing, response.json()["id"]).owner_id == owner_id


def test_avatar_upload_validates_type_and_saves_locally(client, monkeypatch, tmp_path):
    client.headers.pop("Authorization", None)
    import app.main as main
    monkeypatch.setattr(main, "UPLOAD_DIR", tmp_path)
    headers = client.auth_headers
    bad = client.post("/api/auth/avatar", headers=headers, files={"file": ("x.png", b"not image", "image/png")})
    assert bad.status_code == 415
    good = client.post("/api/auth/avatar", headers=headers, files={"file": ("x.png", b"\x89PNG\r\n\x1a\nrest", "image/png")})
    assert good.status_code == 200
    assert (tmp_path / good.json()["url"].rsplit("/", 1)[1]).exists()
    mismatch = client.post("/api/uploads", headers=headers, files={"file": ("x.jpg", b"\x89PNG\r\n\x1a\nrest", "image/png")})
    assert mismatch.status_code == 415


def test_trusted_proxy_and_demo_seed_loopback(client, monkeypatch, hive):
    client.headers.pop("Authorization", None)
    import app.main as main
    monkeypatch.setenv("TRUSTED_PROXY_IPS", "testclient")
    from starlette.requests import Request
    request = Request({"type": "http", "method": "GET", "path": "/", "headers": [(b"x-forwarded-for", b"198.51.100.7, 10.0.0.1")], "client": ("testclient", 1234), "server": ("testserver", 80), "scheme": "http", "query_string": b""})
    assert main._client_ip(request) == "198.51.100.7"
    monkeypatch.delenv("TRUSTED_PROXY_IPS")
    denied = client.post("/api/rentals/listings", headers={"X-Demo-Seed": "true", "X-Forwarded-For": "127.0.0.1"}, json={
        "apiary_id": hive["apiary_id"], "hive_id": hive["id"], "title": "No bypass", "price_rub": 10,
    })
    assert denied.status_code == 401
    allowed = client.post("/api/rentals/listings", headers={"X-Demo-Seed": "true"}, json={
        "apiary_id": hive["apiary_id"], "hive_id": hive["id"], "title": "Local demo", "price_rub": 10,
    })
    assert allowed.status_code == 201
