"""
GitHub repository scanning service.
Fetches public repositories for a GitHub user and generates
CV-friendly project descriptions using the Groq AI pipeline.
"""
import re
from typing import List, Optional, Tuple

import httpx

from services.gemini import _chat_json

GITHUB_API = "https://api.github.com"
_HEADERS = {
    "Accept": "application/vnd.github.v3+json",
    "User-Agent": "SmartCV/1.0",
}


def _parse_github_url(url: str) -> Tuple[str, Optional[str]]:
    """
    Parse a GitHub URL and return (username, repo_name_or_None).
    Accepts:
      - github.com/username
      - github.com/username/repo
      - https://github.com/username
      - https://github.com/username/repo
    """
    url = url.strip().rstrip("/")
    url = re.sub(r"^https?://", "", url)
    url = re.sub(r"^(?:www\.)?github\.com/", "", url)
    parts = [p for p in url.split("/") if p]
    if not parts:
        raise ValueError("Could not extract a GitHub username from the URL provided.")
    username = parts[0]
    repo = parts[1] if len(parts) > 1 else None
    return username, repo


def _fetch_repos(username: str, repo: Optional[str] = None) -> List[dict]:
    """Fetch repos from GitHub API. Returns a list of raw repo dicts."""
    if repo:
        endpoint = f"{GITHUB_API}/repos/{username}/{repo}"
        resp = httpx.get(endpoint, headers=_HEADERS, timeout=10.0)
        if resp.status_code == 404:
            raise ValueError(
                f"Repository '{username}/{repo}' was not found or is private."
            )
        resp.raise_for_status()
        return [resp.json()]
    else:
        endpoint = f"{GITHUB_API}/users/{username}/repos"
        resp = httpx.get(
            endpoint,
            headers=_HEADERS,
            params={"sort": "updated", "per_page": "20", "type": "owner"},
            timeout=10.0,
        )
        if resp.status_code == 404:
            raise ValueError(
                f"GitHub user '{username}' was not found or their profile is private."
            )
        resp.raise_for_status()
        # Keep non-fork, non-archived repos only; cap at 15
        repos = [
            r for r in resp.json()
            if not r.get("fork") and not r.get("archived")
        ]
        return repos[:15]


def _generate_cv_descriptions(repos: List[dict]) -> List[dict]:
    """
    Use one Groq AI call to batch-generate CV-friendly descriptions
    for all repos. Returns a list of project dicts ready for the CV form.
    """
    summaries = []
    for i, r in enumerate(repos):
        topics = ", ".join(r.get("topics", [])[:5]) or "none"
        summaries.append(
            f"Repo {i + 1}: name={r.get('name', '')}, "
            f"github_description={r.get('description', '') or 'none'}, "
            f"primary_language={r.get('language', '') or 'unknown'}, "
            f"topics=[{topics}], "
            f"stars={r.get('stargazers_count', 0)}"
        )

    repos_text = "\n".join(summaries)

    system = (
        "You are a senior CV writing assistant specialising in software engineering resumes. "
        "Given GitHub repository metadata, write rich, detailed project descriptions that "
        "impress recruiters and clearly communicate the project's purpose, scope, and technical depth. "
        "Return valid JSON only."
    )

    user = (
        f"For each GitHub repository below, generate a CV-ready project entry.\n\n"
        f"Repositories:\n{repos_text}\n\n"
        f"Rules:\n"
        f"1. description: 3-4 sentences (60-90 words). Cover: what the project does, key features or "
        f"technical challenges, the tech stack used, and any notable aspects (e.g. architecture decisions, "
        f"scale, or purpose). Write in a professional third-person implied tone suitable for a CV.\n"
        f"2. technologies: comma-separated main tech stack inferred from language/topics/name\n"
        f"3. Use github_description as a starting point when meaningful; expand significantly with technical detail\n"
        f"4. Do NOT invent specific numbers, user counts, or performance metrics\n"
        f"5. Be specific about the type of application (web app, CLI tool, REST API, ML model, mobile app, etc.)\n\n"
        f"Return JSON exactly: "
        f'{{\"projects\": [{{\"name\": \"repo-name\", \"description\": \"...\", \"technologies\": \"Python, FastAPI\"}}]}}\n'
        f"The projects array must have exactly {len(repos)} entries in the same order as the input."
    )

    try:
        result = _chat_json(user=user, system=system, temperature=0.3, max_tokens=2500)
        ai_projects = result.get("projects", [])
    except Exception:
        ai_projects = []

    output = []
    for i, r in enumerate(repos):
        ai = ai_projects[i] if i < len(ai_projects) else {}
        output.append(
            {
                "name": r.get("name", ""),
                "description": ai.get("description") or r.get("description") or "",
                "technologies": ai.get("technologies") or r.get("language") or "",
                "url": r.get("html_url", ""),
                "bullets": None,
            }
        )
    return output


def scan_github_profile(github_url: str) -> List[dict]:
    """
    Main entry point: scan a GitHub profile or repo URL and return
    a list of project dicts for the CV form project picker.
    """
    username, repo = _parse_github_url(github_url)
    repos = _fetch_repos(username, repo)
    if not repos:
        return []
    return _generate_cv_descriptions(repos)
