import hashlib
import hmac
import os
import secrets
import smtplib
import ssl
from email.message import EmailMessage


class RentalEmailConfigurationError(RuntimeError):
    pass


def digest(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def send_verification_code(address: str, code: str) -> None:
    host = os.getenv("SMTP_HOST", "").strip()
    sender = os.getenv("SMTP_SENDER", os.getenv("SMTP_USER", "")).strip()
    if not host or not sender:
        raise RentalEmailConfigurationError("email delivery is not configured")
    try:
        port = int(os.getenv("SMTP_PORT", "587"))
    except ValueError as exc:
        raise RentalEmailConfigurationError("invalid SMTP_PORT") from exc

    message = EmailMessage()
    message["Subject"] = "Цифровой улей: код подтверждения"
    message["From"] = sender
    message["To"] = address
    message.set_content(f"Код подтверждения: {code}\n\nОн действует 10 минут. Если вы не запрашивали этот код, просто проигнорируйте письмо.")
    username = os.getenv("SMTP_USER", "").strip()
    password = "".join(os.getenv("SMTP_PASSWORD", "").split())
    context = ssl.create_default_context()
    if port == 465:
        smtp_client = smtplib.SMTP_SSL(host, port, timeout=10, context=context)
    else:
        smtp_client = smtplib.SMTP(host, port, timeout=10)
    with smtp_client as smtp:
        if port != 465:
            smtp.starttls(context=context)
        if username:
            if not password:
                raise RentalEmailConfigurationError("SMTP_PASSWORD is required when SMTP_USER is set")
            smtp.login(username, password)
        smtp.send_message(message)


def new_code() -> str:
    return f"{secrets.randbelow(1_000_000):06d}"


def new_token() -> str:
    return secrets.token_urlsafe(32)


def matches(value: str, expected_hash: str | None) -> bool:
    return bool(expected_hash) and hmac.compare_digest(digest(value), expected_hash)
