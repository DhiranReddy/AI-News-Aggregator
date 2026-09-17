"""Email notifier for sending digests via SMTP."""

# ruff: noqa: E501  -- inline-styled HTML email markup can't wrap sensibly

import html
import logging
from datetime import datetime, timezone
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from typing import Optional

import aiosmtplib

from src.config import config
from src.notifiers.base import BaseNotifier, strip_html
from src.retry import async_retry

logger = logging.getLogger(__name__)

# Web app theme (frontend/src/index.css) as inline, email-safe values.
# Web fonts load in Apple Mail/iOS; Gmail and Outlook use the fallbacks.
PAPER = "#f5f1eb"
INK = "#101828"
NAVY = "#0f172a"
ACID = "#dce8a8"
LIME = "#d9e7b6"
ORANGE = "#e6592b"
LINE = "#d9d2c8"
MUTED = "#475467"
META = "#768092"
SANS = "'DM Sans',Helvetica,Arial,sans-serif"
SERIF = "'Instrument Serif',Georgia,'Times New Roman',serif"
MONO = "'DM Mono',Menlo,Consolas,monospace"

FONTS_URL = (
    "https://fonts.googleapis.com/css2?family=DM+Mono:wght@400;500"
    "&family=DM+Sans:wght@400;500;700&family=Instrument+Serif:ital@0;1&display=swap"
)
RESPONSIVE_CSS = (
    "@media (max-width:620px){"
    ".px{padding-left:20px!important;padding-right:20px!important}"
    ".h1{font-size:36px!important;letter-spacing:-1.5px!important}}"
)


def _esc(value: object) -> str:
    """Feed text -> plain, whitespace-collapsed, HTML-escaped."""
    return html.escape(" ".join(strip_html(value).split()))


def _safe_url(value: object) -> str:
    """Only http(s) links from feeds make it into href/src attributes."""
    url = strip_html(value)
    return html.escape(url) if url.lower().startswith(("http://", "https://")) else ""


def _short_date(value: object) -> str:
    try:
        return datetime.fromisoformat(str(value)).strftime("%d %b").upper()
    except ValueError:
        return ""


def _story_html(index: int, article: dict, last: bool) -> str:
    url = _safe_url(article.get("url")) or "#"
    title = _esc(article.get("title")) or "Untitled"
    ai_summary = _esc(article.get("ai_summary"))

    meta = [f'<span style="color:{ORANGE};">{_esc(article.get("source_name")) or "Unknown"}</span>']
    if date := _short_date(article.get("published_at")):
        meta.append(date)
    if author := _esc(article.get("author")):
        meta.append(f"By {author}")

    try:
        score = round(float(article.get("relevance_score") or 0) * 100)
    except (TypeError, ValueError):
        score = 0
    pill = (
        f'<span style="display:inline-block;padding:5px 9px;border:1px solid #cdd6b8;'
        f"background:#edf2df;border-radius:999px;font:500 10px/1 {MONO};"
        f'letter-spacing:1px;color:#3c5a2a;">{score}% MATCH</span>'
        if score
        else ""
    )

    image = _safe_url(article.get("image_url")) if index == 0 else ""
    image_html = (
        f'<a href="{url}"><img src="{image}" alt="" width="534" style="display:block;'
        f'width:100%;max-width:534px;height:auto;border:0;border-radius:12px;margin:16px 0 0;"></a>'
        if image
        else ""
    )
    summary_html = (
        f'<p style="margin:0 0 16px;font:400 14px/1.65 {SANS};color:{MUTED};">{ai_summary}</p>'
        if ai_summary
        else ""
    )
    border = "" if last else f"border-bottom:1px solid {LINE};"

    return f"""
<tr><td style="padding:24px 0;{border}">
  <table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0"><tr>
    <td style="font:500 12px/1 {MONO};color:{ORANGE};">{index + 1:02d}</td>
    <td align="right">{pill}</td>
  </tr></table>
  {image_html}
  <div style="margin:14px 0 0;font:400 10px/1.6 {MONO};letter-spacing:1.2px;text-transform:uppercase;color:{META};">{" &middot; ".join(meta)}</div>
  <h3 style="margin:8px 0 10px;font:700 21px/1.22 {SANS};letter-spacing:-0.6px;">
    <a href="{url}" style="color:{INK};text-decoration:none;">{title}</a>
  </h3>
  {summary_html}
  <a href="{url}" style="display:inline-block;padding-bottom:4px;border-bottom:1px solid {INK};font:700 12px/1 {SANS};color:{INK};text-decoration:none;">Read full article &rarr;</a>
</td></tr>"""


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
        """Build the digest email, styled like the web app (table layout, inline CSS)."""
        category = _esc(digest_data.get("category")) or "News"
        plain_summary = " ".join(strip_html(digest_data.get("summary")).split())
        summary = html.escape(plain_summary)
        articles = digest_data.get("articles", [])
        count = len(articles)
        source_count = len({strip_html(a.get("source_name")) for a in articles} - {""})
        today = datetime.now(timezone.utc).strftime("%a · %d %b %Y").upper()
        preheader = html.escape(plain_summary[:140]) or f"{count} new stories in {category}"
        stories = "".join(_story_html(i, a, i == count - 1) for i, a in enumerate(articles))
        spacer = '<tr><td height="20" style="font-size:0;line-height:0;">&nbsp;</td></tr>'

        brief = (
            f"""{spacer}
<tr><td bgcolor="{LIME}" class="px" style="background:{LIME};border-top:1px solid {INK};border-bottom:1px solid {INK};padding:22px 32px;">
  <div style="font:500 10px/1 {MONO};letter-spacing:2px;color:#30551d;">THE BRIEF</div>
  <p style="margin:12px 0 0;font:400 16px/1.65 {SANS};color:{INK};">{summary}</p>
</td></tr>"""
            if summary
            else ""
        )

        return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="color-scheme" content="light">
