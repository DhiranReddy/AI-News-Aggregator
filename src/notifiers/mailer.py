"""One-off transactional email (verification, password reset).

Separate from the digest notifier: same SMTP account, but these are single
messages to one address rather than a briefing.
"""

# ruff: noqa: E501  -- inline-styled HTML email markup can't wrap sensibly

import logging
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from email.utils import formataddr

import aiosmtplib

from src.config import config
from src.retry import async_retry

logger = logging.getLogger(__name__)

SMTP_TIMEOUT_SECONDS = 15


def is_configured() -> bool:
    return all(
        [
            config.email.smtp_host,
            config.email.smtp_user,
            config.email.smtp_password,
            config.email.from_email,
        ]
    )


def apply_sender(message: MIMEMultipart) -> None:
    """Set From (with a display name) and Reply-To on an outgoing message."""
    address = config.email.from_email or ""
    name = config.email.from_name
    message["From"] = formataddr((name, address)) if name and address else address
    if config.email.reply_to:
        message["Reply-To"] = config.email.reply_to


@async_retry()
async def _send(message: MIMEMultipart) -> None:
    await aiosmtplib.send(
        message,
        hostname=config.email.smtp_host,
        port=config.email.smtp_port,
        username=config.email.smtp_user,
        password=config.email.smtp_password,
        start_tls=True,
        # Some hosts (Render's free tier, for one) drop outbound SMTP silently,
        # so without this the connection hangs for a minute per attempt.
        timeout=SMTP_TIMEOUT_SECONDS,
    )


async def send_action_email(
    to_email: str, subject: str, heading: str, body: str, link: str
) -> bool:
    """Send a short message whose point is one link. Returns False if unsent."""
    if not is_configured():
        logger.warning("Cannot send %r: SMTP is not configured", subject)
        return False

    message = MIMEMultipart("alternative")
    apply_sender(message)
    message["To"] = to_email
    message["Subject"] = subject
    message.attach(MIMEText(f"{heading}\n\n{body}\n\n{link}\n", "plain", "utf-8"))
    message.attach(
        MIMEText(
            f"""<!DOCTYPE html>
<html><body style="margin:0;padding:24px;background:#f5f1eb;font-family:Helvetica,Arial,sans-serif;color:#101828;">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="max-width:520px;margin:0 auto;background:#fff;border:1px solid #d9d2c8;border-radius:18px;">
<tr><td style="padding:32px;">
<div style="font:500 11px/1 Menlo,monospace;letter-spacing:2px;color:#e6592b;">VECTOR / DAILY</div>
<h1 style="margin:18px 0 12px;font-size:24px;letter-spacing:-1px;">{heading}</h1>
<p style="margin:0 0 24px;font-size:14px;line-height:1.6;color:#475467;">{body}</p>
<a href="{link}" style="display:inline-block;padding:12px 18px;border-radius:12px;background:#dce8a8;color:#16270e;font-weight:700;font-size:14px;text-decoration:none;">{subject}</a>
<p style="margin:24px 0 0;font-size:12px;line-height:1.6;color:#768092;">If the button doesn't work, paste this into your browser:<br>{link}</p>
</td></tr></table></body></html>""",
            "html",
            "utf-8",
        )
    )

    try:
        await _send(message)
        logger.info("Sent %r to %s", subject, to_email)
        return True
    except Exception as e:  # noqa: BLE001 - never fail a request because mail is down
        logger.error("Failed to send %r to %s: %s", subject, to_email, e)
        return False
