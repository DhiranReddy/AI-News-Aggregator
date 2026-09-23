"""Email notifier for sending digests via SMTP."""

# ruff: noqa: E501  -- inline-styled HTML email markup can't wrap sensibly

import html
import logging
from datetime import datetime, timezone
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from email.utils import formataddr
from typing import Optional

import aiosmtplib

from src.config import config
from src.notifiers.base import BaseNotifier, digest_sections, strip_html
from src.retry import async_retry

logger = logging.getLogger(__name__)

SMTP_TIMEOUT_SECONDS = 15


def apply_sender(message: MIMEMultipart) -> None:
    """Set From (with a display name) and Reply-To on an outgoing message."""
    address = config.email.from_email or ""
    name = config.email.from_name
    message["From"] = formataddr((name, address)) if name and address else address
    if config.email.reply_to:
        message["Reply-To"] = config.email.reply_to


# Web app theme (frontend/src/index.css) as inline, email-safe values.
# Web fonts load in Apple Mail/iOS; Gmail and Outlook use the fallbacks.
PAPER = "#f5f1eb"
INK = "#101828"
NAVY = "#0f172a"
ACID = "#dce8a8"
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
TABLE = 'role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0"'
SPACER = '<tr><td height="20" style="font-size:0;line-height:0;">&nbsp;</td></tr>'


def _plain(value: object) -> str:
    """Feed text -> tag-free, whitespace-collapsed plain text."""
    return " ".join(strip_html(value).split())


def _esc(value: object) -> str:
    return html.escape(_plain(value))


def _safe_url(value: object) -> str:
    """Only http(s) links from feeds make it into href/src attributes."""
    url = strip_html(value)
    return html.escape(url) if url.lower().startswith(("http://", "https://")) else ""


def _short_date(value: object) -> str:
    try:
        return datetime.fromisoformat(str(value)).strftime("%d %b").upper()
    except ValueError:
        return ""


def _plural(count: int, one: str, many: str) -> str:
    return f"{count} {one if count == 1 else many}"


def _story_html(index: int, article: dict, last: bool, lead: bool) -> str:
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
    # A fallback summary carries a default score, not a real match.
    pill = (
        f'<span style="display:inline-block;padding:5px 9px;border:1px solid #cdd6b8;'
        f"background:#edf2df;border-radius:999px;font:500 10px/1 {MONO};"
        f'letter-spacing:1px;color:#3c5a2a;">{score}% MATCH</span>'
        if score and not article.get("is_fallback")
        else ""
    )

    image = _safe_url(article.get("image_url")) if lead else ""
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
  <table {TABLE}><tr>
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


