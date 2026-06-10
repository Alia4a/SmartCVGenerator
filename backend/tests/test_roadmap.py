"""Tests for POST /roadmap/generate — Groq and Coursera are fully mocked."""
from unittest.mock import patch
import pytest

MOCK_ROADMAP = {
    "target_role": "Data Scientist",
    "timeline_months": 6,
    "readiness_score": 40,
    "weekly_hours_estimate": 10,
    "summary": "You have a solid Python base. Prioritise ML frameworks next.",
    "milestones": [
        {
            "month_start": 1,
            "month_end": 2,
            "title": "Python for Data Analysis",
            "description": "Master pandas and numpy for data wrangling.",
            "type": "skill",
            "priority": "critical",
            "courses": [
                {
                    "title": "Python for Data Science",
                    "institution": "IBM",
                    "url": "https://www.coursera.org/learn/python-for-applied-data-science-ai",
                    "rating": 4.6,
                    "duration": "5 weeks",
                }
            ],
        },
        {
            "month_start": 3,
            "month_end": 4,
            "title": "Machine Learning Fundamentals",
            "description": "Learn scikit-learn and model evaluation techniques.",
            "type": "certification",
            "priority": "critical",
            "courses": [],
        },
        {
            "month_start": 5,
            "month_end": 6,
            "title": "Capstone Project",
            "description": "Build and deploy an end-to-end ML pipeline.",
            "type": "project",
            "priority": "important",
            "courses": [],
        },
    ],
}


class TestGenerateRoadmap:
    def test_generate_roadmap_returns_full_response(self, client, auth_headers):
        with patch("routers.roadmap.build_roadmap", return_value=MOCK_ROADMAP):
            resp = client.post("/roadmap/generate", json={
                "target_role": "Data Scientist",
                "timeline_months": 6,
            }, headers=auth_headers)
        assert resp.status_code == 200
        data = resp.json()
        assert data["target_role"] == "Data Scientist"
        assert data["timeline_months"] == 6
        assert data["readiness_score"] == 40
        assert data["weekly_hours_estimate"] == 10
        assert len(data["milestones"]) == 3

    def test_milestone_shape_is_correct(self, client, auth_headers):
        with patch("routers.roadmap.build_roadmap", return_value=MOCK_ROADMAP):
            resp = client.post("/roadmap/generate", json={
                "target_role": "Data Scientist",
                "timeline_months": 6,
            }, headers=auth_headers)
        milestone = resp.json()["milestones"][0]
        assert milestone["month_start"] == 1
        assert milestone["month_end"] == 2
        assert milestone["type"] == "skill"
        assert milestone["priority"] == "critical"
        assert len(milestone["courses"]) == 1
        assert milestone["courses"][0]["institution"] == "IBM"

    def test_generate_roadmap_with_cv_id(self, client, auth_headers, created_cv):
        with patch("routers.roadmap.build_roadmap", return_value=MOCK_ROADMAP):
            resp = client.post("/roadmap/generate", json={
                "target_role": "Data Scientist",
                "timeline_months": 6,
                "cv_id": created_cv["id"],
            }, headers=auth_headers)
        assert resp.status_code == 200

    def test_generate_roadmap_cv_not_found_returns_404(self, client, auth_headers):
        resp = client.post("/roadmap/generate", json={
            "target_role": "Data Scientist",
            "timeline_months": 6,
            "cv_id": 9999,
        }, headers=auth_headers)
        assert resp.status_code == 404

    def test_generate_roadmap_other_user_cv_returns_404(self, client, second_auth_headers, created_cv):
        resp = client.post("/roadmap/generate", json={
            "target_role": "Data Scientist",
            "timeline_months": 6,
            "cv_id": created_cv["id"],
        }, headers=second_auth_headers)
        assert resp.status_code == 404

    def test_all_valid_timelines_accepted(self, client, auth_headers):
        for months in [3, 6, 9, 12]:
            with patch("routers.roadmap.build_roadmap", return_value={**MOCK_ROADMAP, "timeline_months": months}):
                resp = client.post("/roadmap/generate", json={
                    "target_role": "Engineer",
                    "timeline_months": months,
                }, headers=auth_headers)
            assert resp.status_code == 200, f"Failed for timeline_months={months}"


class TestRoadmapValidation:
    def test_empty_role_returns_422(self, client, auth_headers):
        resp = client.post("/roadmap/generate", json={
            "target_role": "   ",
            "timeline_months": 6,
        }, headers=auth_headers)
        assert resp.status_code == 422

    def test_invalid_timeline_returns_422(self, client, auth_headers):
        for bad_months in [0, 1, 4, 7, 24]:
            resp = client.post("/roadmap/generate", json={
                "target_role": "Engineer",
                "timeline_months": bad_months,
            }, headers=auth_headers)
            assert resp.status_code == 422, f"Expected 422 for timeline_months={bad_months}"

    def test_missing_role_returns_422(self, client, auth_headers):
        resp = client.post("/roadmap/generate", json={"timeline_months": 6}, headers=auth_headers)
        assert resp.status_code == 422

    def test_no_auth_returns_403(self, client):
        resp = client.post("/roadmap/generate", json={
            "target_role": "Engineer",
            "timeline_months": 6,
        })
        assert resp.status_code == 403


class TestRoadmapErrorHandling:
    def test_groq_rate_limit_returns_429(self, client, auth_headers):
        from groq import RateLimitError
        import httpx
        request = httpx.Request("POST", "https://api.groq.com/openai/v1/chat/completions")
        response = httpx.Response(429, request=request)
        mock_exc = RateLimitError("rate limit", response=response, body=None)
        with patch("routers.roadmap.build_roadmap", side_effect=mock_exc):
            resp = client.post("/roadmap/generate", json={
                "target_role": "Engineer",
                "timeline_months": 6,
            }, headers=auth_headers)
        assert resp.status_code == 429

    def test_generic_error_returns_502(self, client, auth_headers):
        with patch("routers.roadmap.build_roadmap", side_effect=Exception("unexpected")):
            resp = client.post("/roadmap/generate", json={
                "target_role": "Engineer",
                "timeline_months": 6,
            }, headers=auth_headers)
        assert resp.status_code == 502
        assert resp.json()["detail"] == "Roadmap generation failed. Please try again."
