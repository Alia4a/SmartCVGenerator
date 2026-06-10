"""
AI service (powered by Groq / Llama 3.3 70B).
Handles all LLM calls using a structured, section-by-section pipeline.

Groq free tier: 14,400 requests/day — replaces Gemini's 20 req/day limit.

Prompt design principles for Llama 3.3 70B:
  - Split system (persona + rules) from user (data) for better instruction-following
  - Use response_format={"type":"json_object"} for JSON calls — no markdown fences
  - Low temperature (0.1–0.2) for structured JSON, higher (0.6–0.7) for creative writing
  - Set max_tokens per call to prevent over-generation
  - Use numbered rules, not dash-lists, for clearer hierarchy
  - Explicitly forbid common LLM bad habits (preamble, clichés, restating the question)
"""
import json
import logging
import re
from typing import List, Optional

from groq import Groq

logger = logging.getLogger(__name__)


def _safe_int(val, default: int = 50) -> int:
    """Cast val to int safely; returns default on failure."""
    try:
        return int(float(val))
    except (TypeError, ValueError):
        return default

from config import settings

# ── Client (lazy singleton) ──────────────────────────────────────
_groq_client: Groq | None = None
MODEL_NAME = "llama-3.3-70b-versatile"


def _get_client() -> Groq:
    global _groq_client
    if _groq_client is None:
        _groq_client = Groq(
            api_key=settings.GROQ_API_KEY,
            max_retries=0,          # Fail fast — no silent backoff retries on 429
            timeout=30.0,           # 30s hard limit per API call
        )
    return _groq_client


def _chat(
    user: str,
    system: str = "",
    temperature: float = 0.65,
    max_tokens: int = 1024,
) -> str:
    """General-purpose chat — plain text response."""
    messages = []
    if system:
        messages.append({"role": "system", "content": system})
    messages.append({"role": "user", "content": user})

    response = _get_client().chat.completions.create(
        model=MODEL_NAME,
        messages=messages,
        temperature=temperature,
        max_tokens=max_tokens,
    )
    return response.choices[0].message.content.strip()


def _chat_json(
    user: str,
    system: str = "",
    temperature: float = 0.15,
    max_tokens: int = 800,
) -> dict:
    """
    JSON-mode chat — Groq enforces valid JSON output at the API level.
    The word 'JSON' must appear somewhere in the messages (Groq requirement).
    Returns a parsed dict/list directly.
    """
    messages = []
    if system:
        messages.append({"role": "system", "content": system})
    messages.append({"role": "user", "content": user})

    response = _get_client().chat.completions.create(
        model=MODEL_NAME,
        messages=messages,
        temperature=temperature,
        max_tokens=max_tokens,
        response_format={"type": "json_object"},
    )
    return json.loads(response.choices[0].message.content)


def _clean_json(text: str) -> str:
    """Fallback: strip markdown fences from non-JSON-mode responses."""
    text = text.strip()
    text = re.sub(r"^```(?:json)?\s*", "", text)
    text = re.sub(r"\s*```$", "", text)
    return text.strip()


# ══════════════════════════════════════════════════════════════════
# 1. EXPERIENCE BULLETS
# ══════════════════════════════════════════════════════════════════

def enhance_experience_bullets(
    title: str,
    company: str,
    raw_notes: str,
    tone: str = "professional",
    top_skills: Optional[List[str]] = None,
) -> List[str]:
    """
    Convert rough experience notes into 3-5 ATS-optimised bullet points.

    Uses Groq JSON mode — guaranteed valid JSON, no markdown wrapping.
    """
    skills_hint = (
        f"\nAlso naturally weave in these relevant skills where accurate: {', '.join(top_skills[:5])}."
        if top_skills else ""
    )

    system = (
        "You are a resume writer. You output valid JSON only. "
        "ABSOLUTE RULE: You NEVER invent, estimate, or imply any numbers, percentages, uptime figures, "
        "dollar amounts, timeframes, or performance metrics. "
        "If the candidate's raw notes contain no numbers, your bullet points must contain ZERO numbers. "
        "Violating this rule — for example writing '99% uptime' when the notes only say 'maintained systems' "
        "— is a critical failure. No exceptions."
    )

    user = f"""Transform the raw notes below into 3-5 resume bullet points for a {tone} CV.

Job title: {title}
Company: {company}{skills_hint}

Raw notes:
{raw_notes}

Rules (follow strictly):
1. Begin every bullet with a strong PAST-TENSE action verb (Maintained, Developed, Led, Automated, etc.)
2. NUMBERS: Copy only figures that appear word-for-word in the raw notes. If the notes have no numbers, your bullets have no numbers. No exceptions.
   — BAD (notes say "maintained legacy systems"): "Maintained legacy systems achieving 99% uptime" ← invented figure
   — GOOD (same notes): "Maintained and stabilised legacy systems to ensure continuous service availability"
3. Each bullet must be 12–22 words
4. No filler phrases: "responsible for", "helped with", "worked on", "assisted in"
5. No bullet symbols or numbering — plain strings only
6. Tone: {tone}

Return JSON: {{"bullets": ["bullet one", "bullet two", ...]}}"""

    result = _chat_json(user=user, system=system, temperature=0.1, max_tokens=500)
    bullets = result.get("bullets", [])
    return bullets if isinstance(bullets, list) else []