def _section_html(number: int, total: int, section: dict) -> str:
    articles = section.get("articles", [])
    summary = _esc(section.get("summary"))
    kicker = f"TOPIC {number:02d} / {total:02d}" if total > 1 else "TOP STORIES"
    brief = (
        f'<div style="margin:0 0 22px;padding:16px 18px;background:#edf2df;border-left:3px solid #30551d;border-radius:0 12px 12px 0;">'
        f'<div style="font:500 10px/1 {MONO};letter-spacing:2px;color:#30551d;">THE BRIEF</div>'
        f'<p style="margin:10px 0 0;font:400 15px/1.65 {SANS};color:{INK};">{summary}</p></div>'
        if summary
        else ""
    )
    stories = "".join(
        _story_html(i, article, last=i == len(articles) - 1, lead=number == 1 and i == 0)
        for i, article in enumerate(articles)
    )
    return f"""{SPACER}
<tr><td bgcolor="#ffffff" class="px" style="background:#ffffff;border:1px solid {LINE};border-radius:18px;padding:30px 32px 6px;">
  <table {TABLE}><tr>
    <td style="font:500 10px/1 {MONO};letter-spacing:2px;color:{ORANGE};">{kicker}</td>
    <td align="right" style="font:400 10px/1 {MONO};letter-spacing:1.5px;color:{META};">{len(articles):02d} PICKS</td>
  </tr></table>
  <h2 style="margin:12px 0 20px;font:700 30px/1.08 {SANS};letter-spacing:-1.5px;color:{INK};">{_esc(section.get("category")) or "News"}</h2>
  {brief}
  <table {TABLE} style="border-top:1px solid {INK};">
  {stories}
  </table>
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
        """Send a digest or briefing as an HTML email with a plain-text alternative."""
        if not self.is_configured():
            logger.warning("Email notifier is not configured")
            return False, "Email notifier is not configured"

        try:
            message = MIMEMultipart("alternative")
            apply_sender(message)
            message["To"] = ", ".join(self.to_emails)
            message["Subject"] = digest_data.get("title", "Your Vector Daily briefing")

            # Order matters: clients show the last part they can render.
            message.attach(MIMEText(self._build_text(digest_data), "plain", "utf-8"))
            message.attach(MIMEText(self._build_html(digest_data), "html", "utf-8"))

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
            timeout=SMTP_TIMEOUT_SECONDS,
        )

    def _build_text(self, digest_data: dict) -> str:
        """Plain-text version for text-only clients (and better spam scores)."""
        lines = ["VECTOR / DAILY", _plain(digest_data.get("title")) or "Your briefing", ""]
        for section in digest_sections(digest_data):
            lines.append(f"== {_plain(section.get('category')) or 'News'} ==")
            if summary := _plain(section.get("summary")):
                lines.append(summary)
            lines.append("")
            for i, article in enumerate(section.get("articles", []), 1):
                lines.append(f"{i}. {_plain(article.get('title')) or 'Untitled'}")
                lines.append(f"   {_plain(article.get('source_name')) or 'Unknown'}")
                if ai_summary := _plain(article.get("ai_summary")):
                    lines.append(f"   {ai_summary}")
                lines.extend([f"   {strip_html(article.get('url'))}", ""])
        lines.append("Curated by AI · Vector Daily")
        return "\n".join(lines)

    def _build_html(self, digest_data: dict) -> str:
        """Build the email, styled like the web app (table layout, inline CSS)."""
        sections = digest_sections(digest_data)
        articles = [article for section in sections for article in section.get("articles", [])]
        topics = [_esc(section.get("category")) or "News" for section in sections]
        stories = _plural(len(articles), "story", "stories")
        sources = _plural(
            len({_plain(a.get("source_name")) for a in articles} - {""}), "source", "sources"
        )
        today = datetime.now(timezone.utc).strftime("%a · %d %b %Y").upper()
        accent = f'<span style="font-family:{SERIF};font-weight:400;font-style:italic;letter-spacing:-1px;color:{ACID};">'

        if len(sections) > 1:
            headline = f"Today's {accent}briefing.</span>"
            subline = f"{stories} across {len(sections)} topics from {sources}."
            topic_line = (
                f'<div style="margin:18px 0 0;font:400 10px/1.8 {MONO};letter-spacing:1.5px;text-transform:uppercase;color:#8d9bb1;">'
                f"{' &middot; '.join(topics)}</div>"
            )
        else:
            headline = f"Today in {accent}{topics[0]}.</span>"
            subline = f"{stories} from {sources}, ranked for what you follow."
            topic_line = ""

        first_summary = next((_plain(s.get("summary")) for s in sections if s.get("summary")), "")
        preheader = html.escape(first_summary[:140]) or f"{stories} on {', '.join(topics)}"
        body = "".join(_section_html(i, len(sections), s) for i, s in enumerate(sections, 1))

        return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="color-scheme" content="light">
<meta name="supported-color-schemes" content="light">
<title>Vector Daily</title>
<link href="{html.escape(FONTS_URL)}" rel="stylesheet">
<style>{RESPONSIVE_CSS}</style>
</head>
<body style="margin:0;padding:0;background:{PAPER};">
<div style="display:none;max-height:0;overflow:hidden;mso-hide:all;">{preheader}</div>
<table {TABLE} bgcolor="{PAPER}" style="background:{PAPER};">
<tr><td align="center" style="padding:28px 12px 40px;">
<table role="presentation" width="600" cellpadding="0" cellspacing="0" border="0" style="width:100%;max-width:600px;">

<tr><td style="padding:0 4px 14px;">
  <table {TABLE}><tr>
    <td style="font:500 11px/1 {MONO};letter-spacing:2px;color:{INK};"><span style="color:{ORANGE};">&#9673;</span> VECTOR / DAILY</td>
    <td align="right" style="font:400 10px/1 {MONO};letter-spacing:1.5px;color:{META};">{today}</td>
  </tr></table>
</td></tr>

<tr><td bgcolor="{NAVY}" class="px" style="background:{NAVY};border-radius:18px;padding:40px 32px 36px;">
  <div style="font:500 10px/1 {MONO};letter-spacing:2px;color:{ACID};">&#9679;&nbsp; YOUR DAILY AI BRIEFING</div>
  <h1 class="h1" style="margin:18px 0 14px;font:700 46px/1.02 {SANS};letter-spacing:-2.5px;color:#f6f6f3;">{headline}</h1>
  <p style="margin:0;font:400 15px/1.6 {SANS};color:#b6c0d0;">{subline}</p>
  {topic_line}
</td></tr>
{body}
{SPACER}
<tr><td bgcolor="{NAVY}" class="px" style="background:{NAVY};border-radius:18px;padding:24px 32px;">
  <table {TABLE}><tr>
    <td style="font:500 11px/1 {MONO};letter-spacing:2px;color:#eef0f4;"><span style="color:{ACID};">&#9673;</span> VECTOR / DAILY</td>
    <td align="right" style="font:400 10px/1 {MONO};letter-spacing:1.5px;color:#76839b;">CURATED BY AI</td>
  </tr></table>
  <p style="margin:14px 0 0;font:400 12px/1.6 {SANS};color:#8d9bb1;">You're receiving this because these topics are tracked in your Vector Daily briefing.</p>
</td></tr>

</table>
</td></tr>
</table>
</body>
</html>"""
