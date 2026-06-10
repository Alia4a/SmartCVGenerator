from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from auth import get_current_user
from database import get_db
import models
import schemas
from services.email_finder import find_hr_emails
from services.email_drafter import draft_application_email
from services.email_sender import send_application
from services.pdf import generate_cv_pdf

router = APIRouter(prefix="/recruiter-outreach", tags=["Recruiter Outreach"])


@router.post("/find-hr-emails", response_model=schemas.RecruiterFindHREmailsResponse)
def find_hr_emails_endpoint(
    payload: schemas.RecruiterFindHREmailsRequest,
    current_user: models.User = Depends(get_current_user),
):
    """
    Automated pipeline: extract company domain → generate HR email patterns →
    verify each with Gamalogic → return only valid emails.

    Uses ~1 Gamalogic credit per pattern checked (stops after 3 valid hits).
    """
    if not payload.company_name.strip():
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="company_name is required.",
        )

    try:
        result = find_hr_emails(
            company=payload.company_name.strip(),
            apply_url=payload.apply_url.strip(),
        )
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    except RuntimeError as e:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(e))

    return schemas.RecruiterFindHREmailsResponse(
        verified_emails  = [schemas.EmailCandidate(**e) for e in result["verified_emails"]],
        suggested_emails = [schemas.EmailCandidate(**e) for e in result["suggested_emails"]],
        is_catch_all     = result["is_catch_all"],
        unreachable      = result["unreachable"],
        domain           = result["domain"],
        company          = payload.company_name.strip(),
    )


@router.post("/send", response_model=schemas.RecruiterSendResponse)
def send_applications(
    payload: schemas.RecruiterSendRequest,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    """
    Draft a personalized email, attach the CV PDF, and send to selected HR contacts.
    Requires RESEND_API_KEY in .env.
    """
    cv = db.query(models.CV).filter(
        models.CV.id == payload.cv_id,
        models.CV.owner_id == current_user.id,
    ).first()
    if not cv:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="CV not found.")

    recipients = [r for r in payload.recipients if r.email]
    if not recipients:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="No recipients with email addresses provided.",
        )

    try:
        pdf_bytes = generate_cv_pdf(user=current_user, cv=cv)
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to generate CV PDF: {e}",
        )

    personal = cv.personal or {}
    applicant_name = (
        f"{personal.get('first_name', '')} {personal.get('last_name', '')}".strip()
        or current_user.full_name
    )
    safe_name = applicant_name.replace(" ", "_") if applicant_name else "CV"
    cv_filename = f"{safe_name}_CV.pdf"

    cv_data = {
        "personal":   cv.personal,
        "skills":     cv.skills,
        "summary":    cv.summary,
        "experience": cv.experience,
    }

    sent_count = 0
    errors = []

    for recipient in recipients:
        try:
            email_content = draft_application_email(
                cv_data=cv_data,
                company=payload.company,
                recipient_name=recipient.name or "Hiring Team",
            )
            send_application(
                recipient_email=recipient.email,
                recipient_name=recipient.name or "Hiring Team",
                subject=email_content["subject"],
                body_html=email_content["body_html"],
                pdf_bytes=pdf_bytes,
                cv_filename=cv_filename,
            )
            sent_count += 1
        except ValueError as e:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
        except Exception as e:
            errors.append(f"{recipient.email}: {e}")

    if sent_count == 0 and errors:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"All sends failed: {'; '.join(errors)}",
        )

    return schemas.RecruiterSendResponse(
        sent_count=sent_count,
        failed_count=len(errors),
    )
