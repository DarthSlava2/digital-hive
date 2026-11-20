from sqlmodel import Session, select

from app import db
from app.models import AiChatMessage, AuthOtpCode, RentalListing, TrustedDevice, User


def test_otp_login_profile_logout(client, monkeypatch):
    client.headers.pop("Authorization", None)
    sent = []
    monkeypatch.setattr("app.main.send_verification_code", lambda email, code: sent.append((email, code)))
    requested = client.post("/api/auth/otp/request", json={"email": "  New@Example.com "})
    assert requested.status_code == 410
    verified = client.post("/api/auth/otp/verify", json={"email": "new@example.com", "code": "123456", "full_name": "New User"})
    assert verified.status_code == 410
    assert not sent
    with Session(db.engine) as session:
        assert session.exec(select(User).where(User.email == "new@example.com")).first() is None


def test_logout_clears_own_ai_chat_but_preserves_other_users(client, hive):
    with Session(db.engine) as session:
        session.add_all([
            AiChatMessage(user_id=client.test_user_id, apiary_id=hive["apiary_id"], role="assistant", content="Private assistant history"),
            AiChatMessage(user_id=client.test_user_id + 1, apiary_id=hive["apiary_id"], role="assistant", content="Another user's history"),
        ])
        session.commit()

    response = client.post("/api/auth/logout", headers=client.auth_headers)

    assert response.status_code == 200
    with Session(db.engine) as session:
        messages = session.exec(select(AiChatMessage).order_by(AiChatMessage.user_id)).all()
        assert len(messages) == 1
        assert messages[0].user_id == client.test_user_id + 1


def test_otp_limits_and_blocked_user(client, monkeypatch):
    client.headers.pop("Authorization", None)
    sent = []
    monkeypatch.setattr("app.main.send_verification_code", lambda email, code: sent.append(code))
    assert client.post("/api/auth/otp/request", json={"email": "blocked@example.com"}).status_code == 410
    assert client.post("/api/auth/otp/request", json={"email": "blocked@example.com"}).status_code == 410
    assert not sent


def test_registration_verifies_email_and_stores_age_not_birth_date(client, monkeypatch):
    client.headers.pop("Authorization", None)
    sent = []
    monkeypatch.setattr("app.main.send_verification_code", lambda email, code: sent.append((email, code)))
    payload = {"first_name": "Анна", "last_name": "Пчёлкина", "email": "  Anna@Example.com ",
               "birth_date": "2000-01-01", "password": "HiveStrong!2026", "privacy_accepted": True}
    requested = client.post("/api/auth/register", json=payload)
    assert requested.status_code == 202
    assert "dev_code" not in requested.json()
    assert sent[0][0] == "anna@example.com"
    with Session(db.engine) as session:
        assert session.exec(select(User).where(User.email == "anna@example.com")).first() is None
        otp = session.exec(select(AuthOtpCode).where(AuthOtpCode.purpose == "registration")).first()
        assert otp.registration_age >= 16
        assert otp.registration_password_hash.startswith("scrypt$")
        assert otp.code_hash != sent[0][1]
    verified = client.post("/api/auth/register/verify", json={"email": "anna@example.com", "code": sent[0][1]})
    assert verified.status_code == 200
    assert verified.cookies.get("dh_session") and verified.cookies.get("dh_device_token")
    assert verified.json()["user"]["full_name"] == "Анна Пчёлкина"
    with Session(db.engine) as session:
        created = session.exec(select(User).where(User.email == "anna@example.com")).first()
        assert created.age >= 16 and created.password_hash.startswith("scrypt$")
        assert not hasattr(created, "birth_date")


def test_registration_rejects_weak_password_underage_and_unaccepted_policy(client, monkeypatch):
    monkeypatch.setattr("app.main.send_verification_code", lambda *_: None)
    base = {"first_name": "Иван", "last_name": "Пчелов", "email": "ivan@example.com", "birth_date": "2000-01-01",
            "password": "HiveStrong!2026", "privacy_accepted": True}
    assert client.post("/api/auth/register", json=base | {"password": "password"}).status_code == 422
    assert client.post("/api/auth/register", json=base | {"birth_date": "2015-01-01"}).status_code == 422
    assert client.post("/api/auth/register", json=base | {"privacy_accepted": False}).status_code == 422
    assert client.post("/api/auth/register", json=base | {"email": "not-an-email"}).status_code == 422


def test_password_login_requires_email_code(client, monkeypatch):
    client.headers.pop("Authorization", None)
    sent = []
    monkeypatch.setattr("app.main.send_verification_code", lambda email, code: sent.append((email, code)))
    requested = client.post("/api/auth/register", json={"first_name": "Bee", "last_name": "Keeper", "email": "bee@example.com",
                              "birth_date": "1990-05-10", "password": "HiveStrong!2026", "privacy_accepted": True})
    assert requested.status_code == 202
    client.post("/api/auth/register/verify", json={"email": "bee@example.com", "code": sent.pop()[1]})
    sent.clear()
    response = client.post("/api/auth/login", json={"email": "BEE@example.com", "password": "HiveStrong!2026"})
    assert response.status_code == 202 and "dev_code" not in response.json()
    assert sent[0][0] == "bee@example.com"
    assert client.post("/api/auth/login", json={"email": "bee@example.com", "password": "badpassword"}).status_code == 401
    result = client.post("/api/auth/login/verify", json={"email": "bee@example.com", "code": sent[0][1]})
    assert result.status_code == 200 and result.json()["user"]["email"] == "bee@example.com"


