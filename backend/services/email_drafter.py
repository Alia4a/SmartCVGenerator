"""
Application Email Drafter
=========================
Uses Groq (Llama 3.3 70B) to write a short, professional job application email
tailored to the CV and target company.

Returns {subject, body_html} ready to pass to email_sender.
"""
import json
import re
from typing import Optional

from groq import Groq

from config import settings

_groq_client: Optional[Groq] = None
_MODEL = "llama-3.3-70b-versatile"


def _get_client() -> Groq:
    global _groq_client
    if _groq_client is None:
        _groq_client = Groq(api_key=settings.GROQ_API_KEY)
    return _groq_client


def _clean_json(text: str) -> str:
    text = text.strip()
    match = re.search(r'\{.*\}', text, re.DOTALL)
    return match.group(0) if match else text


def draft_application_email(
    cv_data: dict,
    company: str,
    recipient_name: str,
) -> dict:
    """
    Generate a personalized application email.
    Returns {'subject': str, 'body_html': str}.

    cv_data keys used: personal.first_name, personal.last_name,
                       personal.professional_title, summary.generated_text,
                       skills.technical (list)
    """
    personal = cv_data.get("personal") or {}
    skills   = cv_data.get("skills", {}).get("technical", [])
    summary  = cv_data.get("summary", {}).get("generated_text", "")

    applicant_name  = f"{personal.get('first_name', '')} {personal.get('last_name', '')}".strip()
    title           = personal.get("professional_title", "professional")
    top_skills      = ", ".join(skills[:5]) if skills else "relevant skills"
    greeting        = f"Dear {recipient_name}" if recipient_name else "Dear Hiring Team"

    prompt = f"""
Write a short professional job application email for the following candidate:

Applicant: {applicant_name}
Title: {title}
Top skills: {top_skills}
Summary: {summary[:300] if summary else "Experienced professional seeking new opportunities."}
Target company: {company}
Recipient: {recipient_name or "HR Team"}

Requirements:
- Subject line: punchy, under 60 chars, mentions role/company
- Body: 3-4 sentences max, professional, not generic
- End with a call to action (e.g., "I'd love to discuss further")
- Greeting: {greeting},

Respond ONLY with valid JSON:
{{"subject": "...", "body_html": "<p>...</p><p>...</p><p>...</p>"}}
"""

    try:
        raw = _get_client().chat.completions.create(
            model=_MODEL,
            messages=[{"role": "user", "content": prompt}],
            temperature=0.6,
        ).choices[0].message.content

        data = json.loads(_clean_json(raw))
        return {
            "subject":   str(data.get("subject", f"Application for a position at {company}")),
            "body_html": str(data.get("body_html", f"<p>{greeting},</p><p>Please find my CV attached.</p>")),
        }
    except Exception:
        # Fallback email if Groq fails
        return {
            "subject":   f"Job Application — {title} | {applicant_name}",
            "body_html": (
                f"<p>{greeting},</p>"
                f"<p>My name is {applicant_name}, a {title} with expertise in {top_skills}. "
                f"I am very interested in joining {company} and have attached my CV for your consideration.</p>"
                f"<p>I would welcome the opportunity to discuss how my background aligns with your needs.</p>"
                f"<p>Best regards,<br>{applicant_name}</p>"
            ),
        }
