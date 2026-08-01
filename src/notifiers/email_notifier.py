"""Email notifier for sending digests via SMTP."""

import logging
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from typing import Optional

import aiosmtplib

from src.config import config
from src.notifiers.base import BaseNotifier, strip_html
from src.retry import async_retry

logger = logging.getLogger(__name__)


class EmailNotifier(BaseNotifier):
    """Send digest emails via SMTP.

    SMTP credentials (host/port/user/password/from) always come from the
    global app configuration — there is a single app-owned sending account.
    Only the *recipient* is per-user: pass ``to_emails`` to deliver to a
    specific user's address; when omitted it falls back to the global
    ``TO_EMAILS`` recipient list from the environment.
    """

    def __init__(self, to_emails: Optional[list[str]] = None):
        self.to_emails = to_emails if to_emails else config.email.to_emails

    def is_configured(self) -> bool:
        return all(
            [
                config.email.smtp_host,
                config.email.smtp_user,
                config.email.smtp_password,
                config.email.from_email,
                self.to_emails,
            ]
        )

    async def send_digest(self, digest_data: dict) -> tuple[bool, Optional[str]]:
        """Send a digest as an HTML email."""
        if not self.is_configured():
            logger.warning("Email notifier is not configured")
            return False, "Email notifier is not configured"

        try:
            html_content = self._build_html(digest_data)
            message = MIMEMultipart("alternative")
            message["From"] = config.email.from_email or ""
            message["To"] = ", ".join(self.to_emails)
            message["Subject"] = digest_data.get("title", "Your AI News Digest")

            message.attach(MIMEText(html_content, "html"))

            await self._send(message)

            logger.info("Digest email sent successfully: %s", digest_data.get("title"))
            return True, None

        except Exception as e:
            logger.error("Failed to send digest email: %s", e)
            return False, str(e)[:500]

    @async_retry()
    async def _send(self, message: MIMEMultipart) -> None:
        """Send the SMTP message, retrying on transient connection/timeout errors."""
        await aiosmtplib.send(
            message,
            hostname=config.email.smtp_host,
            port=config.email.smtp_port,
            username=config.email.smtp_user,
            password=config.email.smtp_password,
            start_tls=True,
        )

    def _build_html(self, digest_data: dict) -> str:
        """Build an HTML email from digest data."""
        category = strip_html(digest_data.get("category", "News"))
        summary = strip_html(digest_data.get("summary", ""))
        articles = digest_data.get("articles", [])

        articles_html = ""
        for article in articles:
            title = strip_html(article.get("title", "No title"))
            url = strip_html(article.get("url", "#"))
            ai_summary = strip_html(article.get("ai_summary", ""))
            source = strip_html(article.get("source_name", "Unknown"))
            author = strip_html(article.get("author")) if article.get("author") else None
            published = article.get("published_at", "")
            image_url = article.get("image_url")

            img_tag = ""
            if image_url:
                img_tag = (
                    f'<img src="{image_url}" alt="" '
                    f'style="max-width:100%;height:auto;border-radius:8px;margin-bottom:10px;">'
                )

            author_str = f"by {author}" if author else ""
            published_str = f" | {published[:10]}" if published else ""

            articles_html += f"""
            <div style="margin-bottom:30px;padding:20px;background:#f9fafb;border-radius:12px;">
                {img_tag}
                <h3 style="margin:0 0 8px 0;font-size:18px;">
                    <a href="{url}" style="color:#2563eb;text-decoration:none;">{title}</a>
                </h3>
                <p style="color:#6b7280;font-size:13px;margin:0 0 10px 0;">
                    {source} {author_str} {published_str}
                </p>
                <p style="color:#374151;font-size:14px;line-height:1.6;margin:0 0 10px 0;">
                    {ai_summary}
                </p>
                <a href="{url}"
                   style="color:#2563eb;font-size:14px;font-weight:600;text-decoration:none;">
                    Read full article →
                </a>
            </div>
            """

        body_style = (
            "font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',"
            "Roboto,sans-serif;margin:0;padding:0;background:#f3f4f6;"
        )
        header_style = (
            "background:linear-gradient(135deg,#2563eb,#7c3aed);"
            "padding:30px;border-radius:16px;margin-bottom:20px;text-align:center;"
        )
        html = f"""<!DOCTYPE html>
<html>
<head><meta charset="utf-8"></head>
<body style="{body_style}">
<div style="max-width:600px;margin:0 auto;padding:20px;">
<div style="{header_style}">
<h1 style="color:#fff;margin:0;font-size:24px;">📰 {category}</h1>
<p style="color:#e0e7ff;margin:8px 0 0 0;font-size:14px;">Your AI-curated news summary</p>
</div>
<div style="background:#fff;border-radius:12px;padding:24px;margin-bottom:20px;">
<p style="color:#374151;font-size:15px;line-height:1.6;margin:0;">{summary}</p>
</div>
<div style="background:#fff;border-radius:12px;padding:24px;">
<h2 style="color:#111827;font-size:20px;margin:0 0 20px 0;">Top Articles</h2>
{articles_html}
</div>
<p style="text-align:center;color:#9ca3af;font-size:12px;margin-top:20px;">
Vector Daily · Curated by AI
</p>
</div>
</body>
</html>"""
        return html
