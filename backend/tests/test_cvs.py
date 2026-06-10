"""Tests for /cvs — full CRUD, ownership isolation, and ATS score endpoint."""
import pytest


class TestCreateCV:
    def test_create_cv_returns_201(self, client, auth_headers, cv_payload):
        resp = client.post("/cvs/", json=cv_payload, headers=auth_headers)
        assert resp.status_code == 201
        data = resp.json()
        assert data["title"] == cv_payload["title"]
        assert data["template"] == cv_payload["template"]
        assert data["is_generated"] is False
        assert data["owner_id"] is not None

    def test_create_cv_defaults_are_applied(self, client, auth_headers):
        resp = client.post("/cvs/", json={}, headers=auth_headers)
        assert resp.status_code == 201
        data = resp.json()
        assert data["title"] == "My CV"
        assert data["tone"] == "professional"

    def test_create_cv_no_auth_returns_403(self, client, cv_payload):
        resp = client.post("/cvs/", json=cv_payload)
        assert resp.status_code == 403

    def test_create_multiple_cvs(self, client, auth_headers, cv_payload):
        cv_payload["title"] = "CV One"
        client.post("/cvs/", json=cv_payload, headers=auth_headers)
        cv_payload["title"] = "CV Two"
        client.post("/cvs/", json=cv_payload, headers=auth_headers)
        resp = client.get("/cvs/", headers=auth_headers)
        assert len(resp.json()) == 2


class TestListCVs:
    def test_list_returns_empty_for_new_user(self, client, auth_headers):
        resp = client.get("/cvs/", headers=auth_headers)
        assert resp.status_code == 200
        assert resp.json() == []

    def test_list_returns_only_own_cvs(self, client, auth_headers, second_auth_headers, cv_payload):
        client.post("/cvs/", json=cv_payload, headers=auth_headers)
        resp = client.get("/cvs/", headers=second_auth_headers)
        assert resp.json() == []

    def test_list_item_shape(self, client, auth_headers, cv_payload):
        client.post("/cvs/", json=cv_payload, headers=auth_headers)
        items = client.get("/cvs/", headers=auth_headers).json()
        item = items[0]
        assert "id" in item
        assert "title" in item
        assert "ats_score" in item
        assert "updated_at" in item
        assert "personal" not in item  # list view is summary only


class TestGetCV:
    def test_get_cv_returns_full_data(self, client, auth_headers, created_cv):
        resp = client.get(f"/cvs/{created_cv['id']}", headers=auth_headers)
        assert resp.status_code == 200
        assert resp.json()["id"] == created_cv["id"]
        assert "personal" in resp.json()

    def test_get_cv_other_user_returns_404(self, client, second_auth_headers, created_cv):
        resp = client.get(f"/cvs/{created_cv['id']}", headers=second_auth_headers)
        assert resp.status_code == 404

    def test_get_nonexistent_cv_returns_404(self, client, auth_headers):
        resp = client.get("/cvs/9999", headers=auth_headers)
        assert resp.status_code == 404


class TestUpdateCV:
    def test_update_title(self, client, auth_headers, created_cv):
        resp = client.put(f"/cvs/{created_cv['id']}", json={"title": "Updated CV"}, headers=auth_headers)
        assert resp.status_code == 200
        assert resp.json()["title"] == "Updated CV"

    def test_update_resets_is_generated(self, client, auth_headers, created_cv):
        resp = client.put(f"/cvs/{created_cv['id']}", json={"tone": "creative"}, headers=auth_headers)
        assert resp.json()["is_generated"] is False

    def test_update_skills_section(self, client, auth_headers, created_cv):
        new_skills = {"technical": ["Python", "FastAPI", "Kubernetes"], "soft": [], "tools": [], "languages": []}
        resp = client.put(f"/cvs/{created_cv['id']}", json={"skills": new_skills}, headers=auth_headers)
        assert resp.status_code == 200
        assert resp.json()["skills"]["technical"] == ["Python", "FastAPI", "Kubernetes"]

    def test_update_other_user_cv_returns_404(self, client, second_auth_headers, created_cv):
        resp = client.put(f"/cvs/{created_cv['id']}", json={"title": "Hack"}, headers=second_auth_headers)
        assert resp.status_code == 404


class TestDeleteCV:
    def test_delete_cv_removes_it(self, client, auth_headers, created_cv):
        resp = client.delete(f"/cvs/{created_cv['id']}", headers=auth_headers)
        assert resp.status_code == 200
        assert "deleted" in resp.json()["message"].lower()

    def test_deleted_cv_is_gone(self, client, auth_headers, created_cv):
        client.delete(f"/cvs/{created_cv['id']}", headers=auth_headers)
        resp = client.get(f"/cvs/{created_cv['id']}", headers=auth_headers)
        assert resp.status_code == 404

    def test_delete_other_user_cv_returns_404(self, client, second_auth_headers, created_cv):
        resp = client.delete(f"/cvs/{created_cv['id']}", headers=second_auth_headers)
        assert resp.status_code == 404


class TestATSScore:
    def test_score_before_generation_returns_400(self, client, auth_headers, created_cv):
        resp = client.get(f"/cvs/{created_cv['id']}/score", headers=auth_headers)
        assert resp.status_code == 400
        assert "not been generated" in resp.json()["detail"].lower()

    def test_score_nonexistent_cv_returns_404(self, client, auth_headers):
        resp = client.get("/cvs/9999/score", headers=auth_headers)
        assert resp.status_code == 404
