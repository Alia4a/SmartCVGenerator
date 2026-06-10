from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from auth import get_current_user
from database import get_db
import models
import schemas
from services import jobs as jobs_service
from services.jobs import get_jobs_for_cv, get_internships_for_cv, get_trending_jobs_saudi_arabia
from services.salary import estimate_salary

router = APIRouter(prefix="/jobs", tags=["Jobs & Salary"])


# ── 0. Trending jobs in Saudi Arabia (global, no CV required) ─────
@router.get("/trending", response_model=schemas.TrendingJobsResponse)
def trending_jobs(
    force: bool = Query(False, description="Bypass cache and fetch fresh results"),
    current_user: models.User = Depends(get_current_user),
):
    try:
        if force:
            jobs_service._trending_cache = None
        result = get_trending_jobs_saudi_arabia()
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"Trending jobs search failed: {str(e)}",
        )
    return schemas.TrendingJobsResponse(**result)


# ── 1. Matched job listings ────────────────────────────────────────
@router.get("/match/{cv_id}", response_model=schemas.JobMatchResponse)
def match_jobs(
    cv_id: int,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    """
    Return up to 10 Saudi Arabia job listings relevant to the CV.
    Results are cached per CV for 1 hour to conserve API quota.
    """
    cv = db.query(models.CV).filter(
        models.CV.id == cv_id,
        models.CV.owner_id == current_user.id,
    ).first()

    if not cv:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="CV not found")

    cv_dict = {
        "personal":   cv.personal   or {},
        "skills":     cv.skills     or {},
        "experience": cv.experience or [],
    }

    try:
        raw_jobs = get_jobs_for_cv(cv_dict, cv_id)
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"Job search failed: {str(e)}",
        )

    jobs = [schemas.JobListing(**j) for j in raw_jobs]
    return schemas.JobMatchResponse(cv_id=cv_id, jobs=jobs)


# ── 2. Salary estimate ─────────────────────────────────────────────
@router.get("/salary/{cv_id}", response_model=schemas.SalaryEstimate)
def salary_estimate(
    cv_id: int,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    """
    Use Gemini to estimate expected monthly salary range in SAR
    for the role and skills described in this CV.
    """
    cv = db.query(models.CV).filter(
        models.CV.id == cv_id,
        models.CV.owner_id == current_user.id,
    ).first()

    if not cv:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="CV not found")

    cv_dict = {
        "personal":   cv.personal or {},
        "experience": cv.experience or [],
        "skills":     cv.skills or {},
        "education":  cv.education or [],
    }

    try:
        result = estimate_salary(cv_dict, cv_id=cv_id)
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"Salary estimation failed: {str(e)}",
        )

    return schemas.SalaryEstimate(**result)


# ── 3. Internship listings (student accounts) ──────────────────────
@router.get("/internships/{cv_id}", response_model=schemas.JobMatchResponse)
def match_internships(
    cv_id: int,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    """
    Return internship and co-op listings relevant to the student's CV.
    Results are cached per CV for 30 minutes.
    """
    cv = db.query(models.CV).filter(
        models.CV.id == cv_id,
        models.CV.owner_id == current_user.id,
    ).first()

    if not cv:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="CV not found")

    cv_dict = {
        "personal":   cv.personal   or {},
        "skills":     cv.skills     or {},
        "experience": cv.experience or [],
    }

    try:
        raw = get_internships_for_cv(cv_dict, cv_id)
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"Internship search failed: {str(e)}",
        )

    listings = [schemas.JobListing(**j) for j in raw]
    return schemas.JobMatchResponse(cv_id=cv_id, jobs=listings)
