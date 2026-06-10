from __future__ import annotations
from datetime import datetime
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, EmailStr, Field, field_validator


# ══════════════════════════════════════════════════════════════════
# AUTH
# ══════════════════════════════════════════════════════════════════

class RegisterRequest(BaseModel):
    first_name: str
    last_name: str
    email: EmailStr
    password: str
    university: Optional[str] = None
    account_type: str = "general"   # "general" | "student"

    @field_validator("password")
    @classmethod
    def password_length(cls, v: str) -> str:
        if len(v) < 8:
            raise ValueError("Password must be at least 8 characters")
        return v


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"


# ══════════════════════════════════════════════════════════════════
# USER
# ══════════════════════════════════════════════════════════════════

class UserResponse(BaseModel):
    id: int
    first_name: str
    last_name: str
    email: str
    university: Optional[str]
    account_type: str = "general"
    is_active: bool
    created_at: datetime

    model_config = {"from_attributes": True}


class UpdateUserRequest(BaseModel):
    first_name: Optional[str] = None
    last_name: Optional[str] = None
    university: Optional[str] = None


class ChangePasswordRequest(BaseModel):
    current_password: str
    new_password: str

    @field_validator("new_password")
    @classmethod
    def password_length(cls, v: str) -> str:
        if len(v) < 8:
            raise ValueError("Password must be at least 8 characters")
        return v


# ══════════════════════════════════════════════════════════════════
# CV — sub-schemas (used inside CV JSON fields)
# ══════════════════════════════════════════════════════════════════

class PersonalInfo(BaseModel):
    professional_title: Optional[str] = None
    phone: Optional[str] = None
    location: Optional[str] = None
    github: Optional[str] = None


class EducationEntry(BaseModel):
    degree: str
    institution: str
    start_year: Optional[str] = None
    end_year: Optional[str] = None
    gpa: Optional[str] = None
    coursework: Optional[str] = None


class ExperienceEntry(BaseModel):
    title: str
    company: str
    start_date: Optional[str] = None
    end_date: Optional[str] = None
    raw_notes: Optional[str] = None       # What the user typed
    bullets: Optional[List[str]] = None   # AI-generated bullets (populated after generation)


class ProjectEntry(BaseModel):
    name: str
    description: Optional[str] = None
    technologies: Optional[str] = None
    url: Optional[str] = None
    bullets: Optional[List[str]] = None


class SkillsData(BaseModel):
    technical: List[str] = []
    soft: List[str] = []
    tools: List[str] = []
    languages: List[str] = []


class SummaryData(BaseModel):
    user_input: Optional[str] = None       # Keywords/notes from user
    career_goal: Optional[str] = None
    extra_context: Optional[str] = None
    generated_text: Optional[str] = None  # AI-generated paragraph


# ══════════════════════════════════════════════════════════════════
# CV — top-level CRUD schemas
# ══════════════════════════════════════════════════════════════════

class CreateCVRequest(BaseModel):
    title: str = "My CV"
    template: str = "classic_ats"
    tone: str = "professional"
    personal: Optional[Dict[str, Any]] = Field(default_factory=dict)
    education: Optional[List[Dict[str, Any]]] = Field(default_factory=list)
    experience: Optional[List[Dict[str, Any]]] = Field(default_factory=list)
    skills: Optional[Dict[str, Any]] = Field(default_factory=dict)
    summary: Optional[Dict[str, Any]] = Field(default_factory=dict)
    projects: Optional[List[Dict[str, Any]]] = Field(default_factory=list)


class UpdateCVRequest(BaseModel):
    title: Optional[str] = None
    template: Optional[str] = None
    tone: Optional[str] = None
    personal: Optional[Dict[str, Any]] = None
    education: Optional[List[Dict[str, Any]]] = None
    experience: Optional[List[Dict[str, Any]]] = None
    skills: Optional[Dict[str, Any]] = None
    summary: Optional[Dict[str, Any]] = None
    projects: Optional[List[Dict[str, Any]]] = None


class ATSScores(BaseModel):
    ats_score: Optional[float]
    content_clarity: Optional[float]
    keyword_density: Optional[float]
    format_score: Optional[float]
    preservation_score: Optional[float]


class CVResponse(BaseModel):
    id: int
    owner_id: int
    title: str
    template: str
    tone: str
    personal: Dict[str, Any]
    education: List[Dict[str, Any]]
    experience: List[Dict[str, Any]]
    skills: Dict[str, Any]
    summary: Dict[str, Any]
    projects: List[Dict[str, Any]]
    is_generated: bool
    ats_score: Optional[float]
    content_clarity: Optional[float]
    keyword_density: Optional[float]
    format_score: Optional[float]
    preservation_score: Optional[float]
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class CVListItem(BaseModel):
    id: int
    title: str
    template: str
    is_generated: bool
    ats_score: Optional[float]
    updated_at: datetime

    model_config = {"from_attributes": True}


