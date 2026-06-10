"""Tests for POST /auth/register and POST /auth/login."""
import pytest


class TestRegister:
    def test_register_returns_token(self, client, user_payload):
        resp = client.post("/auth/register", json=user_payload)
        assert resp.status_code == 201
        data = resp.json()
        assert "access_token" in data
        assert data["token_type"] == "bearer"
        assert len(data["access_token"]) > 10

    def test_register_duplicate_email_returns_409(self, client, user_payload):
        client.post("/auth/register", json=user_payload)
        resp = client.post("/auth/register", json=user_payload)
        assert resp.status_code == 409
        assert "already exists" in resp.json()["detail"].lower()

    def test_register_short_password_returns_422(self, client, user_payload):
        user_payload["password"] = "short"
        resp = client.post("/auth/register", json=user_payload)
        assert resp.status_code == 422

    def test_register_invalid_email_returns_422(self, client, user_payload):
        user_payload["email"] = "not-an-email"
        resp = client.post("/auth/register", json=user_payload)
        assert resp.status_code == 422

    def test_register_student_account_type(self, client, user_payload):
        user_payload["account_type"] = "student"
        resp = client.post("/auth/register", json=user_payload)
        assert resp.status_code == 201

    def test_register_unknown_account_type_falls_back_to_general(self, client, user_payload):
        user_payload["account_type"] = "superuser"
        resp = client.post("/auth/register", json=user_payload)
        assert resp.status_code == 201
        # Verify the stored type by checking the profile
        token = resp.json()["access_token"]
        me = client.get("/users/me", headers={"Authorization": f"Bearer {token}"})
        assert me.json()["account_type"] == "general"


class TestLogin:
    def test_login_success_returns_token(self, client, user_payload):
        client.post("/auth/register", json=user_payload)
        resp = client.post("/auth/login", json={
            "email": user_payload["email"],
            "password": user_payload["password"],
        })
        assert resp.status_code == 200
        assert "access_token" in resp.json()

    def test_login_wrong_password_returns_401(self, client, user_payload):
        client.post("/auth/register", json=user_payload)
        resp = client.post("/auth/login", json={
            "email": user_payload["email"],
            "password": "wrongpassword",
        })
        assert resp.status_code == 401

    def test_login_unknown_email_returns_401(self, client):
        resp = client.post("/auth/login", json={
            "email": "ghost@example.com",
            "password": "anypassword",
        })
        assert resp.status_code == 401

    def test_login_missing_fields_returns_422(self, client):
        resp = client.post("/auth/login", json={"email": "a@b.com"})
        assert resp.status_code == 422