# ══════════════════════════════════════════════════════════════════
# 2. PROFESSIONAL SUMMARY
# ══════════════════════════════════════════════════════════════════

def generate_professional_summary(
    expertise: str,
    career_goal: Optional[str],
    extra_context: Optional[str],
    experience_titles: List[str],
    tone: str = "professional",
    education_level: Optional[str] = None,
) -> str:
    """
    Generate a 2-3 sentence professional summary paragraph.
    """
    titles_text = ", ".join(experience_titles) if experience_titles else "various roles"
    edu_line = f"\nHighest education: {education_level}" if education_level else ""

    system = (
        "You are an elite resume writer. You craft powerful professional summaries that pass ATS screening "
        "and impress human recruiters. You write in a confident, third-person implied voice (no 'I', no subject). "
        "You NEVER add preamble, sign-offs, or commentary — output only the summary paragraph."
    )

    user = f"""Write a 2–3 sentence professional summary for a resume.

Expertise / focus areas: {expertise}
Past roles: {titles_text}
Career goal: {career_goal or "advance in their field"}{edu_line}
Additional context: {extra_context or "none"}
Tone: {tone}

Rules (follow strictly):
1. Exactly 2–3 sentences — no more, no less
2. Open with the candidate's strongest, most concrete value proposition
3. Mention years of experience or seniority level if inferable
4. Do NOT use: "I", the candidate's name, "Seeking", "Looking for", "Passionate about"
5. Do NOT use clichés: "results-driven", "team player", "hard-working", "self-starter", "dynamic"
6. No markdown, no bullet points, no headers
7. Plain text paragraph only"""

    return _chat(user=user, system=system, temperature=0.6, max_tokens=200)


# ══════════════════════════════════════════════════════════════════
# 3. FULL CV GENERATION PIPELINE
# ══════════════════════════════════════════════════════════════════

def generate_full_cv(cv_data: dict) -> dict:
    """
    Run the full section-by-section generation pipeline on a CV dict.
    Returns an updated cv_data dict with AI-enhanced content.

    Pipeline:
      1. Enhance each experience entry's bullets (with skills context)
      2. Generate professional summary (with education context)
    """
    tone = cv_data.get("tone", "professional")
    updated = dict(cv_data)

    # Top skills for keyword alignment in bullets
    skills_data = cv_data.get("skills", {})
    top_skills: List[str] = []
    if isinstance(skills_data, dict):
        top_skills = (skills_data.get("technical", []) + skills_data.get("tools", []))[:6]

    # Education level for summary context
    education = cv_data.get("education", [])
    edu_level = education[0].get("degree", "") if education else ""

    # ── Step 1: Enhance experience bullets ──────────────────────
    enhanced_experience = []
    experience_titles = []

    for entry in cv_data.get("experience", []):
        title     = entry.get("title", "")
        company   = entry.get("company", "")
        raw_notes = entry.get("raw_notes", "")
        experience_titles.append(title)

        if raw_notes and raw_notes.strip():
            try:
                bullets = enhance_experience_bullets(
                    title=title,
                    company=company,
                    raw_notes=raw_notes,
                    tone=tone,
                    top_skills=top_skills,
                )
            except Exception as e:
                logger.warning("Bullet enhancement failed for '%s' at '%s': %s", title, company, e)
                # Fallback: split raw notes on sentence boundaries
                bullets = [s.strip() for s in re.split(r"[.;]", raw_notes) if s.strip()]
        else:
            bullets = entry.get("bullets", [])

        enhanced_experience.append({**entry, "bullets": bullets})

    updated["experience"] = enhanced_experience

    # ── Step 2: Generate professional summary ───────────────────
    summary_block  = cv_data.get("summary", {})
    user_expertise = summary_block.get("user_input", "")
    career_goal    = summary_block.get("career_goal", "")
    extra_context  = summary_block.get("extra_context", "")

    if user_expertise or experience_titles:
        try:
            generated_text = generate_professional_summary(
                expertise=user_expertise or ", ".join(top_skills) or "software development",
                career_goal=career_goal,
                extra_context=extra_context,
                experience_titles=experience_titles,
                tone=tone,
                education_level=edu_level or None,
            )
        except Exception as e:
            logger.warning("Summary generation failed: %s", e)
            generated_text = summary_block.get("generated_text", "")

        updated["summary"] = {**summary_block, "generated_text": generated_text}

    return updated


