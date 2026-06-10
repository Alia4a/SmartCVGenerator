"""
Resend Email Sender
===================
Sends application emails with a CV PDF attached.

Free tier: 3,000 emails/month.
Sandbox sender onboarding@resend.dev works without domain verification.
"""
import base64

import resend

from config import settings


def send_application(
    recipient_email: str,
    recipient_name: str,
    subject: str,
    body_html: str,
    pdf_bytes: bytes,
    cv_filename: str = "CV.pdf",
) -> bool:
    """
    Send one application email with the CV PDF attached.
    Returns True on success.

    Raises:
        ValueError  — RESEND_API_KEY not set
        RuntimeError — Resend API error
    """
    if not settings.RESEND_API_KEY:
        raise ValueError(
            "RESEND_API_KEY is not set in .env. "
            "Sign up free at resend.com → API Keys → Create API Key."
        )

    resend.api_key = settings.RESEND_API_KEY

    pdf_b64 = base64.b64encode(pdf_bytes).decode()

    try:
        resend.Emails.send({
            "from":        "SmartCV <onboarding@resend.dev>",
            "to":          [recipient_email],
            "subject":     subject,
            "html":        body_html,
            "attachments": [{"filename": cv_filename, "content": pdf_b64}],
        })
        return True
    except Exception as e:
        raise RuntimeError(f"Resend error: {e}")