# ══════════════════════════════════════════════════════════════════
# AI
# ══════════════════════════════════════════════════════════════════

class EnhanceBulletsRequest(BaseModel):
    title: str
    company: str
    raw_notes: str
    tone: str = "professional"


class EnhanceBulletsResponse(BaseModel):
    bullets: List[str]


class GenerateSummaryRequest(BaseModel):
    expertise: str
    career_goal: Optional[str] = None
    extra_context: Optional[str] = None
    experience_titles: List[str] = []
    tone: str = "professional"


class GenerateSummaryResponse(BaseModel):
    summary: str


class GenerateCVRequest(BaseModel):
    cv_id: int


class GenerateCVResponse(BaseModel):
    cv_id: int
    message: str
    ats_score: float


# ══════════════════════════════════════════════════════════════════
# COVER LETTER
# ══════════════════════════════════════════════════════════════════

class GenerateCoverLetterRequest(BaseModel):
    cv_id: int
    job_description: str
    tone: str = "professional"


class GenerateCoverLetterResponse(BaseModel):
    cover_letter: str


# ══════════════════════════════════════════════════════════════════
# JOBS & SALARY
# ══════════════════════════════════════════════════════════════════

class JobListing(BaseModel):
    title: str
    company: str
    location: str
    url: str
    snippet: str
    alignment_score: int = 0


class JobMatchResponse(BaseModel):
    cv_id: int
    jobs: List[JobListing]


class SalaryEstimate(BaseModel):
    min_sar: int
    median_sar: int
    max_sar: int
    explanation: str


class TrendingJobListing(BaseModel):
    title: str
    company: str
    location: str
    url: str


class TrendingJobGroup(BaseModel):
    display_title: str
    count: int
    listings: List[TrendingJobListing]


class TrendingJobsResponse(BaseModel):
    groups: List[TrendingJobGroup]
    total_listings_scanned: int


# ══════════════════════════════════════════════════════════════════
# SKILLS GAP ANALYSIS
# ══════════════════════════════════════════════════════════════════

class SkillsGapRequest(BaseModel):
    cv_id: int
    target_job_title: str


class SkillGapItem(BaseModel):
    skill: str
    priority: int   # 1 = most critical, 2 = important, 3 = nice-to-have
    reason: str


class SkillsGapResponse(BaseModel):
    target_job_title: str
    readiness_percentage: int
    matched_skills: List[str]
    missing_critical_skills: List[SkillGapItem]
    nice_to_have_skills: List[SkillGapItem]
    summary: str


# ══════════════════════════════════════════════════════════════════
# CAREER ROADMAP
# ══════════════════════════════════════════════════════════════════

class CourseCard(BaseModel):
    title: str
    institution: str
    url: str
    rating: Optional[float] = None
    duration: Optional[str] = None


class RoadmapMilestone(BaseModel):
    month_start: int
    month_end: int
    title: str
    description: str
    type: str       # "skill" | "certification" | "project"
    priority: str   # "critical" | "important" | "bonus"
    courses: List[CourseCard] = Field(default_factory=list)


class RoadmapRequest(BaseModel):
    target_role: str
    cv_id: Optional[int] = None
    timeline_months: int = 6    # 3 | 6 | 9 | 12


class RoadmapResponse(BaseModel):
    target_role: str
    timeline_months: int
    readiness_score: int
    milestones: List[RoadmapMilestone]
    weekly_hours_estimate: int
    summary: str


# ══════════════════════════════════════════════════════════════════
# RECRUITER OUTREACH
# ══════════════════════════════════════════════════════════════════

class RecruiterFindHREmailsRequest(BaseModel):
    company_name: str
    apply_url: str = ""


class EmailCandidate(BaseModel):
    email: str
    status: str       # "verified" | "likely" | "suggested"
    confidence: str   # "high" | "medium" | "low"


class RecruiterFindHREmailsResponse(BaseModel):
    verified_emails:  List[EmailCandidate]
    suggested_emails: List[EmailCandidate]
    is_catch_all:     bool
    unreachable:      bool
    domain:           str
    company:          str


class RecruiterContact(BaseModel):
    id: str = ""
    name: str = ""
    title: str = ""
    organization: str = ""
    email: Optional[str] = ""


class RecruiterSendRequest(BaseModel):
    cv_id: int
    recipients: List[RecruiterContact]
    company: str


class RecruiterSendResponse(BaseModel):
    sent_count: int
    failed_count: int = 0


# ══════════════════════════════════════════════════════════════════
# GENERIC
# ══════════════════════════════════════════════════════════════════

class MessageResponse(BaseModel):
    message: str
