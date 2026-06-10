"""
Pytest configuration and shared fixtures for SmartCV backend tests.

Sets up an isolated SQLite file-based test database, overrides the FastAPI
dependency so every request during tests uses that DB, and drops/recreates
tables between tests for full isolation.
"""
import os

# ── Must be set before any app module is imported ─────────────────
os.environ.setdefault("SECRET_KEY", "pytest-only-secret-key-not-for-production")
os.environ["DATABASE_URL"] = "sqlite:///./smartcv_test.db"
os.environ.setdefault("GROQ_API_KEY", "")
os.environ.setdefault("SERPER_KEY", "")
os.environ.setdefault("COURSERA_API_KEY", "")

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import sessionmaker

from database import Base, get_db, engine  # engine now points to smartcv_test.db
from main import app  # triggers create_tables() + migrations on the test DB

TestSession = sessionmaker(bind=engine, autocommit=False, autoflush=False)


def override_get_db():
    db = TestSession()
    try:
        yield db
    finally:
        db.close()


app.dependency_overrides[get_db] = override_get_db


# ── Per-test DB isolation ─────────────────────────────────────────

@pytest.fixture(autouse=True)
def clean_db():
    """Drop and recreate all tables before each test."""
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    yield


# ── Core fixtures ─────────────────────────────────────────────────

@pytest.fixture
def client():
    return TestClient(app)


@pytest.fixture
def user_payload():
    return {
        "first_name": "Ali",
        "last_name": "Khalid",
        "email": "ali@example.com",
        "password": "securepass1",
    }


@pytest.fixture
def second_user_payload():
    return {
        "first_name": "Sara",
        "last_name": "Ahmad",
        "email": "sara@example.com",
        "password": "securepass2",
    }


@pytest.fixture
def token(client, user_payload):
    """Register a user and return their access token."""
    resp = client.post("/auth/register", json=user_payload)
    assert resp.status_code == 201, resp.text
    return resp.json()["access_token"]


@pytest.fixture
def auth_headers(token):
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def second_token(client, second_user_payload):
    resp = client.post("/auth/register", json=second_user_payload)
    assert resp.status_code == 201, resp.text
    return resp.json()["access_token"]


@pytest.fixture
def second_auth_headers(second_token):
    return {"Authorization": f"Bearer {second_token}"}


@pytest.fixture
def cv_payload():
    return {
        "title": "My Test CV",
        "template": "classic_ats",
        "tone": "professional",
        "personal": {"professional_title": "Software Engineer", "phone": "0501234567", "location": "Riyadh"},
        "education": [{"degree": "BSc Computer Science", "institution": "KAU", "start_year": "2018", "end_year": "2022"}],
        "experience": [{"title": "Developer", "company": "Acme", "start_date": "2022-01", "end_date": "2024-01", "raw_notes": "Built APIs and dashboards"}],
        "skills": {"technical": ["Python", "SQL"], "soft": ["Communication"], "tools": ["Docker"], "languages": ["Arabic", "English"]},
        "summary": {"user_input": "Passionate developer"},
        "projects": [],
    }


@pytest.fixture
def created_cv(client, auth_headers, cv_payload):
    """Create a CV and return the response JSON."""
    resp = client.post("/cvs/", json=cv_payload, headers=auth_headers)
    assert resp.status_code == 201, resp.text
    return resp.json()
