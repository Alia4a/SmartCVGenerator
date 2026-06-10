"""
Job listings service — powered by JustSerpAPI (Google Jobs).
Trial: 1,000 credits. Trending cached 24 h; per-CV results cached 30 min.
"""
import re
import time
from datetime import datetime
from typing import List, Dict, Any, Optional, Tuple

import httpx

from config import settings

# ── In-memory caches ──────────────────────────────────────────────
_cache: Dict[int, tuple] = {}
_internship_cache: Dict[int, tuple] = {}
_trending_cache: Optional[Tuple[float, dict]] = None
_CACHE_TTL = 1800
_TRENDING_CACHE_TTL = 86400

JUSTSERPAPI_URL = "https://api.justserpapi.com/api/v1/google/search"

# General queries varied by city/phrasing — each returns a different Google Jobs carousel
_TRENDING_QUERIES = [
    "jobs in Riyadh",
    "jobs in Jeddah",
    "jobs in Dammam",
    "jobs in Mecca",
    "jobs in Medina",
    "jobs in Khobar",
    "jobs in Jubail",
    "jobs in Tabuk",
    "job vacancies Saudi Arabia",
    "hiring now Saudi Arabia",
]


# ── Helpers ────────────────────────────────────────────────────────

def _calc_years_experience(experience: list) -> Optional[int]:
    total_months = 0

    def _parse_date(s: str) -> Optional[datetime]:
        if not s:
            return None
        s = s.strip()
        if s.lower() in ("present", "current", "now", ""):
            return datetime.now()
        for fmt in ("%Y-%m", "%b %Y", "%B %Y", "%Y"):
            try:
                return datetime.strptime(s, fmt)
            except ValueError:
                pass
        m = re.match(r"(\d{1,2})/(\d{4})", s)
        if m:
            try:
                return datetime(int(m.group(2)), int(m.group(1)), 1)
            except ValueError:
                pass
        m = re.search(r"\b(19|20)\d{2}\b", s)
        if m:
            try:
                return datetime(int(m.group(0)), 1, 1)
            except ValueError:
                pass
        return None

    for entry in experience:
        start = _parse_date(entry.get("start_date", ""))
        end   = _parse_date(entry.get("end_date", ""))
        if start and end and end >= start:
            diff = (end.year - start.year) * 12 + (end.month - start.month)
            total_months += max(diff, 0)

    if total_months == 0:
        return None
    return max(round(total_months / 12), 1)


def _split_role_titles(title: str) -> List[str]:
    parts = re.split(r"[/|,&]| and ", title, flags=re.IGNORECASE)
    cleaned = []
    for p in parts:
        p = re.sub(r"[\[\](){}]", "", p.strip()).strip()
        p = " ".join(p.split()[:4])
        if p:
            cleaned.append(p)
    seen, unique = set(), []
    for p in cleaned:
        if p.lower() not in seen:
            seen.add(p.lower())
            unique.append(p)
    return unique[:2]


def _build_queries(cv_data: dict) -> List[str]:
    personal  = cv_data.get("personal", {})
    raw_title = (personal.get("professional_title", "") or "").strip()
    role_terms = _split_role_titles(raw_title) if raw_title else ["software developer"]

    skills_data = cv_data.get("skills", {})
    top_skill = ""
    if isinstance(skills_data, dict):
        tech = skills_data.get("technical", [])
        if tech:
            top_skill = str(tech[0]).strip()

    years = _calc_years_experience(cv_data.get("experience", []))

    queries = []
    for term in role_terms:
        parts = [p for p in [term, top_skill] if p]
        if years and years >= 5 and "senior" not in term.lower() and "lead" not in term.lower():
            parts.append("senior")
        queries.append(" ".join(parts))
    return queries


def _score_job_alignment(cv_data: dict, job: dict) -> int:
    STOP_WORDS = {
        "a","an","the","and","or","in","at","to","for","of","with","is","are","was",
        "were","be","been","have","had","do","did","will","would","can","could",
        "should","may","might","not","on","as","by","from","this","that","we","you",
        "our","your","their","its","all","any","each","more","other","into","about",
    }
    cv_keywords: set = set()
    skills = cv_data.get("skills", {})
    if isinstance(skills, dict):
        for skill_list in skills.values():
            for s in (skill_list or []):
                s_lower = str(s).lower()
                cv_keywords.add(s_lower)
                cv_keywords.update(s_lower.split())
    personal = cv_data.get("personal", {})
    cv_keywords.update(personal.get("professional_title", "").lower().split())
    for exp in cv_data.get("experience", []):
        cv_keywords.update(exp.get("title", "").lower().split())
    cv_keywords -= STOP_WORDS
    cv_keywords = {k for k in cv_keywords if len(k) > 2}
    if not cv_keywords:
        return 50
    job_text = re.sub(r"[^a-z0-9 #+.]", " ",
        f"{job.get('title', '')} {job.get('snippet', '')}".lower()
    )
    matched = cv_keywords & set(job_text.split())
    cap = min(len(cv_keywords), 25)
    return min(round(len(matched) / cap * 100), 100)


