from datetime import datetime, timezone
from sqlalchemy import Column, Integer, String, Text, Float, Boolean, DateTime, ForeignKey, JSON
from sqlalchemy.orm import relationship
from database import Base


class User(Base):
    __tablename__ = "users"

    id            = Column(Integer, primary_key=True, index=True)
    first_name    = Column(String(100), nullable=False)
    last_name     = Column(String(100), nullable=False)
    email         = Column(String(255), unique=True, index=True, nullable=False)
    hashed_password = Column(String(255), nullable=False)
    university    = Column(String(255), nullable=True)
    account_type  = Column(String(20), default="general")   # "general" | "student"
    is_active     = Column(Boolean, default=True)
    created_at    = Column(DateTime, default=lambda: datetime.now(timezone.utc))
    updated_at    = Column(DateTime, default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc))

    # Relationship: one user → many CVs
    cvs = relationship("CV", back_populates="owner", cascade="all, delete-orphan")

    @property
    def full_name(self):
        return f"{self.first_name} {self.last_name}"


class CV(Base):
    __tablename__ = "cvs"

    id         = Column(Integer, primary_key=True, index=True)
    owner_id   = Column(Integer, ForeignKey("users.id"), nullable=False)

    # Meta
    title      = Column(String(255), nullable=False, default="My CV")
    template   = Column(String(50), default="classic_ats")
    tone       = Column(String(50), default="professional")

    # ── Section data stored as JSON ─────────────────────────────────────────
    # personal: { phone, location, github, professional_title }
    personal   = Column(JSON, default=dict)

    # education: [ { degree, institution, start_year, end_year, gpa, coursework } ]
    education  = Column(JSON, default=list)

    # experience: [ { title, company, start_date, end_date, raw_notes, bullets } ]
    # raw_notes = what the user typed; bullets = AI-generated output
    experience = Column(JSON, default=list)

    # skills: { technical: [], soft: [], tools: [], languages: [] }
    skills     = Column(JSON, default=dict)

    # summary: { user_input, generated_text }
    summary    = Column(JSON, default=dict)

    # projects: [ { name, description, technologies, url } ]
    projects   = Column(JSON, default=list)

    # AI generation status
    is_generated = Column(Boolean, default=False)

    # ATS scores (computed and cached after generation)
    ats_score         = Column(Float, nullable=True)
    content_clarity   = Column(Float, nullable=True)
    keyword_density   = Column(Float, nullable=True)
    format_score      = Column(Float, nullable=True)
    preservation_score = Column(Float, nullable=True)

    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))
    updated_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc))

    # Relationship back to user
    owner = relationship("User", back_populates="cvs")
