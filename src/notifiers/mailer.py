"""One-off transactional email (password reset).

Separate from the digest notifier: same SMTP account, but these are single
messages to one address rather than a briefing.

Two delivery routes. Normally the message goes straight out over SMTP. But
some hosts block outbound SMTP entirely — Render's free web services drop
ports 25, 465 and 587 — and there the message is queued in the database and
GitHub Actions is asked to send it, using the same SMTP secrets that already
deliver the daily digests. Set MAIL_RELAY_REPOSITORY and MAIL_RELAY_TOKEN to
pick that route.
"""

# ruff: noqa: E501  -- inline-styled HTML email markup can't wrap sensibly

import logging
from datetime import datetime, timedelta, timezone
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from email.utils import formataddr

import aiosmtplib
import httpx

from src.config import config
from src.retry import async_retry

logger = logging.getLogger(__name__)

SMTP_TIMEOUT_SECONDS = 15
# A queued message whose link has certainly expired is dropped, not sent.
OUTBOX_MAX_AGE = timedelta(hours=2)


def is_configured() -> bool:
    return all(
        [
            config.email.smtp_host,
            config.email.smtp_user,
            config.email.smtp_password,
            config.email.from_email,
        ]
    )


def relay_configured() -> bool:
    """True when this host hands delivery to GitHub Actions instead of sending."""
    return bool(config.email.github_repository and config.email.github_dispatch_token)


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


def _build(to_email: str, subject: str, heading: str, body: str, link: str) -> MIMEMultipart:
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
    return message


async def _send_now(to_email: str, subject: str, heading: str, body: str, link: str) -> bool:
    """Deliver over SMTP from this process. False if it didn't go."""
    if not is_configured():
        logger.warning("Cannot send %r: SMTP is not configured", subject)
        return False
    try:
        await _send(_build(to_email, subject, heading, body, link))
        logger.info("Sent %r to %s", subject, to_email)
        return True
    except Exception as e:  # noqa: BLE001 - never fail a request because mail is down
        logger.error("Failed to send %r to %s: %s", subject, to_email, e)
        return False


async def _ask_github_to_send() -> bool:
    """Trigger the mail-relay workflow.

    The workflow also runs on a schedule, so failing here delays a message
    rather than losing it.
    """
    url = f"https://api.github.com/repos/{config.email.github_repository}/dispatches"
    try:
        async with httpx.AsyncClient(timeout=10) as client:
            response = await client.post(
                url,
                json={"event_type": "send-mail"},
                headers={
                    "Authorization": f"Bearer {config.email.github_dispatch_token}",
                    "Accept": "application/vnd.github+json",
                    "X-GitHub-Api-Version": "2022-11-28",
                },
            )
        response.raise_for_status()
        return True
    except Exception as e:  # noqa: BLE001
        logger.error("Could not trigger the mail relay: %s", e)
        return False


async def send_action_email(
    to_email: str, subject: str, heading: str, body: str, link: str
) -> bool:
    """Send a short message whose point is one link. Returns False if unsent."""
    if not relay_configured():
        return await _send_now(to_email, subject, heading, body, link)

    from src.db.models import OutboundEmail

    await OutboundEmail(
        to_email=to_email, subject=subject, heading=heading, body=body, link=link
    ).insert()
    logger.info("Queued %r for %s via the mail relay", subject, to_email)
    await _ask_github_to_send()
    return True


async def flush_outbox() -> int:
    """Send everything the API queued, and return how many went out.

    Runs where SMTP works (GitHub Actions). Each row is deleted once sent, so
    a live reset link never sits in the database longer than it has to.
    """
    from src.db.models import OutboundEmail

    queued = await OutboundEmail.find().sort("created_at").to_list()
    if not queued:
        logger.info("Mail outbox is empty")
        return 0

    sent = 0
    cutoff = datetime.now(timezone.utc) - OUTBOX_MAX_AGE
    for item in queued:
        created = item.created_at
        if created.tzinfo is None:
            created = created.replace(tzinfo=timezone.utc)
        if created < cutoff:
            logger.warning("Dropping stale queued mail to %s (its link expired)", item.to_email)
            await item.delete()
            continue
        if await _send_now(item.to_email, item.subject, item.heading, item.body, item.link):
            await item.delete()
            sent += 1

    logger.info("Mail relay sent %d of %d queued messages", sent, len(queued))
    return sent
