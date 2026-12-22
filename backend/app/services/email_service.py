from email.message import EmailMessage
import logging
import smtplib
import httpx

from app.core.config import settings

logger = logging.getLogger(__name__)


def validate_email_config_for_startup() -> None:
    """Refuse to start in production if EMAIL_PROVIDER=console."""
    env = (settings.APP_ENV or "").strip().lower()
    provider = (settings.EMAIL_PROVIDER or "").strip().lower()
    if env in ("production", "prod") and provider == "console":
        raise RuntimeError(
            "EMAIL_PROVIDER=console is not allowed in production. "
            "Set EMAIL_PROVIDER to 'brevo', 'resend', or 'smtp' with valid credentials."
        )


def _build_otp_email_content(otp_code: str, name: str = "") -> tuple[str, str, str]:
    greeting = f"Hi {name.strip()}," if name and name.strip() else "Hi,"
    expire_mins = settings.OTP_EXPIRE_MINUTES
    subject = f"Your Nexora AI verification code: {otp_code}"
    text_body = (
        f"{greeting}\n\n"
        f"Your Nexora AI email verification code is: {otp_code}\n\n"
        f"This code expires in {expire_mins} minutes. Do not share it with anyone.\n"
        f"If you did not request this code, you can safely ignore this email.\n"
    )
    html_body = f"""
    <div style="font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif; max-width: 480px; margin: 0 auto; padding: 24px; background: #0b0d17; color: #e2e8f0; border-radius: 16px; border: 1px solid #1e2438;">
        <div style="font-size: 12px; letter-spacing: 0.18em; color: #9d8bff; font-weight: 700; margin-bottom: 12px;">NEXORA AI</div>
        <h2 style="margin: 0 0 12px; color: #ffffff; font-size: 20px;">Verify your email address</h2>
        <p style="margin: 0 0 20px; color: #94a3b8; font-size: 14px; line-height: 1.5;">{greeting}<br/>Enter the 6-digit code below to complete your sign-up:</p>
        <div style="text-align: center; padding: 16px; background: rgba(139, 92, 246, 0.12); border: 1px solid rgba(139, 92, 246, 0.35); border-radius: 12px; letter-spacing: 8px; font-size: 32px; font-weight: 700; color: #ffffff; margin-bottom: 20px;">
            {otp_code}
        </div>
        <p style="margin: 0; color: #64748b; font-size: 12px; line-height: 1.5;">This code expires in {expire_mins} minutes. Never share this code with anyone. If you did not request this, you can safely ignore this email.</p>
    </div>
    """
    return subject, text_body, html_body


def _send_via_brevo(to_email: str, subject: str, text_body: str, html_body: str) -> None:
    if not settings.BREVO_API_KEY:
        raise RuntimeError("BREVO_API_KEY is not configured.")
    sender_email = (settings.EMAIL_FROM or "").strip()
    if not sender_email:
        raise RuntimeError("EMAIL_FROM is not configured for Brevo.")

    payload = {
        "sender": {
            "name": settings.EMAIL_FROM_NAME or "Nexora AI",
            "email": sender_email,
        },
        "to": [{"email": to_email}],
        "subject": subject,
        "textContent": text_body,
        "htmlContent": html_body,
    }
    headers = {
        "api-key": settings.BREVO_API_KEY,
        "Content-Type": "application/json",
        "Accept": "application/json",
    }
    response = httpx.post(
        "https://api.brevo.com/v3/smtp/email",
        json=payload,
        headers=headers,
        timeout=15.0,
    )
    if response.status_code >= 400:
        raise RuntimeError(f"Brevo email delivery failed (HTTP {response.status_code}).")


def _send_via_resend(to_email: str, subject: str, text_body: str, html_body: str) -> None:
    if not settings.RESEND_API_KEY:
        raise RuntimeError("RESEND_API_KEY is not configured.")
    sender_email = (settings.EMAIL_FROM or "").strip()
    if not sender_email:
        raise RuntimeError("EMAIL_FROM is not configured for Resend.")
    sender = f"{settings.EMAIL_FROM_NAME} <{sender_email}>" if settings.EMAIL_FROM_NAME else sender_email

    payload = {
        "from": sender,
        "to": [to_email],
        "subject": subject,
        "text": text_body,
        "html": html_body,
    }
    headers = {
        "Authorization": f"Bearer {settings.RESEND_API_KEY}",
        "Content-Type": "application/json",
    }
    response = httpx.post(
        "https://api.resend.com/emails",
        json=payload,
        headers=headers,
        timeout=15.0,
    )
    if response.status_code >= 400:
        raise RuntimeError(f"Resend email delivery failed (HTTP {response.status_code}).")


def _send_via_smtp(to_email: str, subject: str, text_body: str, html_body: str) -> None:
    if not settings.SMTP_USER or not settings.SMTP_PASSWORD:
        raise RuntimeError("SMTP_USER and SMTP_PASSWORD must be configured.")
    sender_email = (settings.EMAIL_FROM or settings.SMTP_USER).strip()

    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = f"{settings.EMAIL_FROM_NAME} <{sender_email}>" if settings.EMAIL_FROM_NAME else sender_email
    msg["To"] = to_email
    msg.set_content(text_body)
    msg.add_alternative(html_body, subtype="html")

    if int(settings.SMTP_PORT) == 465:
        with smtplib.SMTP_SSL(settings.SMTP_HOST, int(settings.SMTP_PORT), timeout=15) as server:
            server.login(settings.SMTP_USER, settings.SMTP_PASSWORD)
            server.send_message(msg)
    else:
        with smtplib.SMTP(settings.SMTP_HOST, int(settings.SMTP_PORT), timeout=15) as server:
            server.ehlo()
            server.starttls()
            server.ehlo()
            server.login(settings.SMTP_USER, settings.SMTP_PASSWORD)
            server.send_message(msg)


def send_otp_email(to_email: str, otp_code: str, name: str = "") -> None:
    provider = (settings.EMAIL_PROVIDER or "console").strip().lower()
    env = (settings.APP_ENV or "").strip().lower()

    if provider == "console":
        if env in ("production", "prod"):
            raise RuntimeError("EMAIL_PROVIDER=console is not allowed in production.")
        logger.info("[DEV EMAIL OTP] to=%s otp=%s", to_email, otp_code)
        print(f"[DEV EMAIL OTP] to={to_email} otp={otp_code}", flush=True)
        return

    subject, text_body, html_body = _build_otp_email_content(otp_code, name=name)

    if provider == "brevo":
        _send_via_brevo(to_email, subject, text_body, html_body)
    elif provider == "resend":
        _send_via_resend(to_email, subject, text_body, html_body)
    elif provider == "smtp":
        _send_via_smtp(to_email, subject, text_body, html_body)
    else:
        raise RuntimeError(f"Unsupported EMAIL_PROVIDER: {provider}")
