"""Transactional email. Console mode logs the message (dev); SMTP mode sends it."""

import logging
import smtplib
from email.message import EmailMessage

from app.core.config import get_settings

logger = logging.getLogger(__name__)

# Dev/test only: last messages, so the dev UI/tests can surface verification links.
SENT_DEV: list[dict[str, str]] = []


def send_email(to: str, subject: str, body: str) -> None:
    s = get_settings()
    if s.email_mode == "console":
        SENT_DEV.append({"to": to, "subject": subject, "body": body})
        del SENT_DEV[:-50]
        # Logged message body is intentionally not redacted in console mode only (dev).
        print(f"\n--- [DEV EMAIL] to={to} subject={subject}\n{body}\n---\n", flush=True)  # noqa: T201
        return
    msg = EmailMessage()
    msg["From"] = s.email_from
    msg["To"] = to
    msg["Subject"] = subject
    msg.set_content(body)
    with smtplib.SMTP(s.smtp_host or "localhost", s.smtp_port, timeout=15) as smtp:
        smtp.starttls()
        if s.smtp_user:
            smtp.login(s.smtp_user, s.smtp_password or "")
        smtp.send_message(msg)
    logger.info("email sent", extra={"ctx": {"subject": subject}})
