"""
Career Roadmap service.

Flow:
  1. Groq (Llama 3.3 70B) generates a structured milestone plan with a
     `coursera_query` field per milestone.
  2. Parallel httpx calls to the Coursera RapidAPI attach real courses to
     each milestone.
  3. Result is cached per (user_id, target_role, cv_id, months) for 24 h.
"""
import json
import logging
import time
from typing import Any, Dict, List, Optional

import httpx
from groq import Groq

from config import settings
from services.coursera_rag import merge_courses, rag_search

logger = logging.getLogger(__name__)

# ── Groq client (lazy singleton) ─────────────────────────────────
_groq_client: Groq | None = None
MODEL_NAME = "llama-3.3-70b-versatile"

# ── Cache: cache_key → (expires_at, result_dict) ─────────────────
_cache: Dict[str, tuple] = {}
_CACHE_TTL = 86_400  # 24 hours

COURSERA_HOST = "collection-for-coursera-courses.p.rapidapi.com"
COURSERA_URL  = f"https://{COURSERA_HOST}/rapidapi/course/get_courses.php"


def _get_client() -> Groq:
    global _groq_client
    if _groq_client is None:
        _groq_client = Groq(api_key=settings.GROQ_API_KEY, max_retries=0, timeout=30.0)
    return _groq_client


# ══════════════════════════════════════════════════════════════════
# 1. COURSERA API
# ══════════════════════════════════════════════════════════════════

def fetch_courses_for_query(query: str, max_results: int = 2) -> List[Dict[str, Any]]:
    """
    Search the Coursera RapidAPI for courses matching `query`.
    Returns a list of normalised course dicts (title, institution, url, rating, duration).
    Returns empty list if API key is missing or call fails — graceful degradation.
    """
    if not settings.COURSERA_API_KEY:
        return []

    headers = {
        "x-rapidapi-key":  settings.COURSERA_API_KEY,
        "x-rapidapi-host": COURSERA_HOST,
        "Content-Type":    "application/json",
    }
    params = {"query": query, "page": "1", "page_size": str(max_results + 2)}

    try:
        with httpx.Client(timeout=10) as client:
            resp = client.get(COURSERA_URL, headers=headers, params=params)
            resp.raise_for_status()
            data = resp.json()
    except Exception as e:
        logger.warning("Coursera API call failed for query '%s': %s", query, e)
        return []

    # API may return a list directly or {"courses": [...]} or {"result": [...]}
    raw: List[Any] = []
    if isinstance(data, list):
        raw = data
    elif isinstance(data, dict):
        for key in ("courses", "result", "data", "items"):
            if isinstance(data.get(key), list):
                raw = data[key]
                break

    courses = []
    for item in raw[:max_results]:
        if not isinstance(item, dict):
            continue

        # Normalise across possible field name variations
        title = (
            item.get("name") or item.get("title") or item.get("courseName") or ""
        ).strip()
        if not title:
            continue

        institution = (
            item.get("partners", [""])[0]
            if isinstance(item.get("partners"), list)
            else item.get("institution") or item.get("partnerName") or item.get("university") or "Coursera"
        )
        if isinstance(institution, dict):
            institution = institution.get("name", "Coursera")

        slug = item.get("slug") or item.get("courseSlug") or ""
        url  = (
            item.get("url")
            or item.get("courseraUrl")
            or item.get("link")
            or (f"https://www.coursera.org/learn/{slug}" if slug else "https://www.coursera.org")
        )

        rating   = item.get("rating") or item.get("avgRating") or item.get("courseRating")
        duration = item.get("duration") or item.get("workload") or item.get("estimatedTime")

        courses.append({
            "title":       title,
            "institution": str(institution),
            "url":         url,
            "rating":      float(rating) if rating else None,
            "duration":    str(duration) if duration else None,
        })

    return courses


# ══════════════════════════════════════════════════════════════════
# 2. GROQ ROADMAP GENERATION
# ══════════════════════════════════════════════════════════════════

