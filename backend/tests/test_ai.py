"""Tests for /ai — all Groq calls are mocked so no API key is needed."""
from unittest.mock import patch, MagicMock
import pytest

# ── Shared mock return values ─────────────────────────────────────

MOCK_BULLETS = ["Led backend migration saving 30% latency", "Implemented CI/CD pipeline for 5 services"]

MOCK_SUMMARY = "Experienced software engineer with 3 years building scalable APIs in the Saudi fintech sector."

MOCK_ENHANCED_CV = {
    "tone": "professional",
    "personal": {"professional_title": "Software Engineer", "phone": "0501234567", "location": "Riyadh"},
    "education": [{"degree": "BSc CS", "institution": "KAU"}],
    "experience": [
        {"title": "Developer", "company": "Acme", "bullets": MOCK_BULLETS}
    ],
    "skills": {"technical": ["Python"], "soft": [], "tools": [], "languages": []},
    "summary": {"generated_text": MOCK_SUMMARY},
    "projects": [],
}

MOCK_ATS_SCORES = {
    "ats_score": 82.5,
    "content_clarity": 78.0,
    "keyword_density": 71.0,
    "format_score": 90.0,
    "preservation_score": 88.0,
}

MOCK_COVER_LETTER = (
    "Dear Hiring Manager,\n\nI am excited to apply for this role...\n\n"
    "Sincerely,\nAli Khalid"
)

MOCK_SKILLS_GAP = {
    "readiness_percentage": 65,
    "matched_skills": ["Python", "SQL"],
    "missing_critical_skills": [
        {"skill": "Docker", "priority": 1, "reason": "Required for deployment pipelines"},
    ],
    "nice_to_have_skills": [
        {"skill": "Kubernetes", "priority": 3, "reason": "Nice addition for senior roles"},
    ],
    "summary": "You have strong foundations. Focus on containerisation next.",
}


class TestEnhanceBullets:
    def test_enhance_bullets_returns_list(self, client, auth_headers):
        with patch("routers.ai.enhance_experience_bullets", return_value=MOCK_BULLETS):
            resp = client.post("/ai/enhance-bullets", json={
                "title": "Backend Developer",
                "company": "TechCorp",
                "raw_notes": "Built APIs, managed servers",
                "tone": "professional",
            }, headers=auth_headers)
        assert resp.status_code == 200
        assert resp.json()["bullets"] == MOCK_BULLETS

    def test_enhance_bullets_requires_auth(self, client):
        resp = client.post("/ai/enhance-bullets", json={
            "title": "Dev", "company": "Co", "raw_notes": "Work",
        })
        assert resp.status_code == 403

    def test_enhance_bullets_missing_fields_returns_422(self, client, auth_headers):
        resp = client.post("/ai/enhance-bullets", json={"title": "Dev"}, headers=auth_headers)
        assert resp.status_code == 422

    def test_enhance_bullets_groq_error_returns_502(self, client, auth_headers):
        with patch("routers.ai.enhance_experience_bullets", side_effect=Exception("Groq down")):
            resp = client.post("/ai/enhance-bullets", json={
                "title": "Dev", "company": "Co", "raw_notes": "Built things",
            }, headers=auth_headers)
        assert resp.status_code == 502
        assert resp.json()["detail"] == "AI service error. Please try again."


class TestGenerateSummary:
    def test_generate_summary_returns_text(self, client, auth_headers):
        with patch("routers.ai.generate_professional_summary", return_value=MOCK_SUMMARY):
            resp = client.post("/ai/generate-summary", json={
                "expertise": "Python, FastAPI",
                "tone": "professional",
            }, headers=auth_headers)
        assert resp.status_code == 200
        assert resp.json()["summary"] == MOCK_SUMMARY

    def test_generate_summary_with_optional_fields(self, client, auth_headers):
        with patch("routers.ai.generate_professional_summary", return_value=MOCK_SUMMARY):
            resp = client.post("/ai/generate-summary", json={
                "expertise": "Data Science",
                "career_goal": "Lead AI team",
                "extra_context": "5 years experience",
                "experience_titles": ["Data Analyst", "ML Engineer"],
                "tone": "confident",
            }, headers=auth_headers)
        assert resp.status_code == 200

    def test_generate_summary_requires_auth(self, client):
        resp = client.post("/ai/generate-summary", json={"expertise": "Python"})
        assert resp.status_code == 403


