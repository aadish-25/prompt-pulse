"""
Sending email through Resend (https://resend.com).

Set RESEND_API_KEY and EMAIL_FROM (e.g. "PromptPulse <alerts@yourdomain.com>",
on a domain verified in Resend). APP_BASE_URL is the site address used in links.
Without them, email features stay off and the UI says "coming soon".
"""
import html
import os

import httpx

from app.logger import logger


def is_configured() -> bool:
    return bool(os.environ.get("RESEND_API_KEY", "").strip() and os.environ.get("EMAIL_FROM", "").strip())


def app_url(path: str = "") -> str:
    base = os.environ.get("APP_BASE_URL", "").strip().rstrip("/") or "http://localhost:5173"
    return base + path


def send(to: str, subject: str, text: str, html_body: str | None = None, sender: str | None = None) -> bool:
    """Sends one email. Returns False (and logs) instead of raising, so a mail outage
    never breaks the request or run that triggered it.

    `sender` lets the owner's own status email go out without EMAIL_FROM, which
    would also switch on emails to other users (see services/status_report.py)."""
    if not to or not os.environ.get("RESEND_API_KEY", "").strip():
        return False
    if sender is None and not is_configured():
        return False
    try:
        response = httpx.post(
            "https://api.resend.com/emails",
            headers={"Authorization": f"Bearer {os.environ['RESEND_API_KEY'].strip()}"},
            json={
                "from": sender or os.environ["EMAIL_FROM"].strip(),
                "to": [to],
                "subject": subject,
                "text": text,
                "html": html_body or f"<p>{html.escape(text).replace(chr(10), '<br>')}</p>",
            },
            timeout=15.0,
        )
        if response.status_code >= 400:
            logger.error(f"[EMAIL] Resend rejected '{subject}': {response.status_code} {response.text[:200]}")
            return False
        return True
    except httpx.HTTPError as exc:
        logger.error(f"[EMAIL] Sending '{subject}' failed: {exc}")
        return False


def layout(heading: str, paragraphs: list[str], button: tuple[str, str] | None = None) -> str:
    """A plain, readable HTML email. Inputs are escaped here."""
    body = "".join(f'<p style="margin:0 0 14px">{html.escape(p)}</p>' for p in paragraphs)
    if button:
        label, href = button
        body += (
            f'<p style="margin:22px 0"><a href="{html.escape(href, quote=True)}" '
            'style="background:#2f6b5a;color:#fff;padding:10px 16px;border-radius:8px;text-decoration:none;'
            f'display:inline-block">{html.escape(label)}</a></p>'
        )
    return (
        '<div style="font-family:-apple-system,Segoe UI,Roboto,sans-serif;font-size:15px;line-height:1.5;'
        'color:#1d2420;max-width:520px;margin:0 auto;padding:24px">'
        f'<h1 style="font-size:19px;margin:0 0 16px">{html.escape(heading)}</h1>{body}'
        '<p style="margin:28px 0 0;color:#6b736e;font-size:13px">PromptPulse</p></div>'
    )