def test_auth_email_sender_uses_smtp_starttls(monkeypatch):
    from email.message import EmailMessage
    from app import rental_email

    class FakeSMTP:
        def __init__(self, host, port, timeout):
            assert (host, port, timeout) == ("smtp.gmail.com", 587, 10)

        def __enter__(self):
            return self

        def __exit__(self, *_):
            pass

        def starttls(self, **_kwargs):
            self.secure = True

        def login(self, username, password):
            assert self.secure
            assert (username, password) == ("sender@gmail.com", "app-password")

        def send_message(self, message):
            assert isinstance(message, EmailMessage)
            assert message["From"] == "sender@gmail.com"
            assert message["To"] == "recipient@example.com"
            assert "654321" in message.get_content()

    monkeypatch.setenv("SMTP_HOST", "smtp.gmail.com")
    monkeypatch.setenv("SMTP_PORT", "587")
    monkeypatch.setenv("SMTP_SENDER", "sender@gmail.com")
    monkeypatch.setenv("SMTP_USER", "sender@gmail.com")
    monkeypatch.setenv("SMTP_PASSWORD", "app-pass word")
    monkeypatch.setattr("app.rental_email.smtplib.SMTP", FakeSMTP)

    rental_email.send_verification_code("recipient@example.com", "654321")


def test_auth_email_sender_supports_gmail_ssl_port(monkeypatch):
    from email.message import EmailMessage
    from app import rental_email

    class FakeSMTPSSL:
        def __init__(self, host, port, timeout, context):
            assert (host, port, timeout) == ("smtp.gmail.com", 465, 10)
            assert context.check_hostname

        def __enter__(self):
            return self

        def __exit__(self, *_):
            pass

        def login(self, username, password):
            assert (username, password) == ("sender@gmail.com", "app-password")

        def send_message(self, message):
            assert isinstance(message, EmailMessage)
            assert message["To"] == "recipient@example.com"
            assert "123456" in message.get_content()

    monkeypatch.setenv("SMTP_HOST", "smtp.gmail.com")
    monkeypatch.setenv("SMTP_PORT", "465")
    monkeypatch.setenv("SMTP_SENDER", "sender@gmail.com")
    monkeypatch.setenv("SMTP_USER", "sender@gmail.com")
    monkeypatch.setenv("SMTP_PASSWORD", "app-pass word")
    monkeypatch.setattr("app.rental_email.smtplib.SMTP_SSL", FakeSMTPSSL)

    rental_email.send_verification_code("recipient@example.com", "123456")


def test_registration_and_login_send_codes_through_smtp_transport(client, monkeypatch):
    client.headers.pop("Authorization", None)
    from app import rental_email

    sent_messages = []

    class FakeSMTP:
        def __init__(self, *_args, **_kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *_args):
            pass

        def starttls(self, **_kwargs):
            pass

        def login(self, *_args):
            pass

        def send_message(self, message):
            sent_messages.append(message)

    monkeypatch.setenv("SMTP_HOST", "smtp.gmail.com")
    monkeypatch.setenv("SMTP_PORT", "587")
    monkeypatch.setenv("SMTP_SENDER", "sender@gmail.com")
    monkeypatch.setenv("SMTP_USER", "sender@gmail.com")
    monkeypatch.setenv("SMTP_PASSWORD", "app-pass word")
    monkeypatch.setattr(rental_email.smtplib, "SMTP", FakeSMTP)

    registered = client.post("/api/auth/register", json={
        "first_name": "Mina", "last_name": "Keeper", "email": "mina@example.com",
        "birth_date": "1990-05-10", "password": "HiveStrong!2026", "privacy_accepted": True,
    })
    assert registered.status_code == 202
    assert sent_messages[-1]["To"] == "mina@example.com"
    registration_code = sent_messages[-1].get_content().split(": ", 1)[1].splitlines()[0]
    assert len(registration_code) == 6 and registration_code.isdigit()
    assert client.post("/api/auth/register/verify", json={
        "email": "mina@example.com", "code": registration_code,
    }).status_code == 200

    login = client.post("/api/auth/login", json={"email": "mina@example.com", "password": "HiveStrong!2026"})
    assert login.status_code == 202
    assert sent_messages[-1]["To"] == "mina@example.com"
    login_code = sent_messages[-1].get_content().split(": ", 1)[1].splitlines()[0]
    verified_login = client.post("/api/auth/login/verify", json={
        "email": "mina@example.com", "code": login_code,
    })
    assert verified_login.status_code == 200
    assert verified_login.json()["user"]["email"] == "mina@example.com"


