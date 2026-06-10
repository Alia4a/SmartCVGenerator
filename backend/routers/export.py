from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import Response
from sqlalchemy.orm import Session

from auth import get_current_user
from database import get_db
import models
from services.pdf import generate_cv_pdf

router = APIRouter(prefix="/export", tags=["Export"])


@router.get("/cv/{cv_id}/pdf")
def export_cv_pdf(
    cv_id: int,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    """
    Generate and stream a PDF of the specified CV.
    The CV must have been generated (POST /ai/generate) beforehand.
    """
    cv = db.query(models.CV).filter(
        models.CV.id == cv_id,
        models.CV.owner_id == current_user.id,
    ).first()

    if not cv:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="CV not found")

    if not cv.is_generated:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="CV must be AI-generated before export. Call POST /ai/generate first.",
        )

    try:
        pdf_bytes = generate_cv_pdf(user=current_user, cv=cv)
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"PDF generation failed: {str(e)}",
        )

    filename = f"{current_user.full_name.replace(' ', '_')}_CV.pdf"

    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "Content-Length": str(len(pdf_bytes)),
        },
    )