# ══════════════════════════════════════════════════════════════════
# 4. COVER LETTER GENERATION
# ══════════════════════════════════════════════════════════════════

def generate_cover_letter(
    cv_data: dict,
    job_description: str,
    tone: str = "professional",
) -> str:
    """
    Generate a tailored cover letter based on the user's CV and a job description.
    Returns 3-4 paragraphs of plain text.
    """
    personal     = cv_data.get("personal", {})
    name         = cv_data.get("_full_name", "")
    title        = personal.get("professional_title", "")
    location     = personal.get("location", "Saudi Arabia")

    # Experience highlights (top 3 — prefer enhanced bullets)
    experience = cv_data.get("experience", [])
    exp_lines  = []
    for e in experience[:3]:
        bullets = e.get("bullets") or []
        raw     = e.get("raw_notes", "")
        snippet = bullets[0] if bullets else (raw[:120] if raw else "")
        if snippet:
            exp_lines.append(f"- {e.get('title','')} at {e.get('company','')}: {snippet}")
    exp_text = "\n".join(exp_lines) if exp_lines else "No prior experience listed."

    # Skills (top technical + top soft)
    skills_data = cv_data.get("skills", {})
    if isinstance(skills_data, dict):
        tech  = skills_data.get("technical", [])[:5]
        soft  = skills_data.get("soft", [])[:2]
        tools = skills_data.get("tools", [])[:3]
        skills_text = ", ".join(tech + tools + soft)
    else:
        skills_text = "various technical skills"

    # Generated summary (preferred) or user input
    summary_obj  = cv_data.get("summary", {})
    summary_text = summary_obj.get("generated_text", "") or summary_obj.get("user_input", "")

    system = (
        "You are a professional cover letter writer with deep knowledge of the Saudi Arabian job market. "
        "You write compelling, tailored letters that get candidates interviews. "
        "You output ONLY the letter body — no preamble, no 'Sure!', no sign-off commentary, no markdown."
    )

    user = f"""Write a tailored cover letter for the job below.

CANDIDATE:
- Name: {name or "the applicant"}
- Current/target role: {title or "professional"}
- Location: {location}
- Key skills: {skills_text or "various technical skills"}
- Professional summary: {summary_text or "Experienced professional"}
- Top experience:
{exp_text}

JOB DESCRIPTION:
{job_description[:1500]}

STRUCTURE (follow exactly):
1. Paragraph 1 — Compelling opening: express genuine enthusiasm for THIS specific role and company (not generic)
2. Paragraph 2 — Match 2-3 concrete achievements or skills directly to the job requirements
3. Paragraph 3 — Connect the candidate's background to the company's specific goals or challenges
4. Paragraph 4 — Confident call to action requesting an interview

RULES:
- Tone: {tone}
- Write in first person
- 250–350 words total
- Do NOT start with "I am writing to apply" or "I am excited to apply"
- Do NOT include "Dear Hiring Manager", dates, address headers, or signature
- Do NOT use bullet points inside the letter
- No markdown, no headers, no bold/italic"""

    return _chat(user=user, system=system, temperature=0.65, max_tokens=700)


# ══════════════════════════════════════════════════════════════════
# 5. SKILLS GAP ANALYSIS
# ══════════════════════════════════════════════════════════════════

