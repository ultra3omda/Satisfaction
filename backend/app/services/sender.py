"""E-mail sender — Resend in production, stub-logging in dev (no API key)."""
from __future__ import annotations

import logging
from dataclasses import dataclass

from app.core.config import get_settings

logger = logging.getLogger(__name__)


@dataclass
class SendResult:
    success: bool
    provider_id: str | None = None
    error: str | None = None


async def send_email(
    *,
    to: str,
    subject: str,
    html_body: str,
    text_body: str | None = None,
    sender_name: str | None = None,
    sender_email: str | None = None,
) -> SendResult:
    """Send a transactional e-mail via Resend, or log it in dev mode."""
    settings = get_settings()
    from_name = sender_name or settings.resend_from_name
    from_email = sender_email or settings.resend_from_email

    if not settings.email_enabled:
        logger.info(
            "[email-stub] %s → %s | %s (html=%db)",
            from_email, to, subject[:80], len(html_body),
        )
        return SendResult(success=True, provider_id="stub")

    try:
        import resend  # type: ignore
    except ImportError:
        logger.error("resend lib missing — running in stub mode")
        return SendResult(success=True, provider_id="stub-no-lib", error="resend lib missing")

    try:
        import asyncio

        resend.api_key = settings.resend_api_key
        params: dict = {
            "from": f"{from_name} <{from_email}>",
            "to": [to],
            "subject": subject,
            "html": html_body,
        }
        if text_body:
            params["text"] = text_body
        result = await asyncio.to_thread(resend.Emails.send, params)
        provider_id = ""
        if isinstance(result, dict):
            provider_id = result.get("id", "") or ""
        elif hasattr(result, "id"):
            provider_id = getattr(result, "id", "") or ""
        return SendResult(success=True, provider_id=provider_id)
    except Exception as exc:
        logger.exception("Resend send failed")
        return SendResult(success=False, error=str(exc))


def render_invitation_html(
    *,
    contact_name: str | None,
    sender_label: str,
    intro_html: str,
    cta_url: str,
    cta_label: str,
    outro_html: str,
    pixel_url: str,
    unsubscribe_url: str,
) -> tuple[str, str]:
    """Return (html, plain-text) bodies for a survey invitation."""
    greeting = f"Bonjour {contact_name}," if contact_name else "Bonjour,"
    html = f"""\
<!DOCTYPE html>
<html lang="fr"><head><meta charset="utf-8" /></head>
<body style="margin:0;padding:0;background:#f4f6f9;font-family:Arial,sans-serif;color:#222">
  <table width="100%" cellpadding="0" cellspacing="0" border="0">
    <tr><td align="center">
      <table width="600" cellpadding="0" cellspacing="0" border="0"
             style="background:#fff;margin:24px 0;border-radius:8px;overflow:hidden">
        <tr><td style="padding:24px 32px;background:#1F4E79;color:#fff">
          <strong style="font-size:18px">{sender_label}</strong>
        </td></tr>
        <tr><td style="padding:24px 32px;line-height:1.55">
          <p>{greeting}</p>
          {intro_html}
          <p style="text-align:center;margin:32px 0">
            <a href="{cta_url}"
               style="background:#1F4E79;color:#fff;padding:12px 28px;
                      text-decoration:none;border-radius:6px;display:inline-block">
              {cta_label}
            </a>
          </p>
          {outro_html}
          <p style="font-size:11px;color:#888;margin-top:32px">
            Vous recevez cet e-mail car votre adresse est référencée dans notre base
            client. Pour ne plus recevoir d'enquête,
            <a href="{unsubscribe_url}" style="color:#888">cliquez ici</a>.
          </p>
        </td></tr>
      </table>
    </td></tr>
  </table>
  <img src="{pixel_url}" width="1" height="1" alt=""
       style="display:block;border:0;width:1px;height:1px" />
</body></html>
"""
    txt = (
        f"{greeting}\n\n"
        "Vous êtes invité(e) à répondre à notre enquête de satisfaction.\n\n"
        f"{cta_url}\n\n"
        f"Pour vous désabonner : {unsubscribe_url}\n"
    )
    return html, txt
