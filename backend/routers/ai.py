import logging

from fastapi import APIRouter, Depends, HTTPException, status
from groq import RateLimitError, APITimeoutError
from sqlalchemy.orm import Session

from auth import get_current_user
from database import get_db
import models
import schemas

logger = logging.getLogger(__name__)
from services.gemini import (
    enhance_experience_bullets,
    generate_professional_summary,
    generate_full_cv,
    compute_ats_scores,
    generate_cover_letter,
    analyze_skills_gap,
)
from services.jobs import invalidate_cache as invalidate_jobs_cache

router = APIRouter(prefix="/ai", tags=["AI Generation"])


# ── 1. Enhance experience bullets (standalone, no CV required) ────
@router.post("/enhance-bullets", response_model=schemas.EnhanceBulletsResponse)
def enhance_bullets(
    payload: schemas.EnhanceBulletsRequest,
    current_user: models.User = Depends(get_current_user),
):
    """
    Convert raw experience notes into ATS-style bullet points.
    Can be called live from the CV creation form for instant preview.
    """
    try:
        bullets = enhance_experience_bullets(
            title=payload.title,
            company=payload.company,
            raw_notes=payload.raw_notes,
            tone=payload.tone,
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
        logger.error("enhance-bullets failed: %s", e)
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="AI service error. Please try again.",
        )

    return schemas.EnhanceBulletsResponse(bullets=bullets)


# ── 2. Generate professional summary (standalone) ─────────────────
@router.post("/generate-summary", response_model=schemas.GenerateSummaryResponse)
def generate_summary(
    payload: schemas.GenerateSummaryRequest,
    current_user: models.User = Depends(get_current_user),
):
    """
    Generate a 2-3 sentence professional summary paragraph.
    Can be called live from the Summary step of the CV form.
    """
    try:
        summary = generate_professional_summary(
            expertise=payload.expertise,
            career_goal=payload.career_goal,
            extra_context=payload.extra_context,
            experience_titles=payload.experience_titles,
            tone=payload.tone,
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
        logger.error("generate-summary failed: %s", e)
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="AI service error. Please try again.",
        )

    return schemas.GenerateSummaryResponse(summary=summary)


# ── 3. Full CV generation pipeline ────────────────────────────────
@router.post("/generate", response_model=schemas.GenerateCVResponse)
def generate_cv(
    payload: schemas.GenerateCVRequest,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    """
    Run the full AI generation pipeline on a saved CV:
      1. Enhance all experience bullet points
      2. Generate a professional summary
      3. Compute ATS quality scores
      4. Persist enhanced content back to the database

    This is called when the user clicks "Generate my resume" on step 6.
    """
    # Fetch the CV
    cv = db.query(models.CV).filter(
        models.CV.id == payload.cv_id,
        models.CV.owner_id == current_user.id,
    ).first()

    if not cv:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="CV not found")

    # Build a plain dict to pass into the service layer
    cv_dict = {
        "tone":       cv.tone,
        "personal":   cv.personal or {},
        "education":  cv.education or [],
        "experience": cv.experience or [],
        "skills":     cv.skills or {},
        "summary":    cv.summary or {},
        "projects":   cv.projects or [],
    }

    # Run generation pipeline
    try:
        enhanced = generate_full_cv(cv_dict)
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
        logger.error("CV generation failed for cv_id=%s: %s", payload.cv_id, e)
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="AI service error. Please try again.",
        )

    # Compute ATS scores on the enhanced data
    scores = compute_ats_scores(enhanced)

    # Persist enhanced content + scores
    cv.experience    = enhanced["experience"]
    cv.summary       = enhanced["summary"]
    cv.is_generated  = True
    cv.ats_score         = scores["ats_score"]
    cv.content_clarity   = scores["content_clarity"]
    cv.keyword_density   = scores["keyword_density"]
    cv.format_score      = scores["format_score"]
    cv.preservation_score = scores["preservation_score"]

    db.commit()
    db.refresh(cv)

    # Clear cached job results — the new CV content may change what jobs are relevant
    invalidate_jobs_cache(cv.id)

    return schemas.GenerateCVResponse(
        cv_id=cv.id,
        message="CV generated successfully",
        ats_score=cv.ats_score,
    )


# ── 4. Cover letter generation ────────────────────────────────────
@router.post("/generate-cover-letter", response_model=schemas.GenerateCoverLetterResponse)
def generate_cover_letter_endpoint(
    payload: schemas.GenerateCoverLetterRequest,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    """
    Generate a tailored cover letter for a CV against a specific job description.
    Returns 3-4 paragraphs of plain text, ready to copy or download.
    """
    cv = db.query(models.CV).filter(
        models.CV.id == payload.cv_id,
        models.CV.owner_id == current_user.id,
    ).first()

    if not cv:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="CV not found")

    cv_dict = {
        "_full_name":  f"{current_user.first_name} {current_user.last_name}",
        "personal":    cv.personal   or {},
        "experience":  cv.experience or [],
        "skills":      cv.skills     or {},
        "summary":     cv.summary    or {},
        "education":   cv.education  or [],
    }

    try:
        letter = generate_cover_letter(cv_dict, payload.job_description, payload.tone)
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
        logger.error("Cover letter generation failed for cv_id=%s: %s", payload.cv_id, e)
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="AI service error. Please try again.",
        )

    return schemas.GenerateCoverLetterResponse(cover_letter=letter)


# ── 5. Skills gap analysis ────────────────────────────────────────
@router.post("/skills-gap", response_model=schemas.SkillsGapResponse)
def skills_gap_analysis(
    payload: schemas.SkillsGapRequest,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    """
    Compare the CV's skills against what the target job title requires in the
    Saudi job market, then return:
      - matched_skills            : skills the candidate already has for the role
      - missing_critical_skills   : gaps ranked P1–P3 by hiring impact
      - nice_to_have_skills       : bonus skills that would strengthen the application
      - readiness_percentage      : 0–100 role-readiness estimate
      - summary                   : coaching paragraph with the top next step
    """
    cv = db.query(models.CV).filter(
        models.CV.id == payload.cv_id,
        models.CV.owner_id == current_user.id,
    ).first()

    if not cv:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="CV not found")

    cv_dict = {
        "skills":     cv.skills     or {},
        "experience": cv.experience or [],
        "education":  cv.education  or [],
    }

    try:
        result = analyze_skills_gap(cv_dict, payload.target_job_title.strip())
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
        logger.error("Skills gap analysis failed for cv_id=%s: %s", payload.cv_id, e)
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="AI service error. Please try again.",
        )

    return schemas.SkillsGapResponse(
        target_job_title=payload.target_job_title.strip(),
        readiness_percentage=result["readiness_percentage"],
        matched_skills=result["matched_skills"],
        missing_critical_skills=[
            schemas.SkillGapItem(**item) for item in result["missing_critical_skills"]
        ],
        nice_to_have_skills=[
            schemas.SkillGapItem(**item) for item in result["nice_to_have_skills"]
        ],
        summary=result["summary"],
    )