def test_cors_allows_private_lan_frontends_only(client):
    local = client.get("/api/health", headers={"Origin": "http://192.168.1.23:3000"})
    public = client.get("/api/health", headers={"Origin": "http://203.0.113.23:3000"})

    assert local.headers.get("access-control-allow-origin") == "http://192.168.1.23:3000"
    assert local.headers.get("access-control-allow-credentials") == "true"
    assert "access-control-allow-origin" not in public.headers


def test_legacy_account_can_set_password_after_email_verification(client, monkeypatch):
    client.headers.pop("Authorization", None)
    sent = []
    monkeypatch.setattr("app.main.send_verification_code", lambda email, code: sent.append((email, code)))
    with Session(db.engine) as session:
        legacy = User(email="legacy@example.com", full_name="Legacy Keeper")
        session.add(legacy)
        session.commit()

    requested = client.post("/api/auth/login", json={
        "email": "legacy@example.com", "password": "HiveStrong!2026",
    })
    assert requested.status_code == 202
    verified = client.post("/api/auth/login/verify", json={
        "email": "legacy@example.com", "code": sent[0][1],
    })
    assert verified.status_code == 200
    access_token = verified.json()["access_token"]
    profile = client.get("/api/users/me", headers={"Authorization": f"Bearer {access_token}"})
    assert profile.status_code == 200
    assert profile.json()["email"] == "legacy@example.com"
    with Session(db.engine) as session:
        upgraded = session.exec(select(User).where(User.email == "legacy@example.com")).one()
        assert upgraded.password_hash.startswith("scrypt$")


def test_legacy_account_password_is_not_saved_before_email_verification(client, monkeypatch):
    client.headers.pop("Authorization", None)
    sent = []
    monkeypatch.setattr("app.main.send_verification_code", lambda email, code: sent.append(code))
    with Session(db.engine) as session:
        session.add(User(email="pending@example.com", full_name="Pending Keeper"))
        session.commit()

    assert client.post("/api/auth/login", json={
        "email": "pending@example.com", "password": "HiveStrong!2026",
    }).status_code == 202
    with Session(db.engine) as session:
        user = session.exec(select(User).where(User.email == "pending@example.com")).one()
        assert user.password_hash is None

    verified = client.post("/api/auth/login/verify", json={"email": "pending@example.com", "code": sent[0]})
    assert verified.status_code == 200
    assert client.post("/api/auth/login", json={
        "email": "pending@example.com", "password": "HiveStrong!2026",
    }).status_code == 202


def test_password_login_code_is_mandatory_even_on_trusted_device(client, monkeypatch):
    client.headers.pop("Authorization", None)
    sent = []
    monkeypatch.setattr("app.main.send_verification_code", lambda email, code: sent.append(code))
    registered = client.post("/api/auth/register", json={"first_name": "Mina", "last_name": "Bee", "email": "mina@example.com",
                                "birth_date": "1990-05-10", "password": "HiveStrong!2026", "privacy_accepted": True})
    assert registered.status_code == 202
    client.post("/api/auth/register/verify", json={"email": "mina@example.com", "code": sent.pop()})
    client.cookies.set("dh_device_token", "a-trusted-device-token")
    request = client.post("/api/auth/login", json={"email": "mina@example.com", "password": "HiveStrong!2026"})
    assert request.status_code == 202
    assert len(sent) == 1


def test_sqlite_init_migrates_existing_auth_tables(tmp_path, monkeypatch):
    from sqlalchemy import create_engine
    from app import db as database

    legacy_path = tmp_path / "legacy.sqlite"
    legacy = create_engine(f"sqlite:///{legacy_path}")
    with legacy.begin() as connection:
        connection.exec_driver_sql('CREATE TABLE "user" (id INTEGER PRIMARY KEY, email VARCHAR NOT NULL, full_name VARCHAR NOT NULL, bio VARCHAR, phone VARCHAR, telegram VARCHAR, avatar_url VARCHAR, role VARCHAR NOT NULL DEFAULT \'user\', is_blocked BOOLEAN NOT NULL DEFAULT 0, block_reason VARCHAR, created_at DATETIME)')
        connection.exec_driver_sql('CREATE TABLE "authotpcode" (id INTEGER PRIMARY KEY, email VARCHAR NOT NULL, code_hash VARCHAR NOT NULL, expires_at DATETIME NOT NULL, attempts INTEGER NOT NULL DEFAULT 0, used BOOLEAN NOT NULL DEFAULT 0, created_at DATETIME NOT NULL)')
    legacy.dispose()
    original = database.engine
    monkeypatch.setattr(database, "engine", create_engine(f"sqlite:///{legacy_path}"))
    database.init_db()
    with database.engine.connect() as connection:
        user_columns = {row[1] for row in connection.exec_driver_sql("PRAGMA table_info('user')")}
        otp_columns = {row[1] for row in connection.exec_driver_sql("PRAGMA table_info('authotpcode')")}
    assert {"age", "password_hash", "privacy_accepted_at"} <= user_columns
    assert {"purpose", "registration_age", "registration_password_hash", "registration_privacy_accepted_at"} <= otp_columns
    monkeypatch.setattr(database, "engine", original)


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
