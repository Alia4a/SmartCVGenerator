"""
GitHub scanning router.
POST /github/scan — accepts a GitHub profile/repo URL and returns a list
of AI-described project entries that the user can select for their CV.
"""
import logging
from typing import Any, Dict, List

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from auth import get_current_user
import models
from services.github import scan_github_profile

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/github", tags=["GitHub"])


class GitHubScanRequest(BaseModel):
    github_url: str


class GitHubScanResponse(BaseModel):
    projects: List[Dict[str, Any]]


@router.post("/scan", response_model=GitHubScanResponse)
def scan_github(
    req: GitHubScanRequest,
    current_user: models.User = Depends(get_current_user),
):
    """
    Scan a public GitHub profile or repository URL.
    Returns a list of projects with AI-generated descriptions
    ready for the user to pick and add to their CV.
    """
    if not req.github_url.strip():
        raise HTTPException(status_code=400, detail="github_url must not be empty.")
    try:
        projects = scan_github_profile(req.github_url)
        return GitHubScanResponse(projects=projects)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except Exception as exc:
        logger.error("GitHub scan failed for user %s: %s", current_user.id, exc)
        raise HTTPException(
            status_code=500,
            detail="GitHub scan failed. Please check the URL and try again.",
        )