def analyze_skills_gap(cv_data: dict, target_job_title: str) -> dict:
    """
    Compare the candidate's CV skills against what the target role requires
    in the Saudi job market. Returns:
      - matched_skills      : CV skills already relevant to the role
      - missing_critical_skills : gaps ranked by priority (1 = most critical)
      - nice_to_have_skills : bonus skills that would strengthen the application
      - readiness_percentage : 0–100 estimate of role readiness
      - summary             : 2-3 sentence coaching paragraph
    """
    skills_data  = cv_data.get("skills", {})
    technical    = skills_data.get("technical", []) if isinstance(skills_data, dict) else []
    soft         = skills_data.get("soft",      []) if isinstance(skills_data, dict) else []
    tools        = skills_data.get("tools",     []) if isinstance(skills_data, dict) else []
    languages    = skills_data.get("languages", []) if isinstance(skills_data, dict) else []

    experience   = cv_data.get("experience", [])
    exp_titles   = [e.get("title", "") for e in experience if e.get("title")]

    education    = cv_data.get("education", [])
    edu_level    = education[0].get("degree", "") if education else ""

    system = (
        "You are a senior career coach and hiring consultant specializing in the Saudi Arabian job market. "
        "You have deep knowledge of what employers in Saudi Arabia seek, including Vision 2030 "
        "digital-transformation initiatives and local market hiring trends. "
        "You analyze skill gaps objectively and rank missing skills by their real impact on hiring chances. "
        "Return valid JSON only — no commentary outside the JSON object."
    )

    user = f"""Analyze the skills gap between the candidate below and the target job title in the Saudi job market.

TARGET JOB TITLE: {target_job_title}

CANDIDATE PROFILE:
- Technical skills : {', '.join(technical) or 'none listed'}
- Tools & platforms: {', '.join(tools)     or 'none listed'}
- Soft skills      : {', '.join(soft)       or 'none listed'}
- Languages        : {', '.join(languages)  or 'none listed'}
- Experience titles: {', '.join(exp_titles) or 'none'}
- Education        : {edu_level             or 'not specified'}

Return ONLY this JSON structure (no extra keys, no markdown):
{{
  "matched_skills": ["skill1", "skill2"],
  "missing_critical_skills": [
    {{"skill": "...", "priority": 1, "reason": "one sentence why this matters for the role in Saudi Arabia"}},
    {{"skill": "...", "priority": 2, "reason": "..."}}
  ],
  "nice_to_have_skills": [
    {{"skill": "...", "priority": 3, "reason": "one sentence benefit"}}
  ],
  "readiness_percentage": 65,
  "summary": "2–3 sentence coaching paragraph with top recommendation."
}}

Rules (follow strictly):
1. matched_skills — only skills explicitly listed in the candidate profile that are relevant to this role
2. missing_critical_skills — 3–7 items ordered by hiring impact (priority 1 = hardest blocker); be specific (name actual techs, certs, or skills)
3. nice_to_have_skills — 2–5 bonus items that would strengthen the application
4. readiness_percentage — integer 0–100 based on how well the candidate's current profile matches typical Saudi job requirements for this role
5. summary — reference the candidate's strongest assets and the single most important next step
6. Consider both technical AND soft skill requirements typical for this role in Saudi Arabia"""

    result = _chat_json(user=user, system=system, temperature=0.3, max_tokens=1600)

    # Normalise and clamp
    return {
        "matched_skills":          result.get("matched_skills",          []),
        "missing_critical_skills": result.get("missing_critical_skills", []),
        "nice_to_have_skills":     result.get("nice_to_have_skills",     []),
        "readiness_percentage":    max(0, min(100, _safe_int(result.get("readiness_percentage", 50)))),
        "summary":                 result.get("summary", ""),
    }


# ══════════════════════════════════════════════════════════════════
# 6. ATS SCORE COMPUTATION  (hybrid: algorithmic format check + AI content evaluation)
# ══════════════════════════════════════════════════════════════════

