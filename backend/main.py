"""
SmartCV Backend — FastAPI Application
======================================
Run with:
    uvicorn main:app --reload

Interactive docs:
    http://localhost:8000/docs       (Swagger UI)
    http://localhost:8000/redoc      (ReDoc)
"""
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text
from sqlalchemy.exc import OperationalError

from config import settings
from database import create_tables, engine
from routers import auth, users, cvs, ai, export
from routers.jobs import router as jobs_router
from routers.github import router as github_router
from routers.roadmap import router as roadmap_router
from routers.recruiter_outreach import router as recruiter_outreach_router

# ── Create DB tables on startup ───────────────────────────────────
create_tables()

# ── SQLite column migrations (idempotent) ─────────────────────────
# Add new columns to existing tables without Alembic.
_MIGRATIONS = [
    "ALTER TABLE users ADD COLUMN account_type VARCHAR(20) DEFAULT 'general'",
]
with engine.connect() as _conn:
    for _stmt in _MIGRATIONS:
        try:
            _conn.execute(text(_stmt))
            _conn.commit()
        except OperationalError:
            pass  # Column already exists — safe to ignore

# ── App ───────────────────────────────────────────────────────────
app = FastAPI(
    title=settings.APP_NAME,
    description="AI-powered resume builder API — SmartCV university project",
    version="1.0.0",
    docs_url="/docs",
    redoc_url="/redoc",
)

# ── CORS ──────────────────────────────────────────────────────────
# Auth uses Bearer tokens (localStorage), not cookies, so allow_credentials
# can be False — this lets us use allow_origins=["*"] without browser errors.
_origins = settings.origins_list
app.add_middleware(
    CORSMiddleware,
    allow_origins=_origins,
    allow_credentials=_origins != ["*"],  # credentials=True is incompatible with wildcard
    allow_methods=["*"],
    allow_headers=["*"],
)

# ── Routers ───────────────────────────────────────────────────────
app.include_router(auth.router)
app.include_router(users.router)
app.include_router(cvs.router)
app.include_router(ai.router)
app.include_router(export.router)
app.include_router(jobs_router)
app.include_router(github_router)
app.include_router(roadmap_router)
app.include_router(recruiter_outreach_router)


# ── Root ──────────────────────────────────────────────────────────
@app.get("/", tags=["Health"])
def root():
    return {
        "app": settings.APP_NAME,
        "status": "running",
        "docs": "/docs",
    }


@app.get("/health", tags=["Health"])
def health():
    return {"status": "ok"}
