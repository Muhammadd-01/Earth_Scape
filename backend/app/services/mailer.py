"""Outgoing mail. No SMTP server is configured in development, so messages are written as .eml
files to MAIL_OUTBOX_DIR (documented in the Installation Guide)."""
from __future__ import annotations

from email.message import EmailMessage
from pathlib import Path

from ..core.config import get_settings
from ..core.db import utcnow


def send_mail(to: str, subject: str, body: str) -> Path:
    s = get_settings()
    outbox = Path(s.mail_outbox_dir)
    outbox.mkdir(parents=True, exist_ok=True)
    msg = EmailMessage()
    msg["From"] = "EarthScape Climate Agency <no-reply@earthscape.local>"
    msg["To"] = to
    msg["Subject"] = subject
    msg.set_content(body)
    path = outbox / f"{utcnow().strftime('%Y%m%dT%H%M%S%f')}-{to.replace('@', '_at_')}.eml"
    path.write_bytes(bytes(msg))
    return path