def _generate_roadmap_ai(
    target_role: str,
    timeline_months: int,
    existing_skills: List[str],
    experience_titles: List[str],
    education_level: str,
    retrieved_courses: List[Dict] = [],
) -> Dict[str, Any]:
    """
    Ask Groq to produce a structured career roadmap JSON.
    """
    skills_text = ", ".join(existing_skills) if existing_skills else "none listed"
    exp_text    = ", ".join(experience_titles) if experience_titles else "none"

    system = (
        "You are a senior career coach specialising in the Saudi Arabian job market and Vision 2030 "
        "digital transformation initiatives. You create practical, realistic career roadmaps. "
        "Return valid JSON only — no commentary outside the JSON object."
    )

    coursera_context = ""
    if retrieved_courses:
        lines = []
        for c in retrieved_courses:
            rating_str = f" (★{c['rating']})" if c.get("rating") else ""
            lines.append(f'- "{c["title"]}" by {c["institution"]}{rating_str}')
        coursera_context = (
            "\n\nCOURSERA CONTEXT (real available courses — use these titles as inspiration for coursera_query):\n"
            + "\n".join(lines)
        )

    user = f"""Create a career roadmap for someone targeting the role: {target_role}

CANDIDATE CONTEXT:
- Current skills: {skills_text}
- Past experience titles: {exp_text}
- Education: {education_level or "not specified"}
- Available timeline: {timeline_months} months
- Market: Saudi Arabia

Generate a roadmap with 4–7 milestones covering the full {timeline_months}-month period.
For each milestone include a `coursera_query` — a 3–6 word search phrase to find the best Coursera course for that skill.

Return ONLY this JSON structure:
{{
  "readiness_score": <integer 0-100, how ready the candidate is RIGHT NOW>,
  "weekly_hours_estimate": <integer, realistic hours per week needed>,
  "summary": "<2-3 sentence coaching paragraph: highlight the candidate's strongest asset and the single most critical next step>",
  "milestones": [
    {{
      "month_start": <int>,
      "month_end": <int>,
      "title": "<concise milestone name>",
      "description": "<2 sentences: what to learn and why it matters for {target_role} in Saudi Arabia>",
      "type": "<skill|certification|project>",
      "priority": "<critical|important|bonus>",
      "coursera_query": "<3-6 word Coursera search phrase>"
    }}
  ]
}}

Rules:
1. Milestones must be ordered chronologically — month_start of each milestone >= month_end of previous
2. Cover the full {timeline_months} months — last milestone's month_end must equal {timeline_months}
3. At least 2 milestones must be type "certification" — Saudi employers value official credentials
4. Skip skills the candidate already has (listed above)
5. Keep coursera_query specific and searchable (e.g. "machine learning python scikit-learn" not "learn ML")
6. readiness_score reflects current state — 0 if no skills listed, 100 if already fully qualified{coursera_context}"""

    response = _get_client().chat.completions.create(
        model=MODEL_NAME,
        messages=[
            {"role": "system", "content": system},
            {"role": "user",   "content": user},
        ],
        temperature=0.25,
        max_tokens=2000,
        response_format={"type": "json_object"},
    )
    return json.loads(response.choices[0].message.content)


# ══════════════════════════════════════════════════════════════════
# 3. ORCHESTRATOR
# ══════════════════════════════════════════════════════════════════