class TestGenerateCV:
    def test_generate_cv_marks_as_generated(self, client, auth_headers, created_cv):
        with patch("routers.ai.generate_full_cv", return_value=MOCK_ENHANCED_CV), \
             patch("routers.ai.compute_ats_scores", return_value=MOCK_ATS_SCORES):
            resp = client.post("/ai/generate", json={"cv_id": created_cv["id"]}, headers=auth_headers)
        assert resp.status_code == 200
        data = resp.json()
        assert data["cv_id"] == created_cv["id"]
        assert data["ats_score"] == MOCK_ATS_SCORES["ats_score"]
        assert "generated" in data["message"].lower()

    def test_generate_cv_persists_scores(self, client, auth_headers, created_cv):
        with patch("routers.ai.generate_full_cv", return_value=MOCK_ENHANCED_CV), \
             patch("routers.ai.compute_ats_scores", return_value=MOCK_ATS_SCORES):
            client.post("/ai/generate", json={"cv_id": created_cv["id"]}, headers=auth_headers)

        score_resp = client.get(f"/cvs/{created_cv['id']}/score", headers=auth_headers)
        assert score_resp.status_code == 200
        assert score_resp.json()["ats_score"] == MOCK_ATS_SCORES["ats_score"]
        assert score_resp.json()["format_score"] == MOCK_ATS_SCORES["format_score"]

    def test_generate_cv_not_found_returns_404(self, client, auth_headers):
        with patch("routers.ai.generate_full_cv", return_value=MOCK_ENHANCED_CV), \
             patch("routers.ai.compute_ats_scores", return_value=MOCK_ATS_SCORES):
            resp = client.post("/ai/generate", json={"cv_id": 9999}, headers=auth_headers)
        assert resp.status_code == 404

    def test_generate_cv_other_user_returns_404(self, client, second_auth_headers, created_cv):
        with patch("routers.ai.generate_full_cv", return_value=MOCK_ENHANCED_CV), \
             patch("routers.ai.compute_ats_scores", return_value=MOCK_ATS_SCORES):
            resp = client.post("/ai/generate", json={"cv_id": created_cv["id"]}, headers=second_auth_headers)
        assert resp.status_code == 404


class TestCoverLetter:
    def test_generate_cover_letter_returns_text(self, client, auth_headers, created_cv):
        with patch("routers.ai.generate_cover_letter", return_value=MOCK_COVER_LETTER):
            resp = client.post("/ai/generate-cover-letter", json={
                "cv_id": created_cv["id"],
                "job_description": "We are looking for a Python developer...",
                "tone": "professional",
            }, headers=auth_headers)
        assert resp.status_code == 200
        assert resp.json()["cover_letter"] == MOCK_COVER_LETTER

    def test_cover_letter_cv_not_found_returns_404(self, client, auth_headers):
        with patch("routers.ai.generate_cover_letter", return_value=MOCK_COVER_LETTER):
            resp = client.post("/ai/generate-cover-letter", json={
                "cv_id": 9999,
                "job_description": "Some job",
            }, headers=auth_headers)
        assert resp.status_code == 404

    def test_cover_letter_missing_job_description_returns_422(self, client, auth_headers, created_cv):
        resp = client.post("/ai/generate-cover-letter", json={
            "cv_id": created_cv["id"],
        }, headers=auth_headers)
        assert resp.status_code == 422


class TestSkillsGap:
    def test_skills_gap_returns_analysis(self, client, auth_headers, created_cv):
        with patch("routers.ai.analyze_skills_gap", return_value=MOCK_SKILLS_GAP):
            resp = client.post("/ai/skills-gap", json={
                "cv_id": created_cv["id"],
                "target_job_title": "DevOps Engineer",
            }, headers=auth_headers)
        assert resp.status_code == 200
        data = resp.json()
        assert data["target_job_title"] == "DevOps Engineer"
        assert data["readiness_percentage"] == 65
        assert "Python" in data["matched_skills"]
        assert len(data["missing_critical_skills"]) == 1
        assert data["missing_critical_skills"][0]["skill"] == "Docker"

    def test_skills_gap_cv_not_found_returns_404(self, client, auth_headers):
        with patch("routers.ai.analyze_skills_gap", return_value=MOCK_SKILLS_GAP):
            resp = client.post("/ai/skills-gap", json={
                "cv_id": 9999,
                "target_job_title": "Engineer",
            }, headers=auth_headers)
        assert resp.status_code == 404

    def test_skills_gap_requires_auth(self, client, created_cv):
        resp = client.post("/ai/skills-gap", json={
            "cv_id": created_cv["id"],
            "target_job_title": "Engineer",
        })
        assert resp.status_code == 403
