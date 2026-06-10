"""
Salary estimation service.
Uses Groq / Llama 3.3 70B to estimate expected salary ranges in Saudi Arabia
based on the CV's role, experience, and skills.

Results are cached per CV for 24 hours to conserve API quota.
"""
import json
import re
import time
from typing import Dict, Optional

from groq import Groq

from config import settings
from services.jobs import _calc_years_experience  # reuse date parser

# ── Groq client (lazy singleton) ─────────────────────────────────
_groq_client: Groq | None = None
MODEL_NAME = "llama-3.3-70b-versatile"

# ── In-memory cache: cv_id → (expires_at, result_dict) ───────────
_salary_cache: Dict[int, tuple] = {}
_CACHE_TTL = 86_400  # 24 hours — salary data rarely changes


def _get_client() -> Groq:
    global _groq_client
    if _groq_client is None:
        _groq_client = Groq(api_key=settings.GROQ_API_KEY)
    return _groq_client


def _chat(prompt: str) -> str:
    response = _get_client().chat.completions.create(
        model=MODEL_NAME,
        messages=[{"role": "user", "content": prompt}],
        temperature=0.4,  # lower temp for factual salary data
    )
    return response.choices[0].message.content


def _clean_json(text: str) -> str:
    text = text.strip()
    text = re.sub(r"^```(?:json)?\s*", "", text)
    text = re.sub(r"\s*```$", "", text)
    return text.strip()


def estimate_salary(cv_data: dict, cv_id: Optional[int] = None) -> Dict:
    """
    Return a salary estimate dict:
      {min_sar, median_sar, max_sar, explanation}
    All SAR figures are monthly, in Saudi Riyals.

    Results are cached per cv_id for 24 hours.
    """
    # ── Cache lookup ─────────────────────────────────────────────
    if cv_id is not None:
        now = time.time()
        cached = _salary_cache.get(cv_id)
        if cached and now < cached[0]:
            return cached[1]

    # ── Build prompt ─────────────────────────────────────────────
    personal   = cv_data.get("personal", {})
    title      = personal.get("professional_title", "")
    location   = personal.get("location", "Saudi Arabia")

    # Use proper date-based years calculation
    experience = cv_data.get("experience", [])
    years_exp  = _calc_years_experience(experience) or len(experience)

    # Skills summary
    skills_data = cv_data.get("skills", {})
    if isinstance(skills_data, dict):
        tech       = skills_data.get("technical", [])[:6]
        tools      = skills_data.get("tools", [])[:4]
        all_skills = tech + tools
    else:
        all_skills = []

    # Education level
    education = cv_data.get("education", [])
    edu_level = education[0].get("degree", "") if education else ""

    skills_text = ", ".join(all_skills) if all_skills else "general software skills"

    prompt = f"""
You are a compensation expert for the Saudi Arabian job market.

Based on the following candidate profile, estimate the **monthly salary range** in Saudi Riyals (SAR) for this candidate if they were to work in Saudi Arabia.

Candidate profile:
- Job title / role: {title or "Software Developer"}
- Location context: {location}
- Years of experience: {years_exp}
- Key skills: {skills_text}
- Highest education: {edu_level or "Bachelor's degree"}

Instructions:
- Provide realistic 2025 Saudi Arabia market figures
- Account for the specific skills and experience level
- Consider both private sector and corporate rates in KSA
- Return ONLY a JSON object — no explanation outside the JSON, no markdown fences

Return format (monthly SAR):
{{
  "min_sar": <integer>,
  "median_sar": <integer>,
  "max_sar": <integer>,
  "explanation": "<2-3 sentences explaining the estimate>"
}}
"""
    raw = _chat(prompt)
    try:
        data = json.loads(_clean_json(raw))
    except (json.JSONDecodeError, ValueError):
        data = {}

    result = {
        "min_sar":     int(data.get("min_sar", 0)),
        "median_sar":  int(data.get("median_sar", 0)),
        "max_sar":     int(data.get("max_sar", 0)),
        "explanation": str(data.get("explanation", "")),
    }

    # ── Cache result ─────────────────────────────────────────────
    if cv_id is not None:
        _salary_cache[cv_id] = (time.time() + _CACHE_TTL, result)

    return result