def build_roadmap(
    target_role: str,
    timeline_months: int,
    cv_data: Optional[Dict[str, Any]] = None,
    cache_key: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Full pipeline:
      1. Check cache
      2. Extract CV context (skills, titles, education)
      3. Groq → roadmap structure with coursera_query per milestone
      4. Parallel Coursera API calls → attach courses
      5. Cache + return
    """
    # ── Cache lookup ─────────────────────────────────────────────
    if cache_key:
        now = time.time()
        cached = _cache.get(cache_key)
        if cached and now < cached[0]:
            return cached[1]

    # ── Extract CV context ───────────────────────────────────────
    existing_skills: List[str] = []
    experience_titles: List[str] = []
    education_level = ""

    if cv_data:
        skills_data = cv_data.get("skills", {})
        if isinstance(skills_data, dict):
            existing_skills = (
                skills_data.get("technical", []) +
                skills_data.get("tools", []) +
                skills_data.get("soft", [])
            )[:20]

        experience_titles = [
            e.get("title", "") for e in cv_data.get("experience", []) if e.get("title")
        ]

        education = cv_data.get("education", [])
        if education:
            education_level = education[0].get("degree", "")

    # ── Step 0: RAG retrieval to ground Groq's prompt ───────────
    role_rag_courses = rag_search(target_role, n=6)

    # ── Step 1: Groq generates roadmap structure ─────────────────
    raw = _generate_roadmap_ai(
        target_role=target_role,
        timeline_months=timeline_months,
        existing_skills=existing_skills,
        experience_titles=experience_titles,
        education_level=education_level,
        retrieved_courses=role_rag_courses,
    )

    milestones_raw: List[Dict] = raw.get("milestones", [])

    # ── Step 2: Parallel Coursera calls ──────────────────────────
    # Use a single shared httpx client for all calls in the batch
    courses_by_index: Dict[int, List[Dict]] = {}
    queries = [m.get("coursera_query", m.get("title", "")) for m in milestones_raw]

    # Always run RAG for each milestone; API results (if available) are merged in
    if settings.COURSERA_API_KEY and queries:
        headers = {
            "x-rapidapi-key":  settings.COURSERA_API_KEY,
            "x-rapidapi-host": COURSERA_HOST,
            "Content-Type":    "application/json",
        }
        with httpx.Client(timeout=10) as client:
            for i, query in enumerate(queries):
                if not query:
                    courses_by_index[i] = rag_search(query or milestones_raw[i].get("title", ""), n=2)
                    continue
                try:
                    resp = client.get(
                        COURSERA_URL,
                        headers=headers,
                        params={"query": query, "page": "1", "page_size": "4"},
                    )
                    resp.raise_for_status()
                    data = resp.json()

                    raw_list: List[Any] = []
                    if isinstance(data, list):
                        raw_list = data
                    elif isinstance(data, dict):
                        for key in ("courses", "result", "data", "items"):
                            if isinstance(data.get(key), list):
                                raw_list = data[key]
                                break

                    parsed = []
                    for item in raw_list[:2]:
                        if not isinstance(item, dict):
                            continue
                        title = (item.get("name") or item.get("title") or item.get("courseName") or "").strip()
                        if not title:
                            continue
                        partners = item.get("partners", [])
                        institution = (
                            partners[0] if isinstance(partners, list) and partners
                            else item.get("institution") or item.get("partnerName") or "Coursera"
                        )
                        if isinstance(institution, dict):
                            institution = institution.get("name", "Coursera")
                        slug = item.get("slug") or item.get("courseSlug") or ""
                        url  = (
                            item.get("url") or item.get("courseraUrl") or item.get("link")
                            or (f"https://www.coursera.org/learn/{slug}" if slug else "https://www.coursera.org")
                        )
                        rating   = item.get("rating") or item.get("avgRating")
                        duration = item.get("duration") or item.get("workload")
                        parsed.append({
                            "title":       title,
                            "institution": str(institution),
                            "url":         url,
                            "rating":      float(rating) if rating else None,
                            "duration":    str(duration) if duration else None,
                        })
                    rag_courses = rag_search(query, n=2)
                    courses_by_index[i] = merge_courses(parsed, rag_courses, max_total=3)

                except Exception as e:
                    logger.warning("Coursera fetch failed for milestone %d ('%s'): %s", i, query, e)
                    courses_by_index[i] = rag_search(query, n=2)

    # RAG-only fallback: if API key absent, fill with RAG results
    if not settings.COURSERA_API_KEY:
        for i, query in enumerate(queries):
            if i not in courses_by_index:
                courses_by_index[i] = rag_search(query, n=3)

    # ── Step 3: Assemble final response ──────────────────────────
    milestones_out = []
    for i, m in enumerate(milestones_raw):
        milestones_out.append({
            "month_start": m.get("month_start", i + 1),
            "month_end":   m.get("month_end",   i + 1),
            "title":       m.get("title", ""),
            "description": m.get("description", ""),
            "type":        m.get("type", "skill"),
            "priority":    m.get("priority", "important"),
            "courses":     courses_by_index.get(i, []),
        })

    def _safe_int(val, default):
        try:
            return int(float(val))
        except (TypeError, ValueError):
            return default

    result = {
        "target_role":           target_role,
        "timeline_months":       timeline_months,
        "readiness_score":       max(0, min(100, _safe_int(raw.get("readiness_score", 0), 0))),
        "weekly_hours_estimate": max(1, _safe_int(raw.get("weekly_hours_estimate", 8), 8)),
        "summary":               raw.get("summary", ""),
        "milestones":            milestones_out,
    }

    # ── Cache ─────────────────────────────────────────────────────
    if cache_key:
        _cache[cache_key] = (time.time() + _CACHE_TTL, result)

    return result