def compute_ats_scores(cv_data: dict) -> dict:
    """
    Compute ATS quality metrics for a generated CV.

    Hybrid approach:
    - format_score      : algorithmic — objective section/field presence check
    - content_clarity   : AI-evaluated — writing quality, action verbs, professionalism
    - keyword_density   : AI-evaluated — relevant industry keyword coverage for the role
    - preservation_score: AI-evaluated — specificity and authenticity of achievements
    - ats_score         : weighted average (35 / 30 / 20 / 15)
    """
    # ── Collect text ─────────────────────────────────────────────────
    personal     = cv_data.get("personal") or {}
    education    = cv_data.get("education") or []
    experience   = cv_data.get("experience") or []
    skills       = cv_data.get("skills") or {}
    summary_text = cv_data.get("summary", {}).get("generated_text", "")
    tech_skills  = skills.get("technical", []) if isinstance(skills, dict) else []

    all_bullets: List[str] = []
    for exp in experience:
        all_bullets.extend(
            b for b in exp.get("bullets", []) if isinstance(b, str) and b.strip()
        )

    # ── 1. format_score (algorithmic) ────────────────────────────────
    # Note: personal dict stores professional_title/phone/location/github.
    # first_name/email live on the User model, not here — check title and phone instead.
    checks = {
        "has_name":    bool(personal.get("professional_title")),
        "has_phone":   bool(personal.get("phone")),
        "has_location": bool(personal.get("location")),
        "has_title":   bool(personal.get("professional_title")),
        "has_summary": len(summary_text.split()) >= 20 if summary_text else False,
        "has_exp":     len(experience) >= 1,
        "has_edu":     len(education) >= 1,
        "has_skills":  len(tech_skills) >= 3,
        "has_bullets": any(exp.get("bullets") for exp in experience),
    }
    format_score = round(sum(checks.values()) / len(checks) * 100, 1)

    # ── 2–4. AI evaluation of content metrics ────────────────────────
    role         = personal.get("professional_title", "Professional")
    skills_list  = (tech_skills + (skills.get("tools", []) if isinstance(skills, dict) else []))[:10]
    bullets_text = "\n".join(f"- {b}" for b in all_bullets[:15]) if all_bullets else "No bullet points provided."

    system = (
        "You are a certified resume evaluator and ATS expert. "
        "Score resumes objectively based on industry hiring standards. "
        "Return valid JSON only — no commentary outside the JSON object."
    )

    user = f"""Evaluate the resume content below and score it on 3 dimensions (integer 0–100 each).

Target role: {role}
Skills listed: {', '.join(skills_list) if skills_list else 'none'}
Professional summary: {summary_text[:300] or 'none'}

Experience bullet points:
{bullets_text}

Scoring rubric:
- content_clarity (0–100): Are the bullets written with strong action verbs, clear language, and professional tone?
  Penalise: passive voice, vague language, filler phrases ("responsible for", "helped with").
  Reward: specific, concise, active-voice statements.

- keyword_density (0–100): Does the content include industry-relevant keywords and technical terms an ATS would scan for, appropriate to the role "{role}"?
  Penalise: generic language with no field-specific terms.
  Reward: natural use of relevant technical skills, tools, and domain vocabulary.

- preservation_score (0–100): Are the achievements specific and credible — grounded in real, concrete details?
  Penalise: fabricated-sounding round numbers ("increased efficiency by 40%"), vague superlatives ("excellent", "outstanding"), generic filler.
  Reward: specific outcomes, named tools/systems/teams, realistic descriptions.

Return JSON only: {{"content_clarity": <int>, "keyword_density": <int>, "preservation_score": <int>}}"""

    try:
        ai_scores = _chat_json(user=user, system=system, temperature=0.1, max_tokens=120)
        content_clarity   = max(0, min(100, int(ai_scores.get("content_clarity",   50))))
        keyword_density   = max(0, min(100, int(ai_scores.get("keyword_density",   50))))
        preservation_score = max(0, min(100, int(ai_scores.get("preservation_score", 50))))
    except Exception:
        # Fallback to neutral scores if AI call fails
        content_clarity    = 50
        keyword_density    = 50
        preservation_score = 50

    # ── Overall ATS score ─────────────────────────────────────────────
    ats_score = round(
        content_clarity      * 0.35
        + keyword_density    * 0.30
        + format_score       * 0.20
        + preservation_score * 0.15,
        1,
    )

    return {
        "ats_score":          ats_score,
        "content_clarity":    float(content_clarity),
        "keyword_density":    float(keyword_density),
        "format_score":       format_score,
        "preservation_score": float(preservation_score),
    }
