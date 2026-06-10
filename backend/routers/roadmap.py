"""
Career Roadmap router.
POST /roadmap/generate — AI roadmap + Coursera course recommendations.
"""
import logging

from fastapi import APIRouter, Depends, HTTPException, status
from groq import RateLimitError, APITimeoutError
from sqlalchemy.orm import Session

from auth import get_current_user
from database import get_db
import models
import schemas
from services.roadmap import build_roadmap

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/roadmap", tags=["Career Roadmap"])


@router.post("/generate", response_model=schemas.RoadmapResponse)
def generate_roadmap(
    payload: schemas.RoadmapRequest,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    """
    Generate a personalised career roadmap.

    - If `cv_id` is provided the roadmap skips skills the user already has
      and calibrates the readiness score against their actual profile.
    - If no `cv_id` the roadmap is role-generic (still useful as a starting point).
    - Results are cached per user + role + cv + timeline for 24 hours.
    """
    target_role = payload.target_role.strip()
    if not target_role:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="target_role must not be empty.",
        )

    if payload.timeline_months not in (3, 6, 9, 12):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="timeline_months must be 3, 6, 9, or 12.",
        )

    # ── Optional CV personalisation ──────────────────────────────
    cv_data = None
    cv_id   = payload.cv_id

    if cv_id is not None:
        cv = db.query(models.CV).filter(
            models.CV.id == cv_id,
            models.CV.owner_id == current_user.id,
        ).first()
        if not cv:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="CV not found.")
        cv_data = {
            "skills":     cv.skills     or {},
            "experience": cv.experience or [],
            "education":  cv.education  or [],
        }

    cache_key = f"{current_user.id}:{target_role.lower()}:{cv_id}:{payload.timeline_months}"

    # ── Build roadmap (Groq + Coursera) ─────────────────────────
    try:
        result = build_roadmap(
            target_role=target_role,
            timeline_months=payload.timeline_months,
            cv_data=cv_data,
            cache_key=cache_key,
        )
    except RateLimitError:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Groq rate limit reached. Please wait a minute and try again.",
        )
    except APITimeoutError:
        raise HTTPException(
            status_code=status.HTTP_504_GATEWAY_TIMEOUT,
            detail="AI service timed out. Please try again.",
        )
    except Exception as e:
        logger.error("Roadmap generation failed for user %s: %s", current_user.id, e)
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Roadmap generation failed. Please try again.",
        )

    # ── Serialise milestones ─────────────────────────────────────
    milestones = [
        schemas.RoadmapMilestone(
            month_start=m["month_start"],
            month_end=m["month_end"],
            title=m["title"],
            description=m["description"],
            type=m["type"],
            priority=m["priority"],
            courses=[schemas.CourseCard(**c) for c in m.get("courses", [])],
        )
        for m in result["milestones"]
    ]

    return schemas.RoadmapResponse(
        target_role=result["target_role"],
        timeline_months=result["timeline_months"],
        readiness_score=result["readiness_score"],
        milestones=milestones,
        weekly_hours_estimate=result["weekly_hours_estimate"],
        summary=result["summary"],
    )