<meta name="supported-color-schemes" content="light">
<title>{category} &middot; Vector Daily</title>
<link href="{html.escape(FONTS_URL)}" rel="stylesheet">
<style>{RESPONSIVE_CSS}</style>
</head>
<body style="margin:0;padding:0;background:{PAPER};">
<div style="display:none;max-height:0;overflow:hidden;mso-hide:all;">{preheader}</div>
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" bgcolor="{PAPER}" style="background:{PAPER};">
<tr><td align="center" style="padding:28px 12px 40px;">
<table role="presentation" width="600" cellpadding="0" cellspacing="0" border="0" style="width:100%;max-width:600px;">

<tr><td style="padding:0 4px 14px;">
  <table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0"><tr>
    <td style="font:500 11px/1 {MONO};letter-spacing:2px;color:{INK};"><span style="color:{ORANGE};">&#9673;</span> VECTOR / DAILY</td>
    <td align="right" style="font:400 10px/1 {MONO};letter-spacing:1.5px;color:{META};">{today}</td>
  </tr></table>
</td></tr>

<tr><td bgcolor="{NAVY}" class="px" style="background:{NAVY};border-radius:18px;padding:40px 32px 36px;">
  <div style="font:500 10px/1 {MONO};letter-spacing:2px;color:{ACID};">&#9679;&nbsp; YOUR DAILY AI BRIEFING</div>
  <h1 class="h1" style="margin:18px 0 14px;font:700 46px/1.02 {SANS};letter-spacing:-2.5px;color:#f6f6f3;">Today in <span style="font-family:{SERIF};font-weight:400;font-style:italic;letter-spacing:-1px;color:{ACID};">{category}.</span></h1>
  <p style="margin:0;font:400 15px/1.6 {SANS};color:#b6c0d0;">{count} {"story" if count == 1 else "stories"} from {source_count} {"source" if source_count == 1 else "sources"}, ranked for what you follow.</p>
</td></tr>
{brief}
{spacer}
<tr><td bgcolor="#ffffff" class="px" style="background:#ffffff;border:1px solid {LINE};border-radius:18px;padding:30px 32px 6px;">
  <table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0"><tr>
    <td style="font:500 10px/1 {MONO};letter-spacing:2px;color:{ORANGE};">TOP STORIES</td>
    <td align="right" style="font:400 10px/1 {MONO};letter-spacing:1.5px;color:{META};">{count:02d} PICKS</td>
  </tr></table>
  <h2 style="margin:12px 0 20px;font:700 30px/1.05 {SANS};letter-spacing:-1.5px;color:{INK};">What <span style="font-family:{SERIF};font-weight:400;font-style:italic;letter-spacing:-0.5px;color:{ORANGE};">matters</span> today</h2>
  <table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="border-top:1px solid {INK};">
  {stories}
  </table>
</td></tr>
{spacer}
<tr><td bgcolor="{NAVY}" class="px" style="background:{NAVY};border-radius:18px;padding:24px 32px;">
  <table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0"><tr>
    <td style="font:500 11px/1 {MONO};letter-spacing:2px;color:#eef0f4;"><span style="color:{ACID};">&#9673;</span> VECTOR / DAILY</td>
    <td align="right" style="font:400 10px/1 {MONO};letter-spacing:1.5px;color:#76839b;">CURATED BY AI</td>
  </tr></table>
  <p style="margin:14px 0 0;font:400 12px/1.6 {SANS};color:#8d9bb1;">You're receiving this because {category} is one of the topics tracked in your Vector Daily briefing.</p>
</td></tr>

</table>
</td></tr>
</table>
</body>
</html>"""
