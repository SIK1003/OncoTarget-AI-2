"""Transactional email over SMTP. Off until SMTP and the web address are configured."""
from __future__ import annotations

import logging
import os
import smtplib
import ssl
from email.message import EmailMessage


def _env(name: str, default: str = "") -> str:
    return os.environ.get(name, default).strip()


def configured() -> bool:
    return bool(_env("SMTP_HOST") and _env("SMTP_FROM") and web_url())


def web_url() -> str:
    return _env("ONCOTARGET_WEB_URL").rstrip("/")


def send(to: str, subject: str, body: str) -> bool:
    """True when the SMTP server accepted the message. Failures are logged without the body."""
    message = EmailMessage()
    message["From"], message["To"], message["Subject"] = _env("SMTP_FROM"), to, subject
    message.set_content(body)
    try:
        port = int(_env("SMTP_PORT", "587"))
        context = ssl.create_default_context()
        if _env("SMTP_SECURITY", "starttls").lower() == "ssl":
            server = smtplib.SMTP_SSL(_env("SMTP_HOST"), port, timeout=15, context=context)
        else:
            server = smtplib.SMTP(_env("SMTP_HOST"), port, timeout=15)
        with server:
            if not isinstance(server, smtplib.SMTP_SSL):
                server.starttls(context=context)
            if _env("SMTP_USER"):
                server.login(_env("SMTP_USER"), _env("SMTP_PASSWORD"))
            server.send_message(message)
    except (OSError, smtplib.SMTPException, ValueError):
        logging.getLogger("oncotarget").exception("email could not be sent")
        return False
    return True
