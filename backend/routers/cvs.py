from typing import List

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from auth import get_current_user
from database import get_db
import models
import schemas

router = APIRouter(prefix="/cvs", tags=["CVs"])


def _get_cv_or_404(cv_id: int, user: models.User, db: Session) -> models.CV:
    """Fetch a CV by ID, ensuring it belongs to the current user."""
    cv = db.query(models.CV).filter(
        models.CV.id == cv_id,
        models.CV.owner_id == user.id,
    ).first()
    if not cv:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="CV not found")
    return cv


# ── List ──────────────────────────────────────────────────────────
@router.get("/", response_model=List[schemas.CVListItem])
def list_cvs(
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    """Return all CVs belonging to the current user (summary only)."""
    return db.query(models.CV).filter(models.CV.owner_id == current_user.id).all()


# ── Create ────────────────────────────────────────────────────────
@router.post("/", response_model=schemas.CVResponse, status_code=status.HTTP_201_CREATED)
def create_cv(
    payload: schemas.CreateCVRequest,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    """Create a new CV for the current user."""
    cv = models.CV(
        owner_id=current_user.id,
        title=payload.title,
        template=payload.template,
        tone=payload.tone,
        personal=payload.personal or {},
        education=payload.education or [],
        experience=payload.experience or [],
        skills=payload.skills or {},
        summary=payload.summary or {},
        projects=payload.projects or [],
    )
    db.add(cv)
    db.commit()
    db.refresh(cv)
    return cv


# ── Read ──────────────────────────────────────────────────────────
@router.get("/{cv_id}", response_model=schemas.CVResponse)
def get_cv(
    cv_id: int,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    """Return full details for a single CV."""
    return _get_cv_or_404(cv_id, current_user, db)


# ── Update ────────────────────────────────────────────────────────
@router.put("/{cv_id}", response_model=schemas.CVResponse)
def update_cv(
    cv_id: int,
    payload: schemas.UpdateCVRequest,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    """Partially or fully update a CV's sections."""
    cv = _get_cv_or_404(cv_id, current_user, db)

    if payload.title      is not None: cv.title      = payload.title
    if payload.template   is not None: cv.template   = payload.template
    if payload.tone       is not None: cv.tone       = payload.tone
    if payload.personal   is not None: cv.personal   = payload.personal
    if payload.education  is not None: cv.education  = payload.education
    if payload.experience is not None: cv.experience = payload.experience
    if payload.skills     is not None: cv.skills     = payload.skills
    if payload.summary    is not None: cv.summary    = payload.summary
    if payload.projects   is not None: cv.projects   = payload.projects

    # Reset generation flag when raw data changes
    cv.is_generated = False

    db.commit()
    db.refresh(cv)
    return cv


# ── Delete ────────────────────────────────────────────────────────
@router.delete("/{cv_id}", response_model=schemas.MessageResponse)
def delete_cv(
    cv_id: int,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    """Delete a CV permanently."""
    cv = _get_cv_or_404(cv_id, current_user, db)
    db.delete(cv)
    db.commit()
    return schemas.MessageResponse(message="CV deleted successfully")


# ── ATS Score ─────────────────────────────────────────────────────
@router.get("/{cv_id}/score", response_model=schemas.ATSScores)
def get_cv_score(
    cv_id: int,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    """Return the cached ATS scores for a generated CV."""
    cv = _get_cv_or_404(cv_id, current_user, db)
    if not cv.is_generated:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="CV has not been generated yet. Call POST /ai/generate first.",
        )
    return schemas.ATSScores(
        ats_score=cv.ats_score,
        content_clarity=cv.content_clarity,
        keyword_density=cv.keyword_density,
        format_score=cv.format_score,
        preservation_score=cv.preservation_score,
    )