def _fetch_jobs(query: str) -> List[Dict[str, Any]]:
    """GET from JustSerpAPI and return normalised job dicts."""
    if not settings.SERPER_KEY:
        return []

    headers = {"X-API-Key": settings.SERPER_KEY}
    params  = {"query": query, "country": "sa", "language": "en"}

    with httpx.Client(timeout=20) as client:
        response = client.get(JUSTSERPAPI_URL, headers=headers, params=params)
        response.raise_for_status()
        data = response.json()

    jobs = []
    for item in data.get("data", {}).get("jobs_results", []):
        jobs.append({
            "title":    item.get("title", ""),
            "company":  item.get("company_name", ""),
            "location": item.get("location", "Saudi Arabia"),
            "url":      item.get("link", ""),
            "snippet":  (item.get("description", "") or item.get("via", ""))[:200].strip(),
        })
    return jobs


def search_jobs(query: str, location: str = "Saudi Arabia") -> List[Dict[str, Any]]:
    return _fetch_jobs(f"{query} {location}")


def search_internships(query: str) -> List[Dict[str, Any]]:
    return _fetch_jobs(f"{query} internship Saudi Arabia")


def invalidate_cache(cv_id: int) -> None:
    _cache.pop(cv_id, None)
    _internship_cache.pop(cv_id, None)


def _normalize_job_title(title: str) -> str:
    t = title.lower().strip()
    t = re.sub(r"\s*\(.*?\)", "", t).strip()
    prefixes = sorted([
        "senior", "junior", "lead", "principal", "head of", "director of",
        "vp of", "vice president of", "chief", "associate", "assistant",
        "sr.", "jr.", "sr ", "jr ", "staff", "mid-level", "mid level",
        "entry level", "entry-level", "experienced", "executive",
    ], key=len, reverse=True)
    for p in prefixes:
        if t.startswith(p + " ") or t == p:
            t = t[len(p):].strip()
            break
    t = re.sub(r"\s+(i{1,3}|iv|v|\d+)$", "", t).strip()
    return t


def get_trending_jobs_saudi_arabia() -> Dict[str, Any]:
    """
    Fire multiple category queries against JustSerpAPI, aggregate by
    normalised title, and return the top 10 roles.
    Cached globally for 24 hours (uses ~8 credits per refresh).
    """
    global _trending_cache
    now = time.time()
    if _trending_cache and now < _trending_cache[0]:
        return _trending_cache[1]

    if not settings.SERPER_KEY:
        return {"groups": [], "total_listings_scanned": 0}

    headers = {"X-API-Key": settings.SERPER_KEY}
    raw_items: List[Dict[str, Any]] = []

    with httpx.Client(timeout=30) as client:
        for query in _TRENDING_QUERIES:
            try:
                params   = {"query": query, "country": "sa", "language": "en"}
                response = client.get(JUSTSERPAPI_URL, headers=headers, params=params)
                response.raise_for_status()
                data = response.json()
                raw_items.extend(data.get("data", {}).get("jobs_results", []))
            except Exception:
                continue

    total_scanned = len(raw_items)
    title_groups: Dict[str, Dict[str, Any]] = {}

    for item in raw_items:
        raw_title = (item.get("title") or "").strip()
        if not raw_title:
            continue
        key = _normalize_job_title(raw_title)
        if not key:
            continue

        apply_url = item.get("link", "")

        if key not in title_groups:
            title_groups[key] = {"display_title": raw_title, "count": 0, "listings": []}
        title_groups[key]["count"] += 1
        if len(title_groups[key]["listings"]) < 5:
            title_groups[key]["listings"].append({
                "title":    raw_title,
                "company":  item.get("company_name", ""),
                "location": item.get("location", "Saudi Arabia"),
                "url":      apply_url,
            })

    sorted_groups = sorted(title_groups.values(), key=lambda x: x["count"], reverse=True)
    result = {"groups": sorted_groups[:10], "total_listings_scanned": total_scanned}
    _trending_cache = (now + _TRENDING_CACHE_TTL, result)
    return result


def get_jobs_for_cv(cv_data: dict, cv_id: int) -> List[Dict[str, Any]]:
    now = time.time()
    cached = _cache.get(cv_id)
    if cached and now < cached[0]:
        return cached[1]

    queries = _build_queries(cv_data)
    seen_urls: set = set()
    combined: List[Dict[str, Any]] = []

    for query in queries:
        try:
            results = search_jobs(query)
        except Exception:
            continue
        for job in results:
            url = job.get("url", "")
            key = url if url else f"{job.get('title', '')}|{job.get('company', '')}"
            if key not in seen_urls:
                seen_urls.add(key)
                combined.append(job)

    for job in combined:
        job["alignment_score"] = _score_job_alignment(cv_data, job)
    combined.sort(key=lambda j: j["alignment_score"], reverse=True)

    _cache[cv_id] = (now + _CACHE_TTL, combined)
    return combined


def get_internships_for_cv(cv_data: dict, cv_id: int) -> List[Dict[str, Any]]:
    now = time.time()
    cached = _internship_cache.get(cv_id)
    if cached and now < cached[0]:
        return cached[1]

    queries = _build_queries(cv_data)
    seen_urls: set = set()
    combined: List[Dict[str, Any]] = []

    for query in queries:
        try:
            results = search_internships(query)
        except Exception:
            continue
        for item in results:
            url = item.get("url", "")
            key = url if url else f"{item.get('title', '')}|{item.get('company', '')}"
            if key not in seen_urls:
                seen_urls.add(key)
                combined.append(item)

    for item in combined:
        item["alignment_score"] = _score_job_alignment(cv_data, item)
    combined.sort(key=lambda j: j["alignment_score"], reverse=True)

    _internship_cache[cv_id] = (now + _CACHE_TTL, combined)
    return combined
