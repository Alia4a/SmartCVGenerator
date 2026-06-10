"""Tests for /users/me — profile read, update, password change, delete."""
import pytest


class TestGetMe:
    def test_get_me_returns_user_data(self, client, auth_headers, user_payload):
        resp = client.get("/users/me", headers=auth_headers)
        assert resp.status_code == 200
        data = resp.json()
        assert data["email"] == user_payload["email"]
        assert data["first_name"] == user_payload["first_name"]
        assert data["last_name"] == user_payload["last_name"]
        assert "hashed_password" not in data

    def test_get_me_no_auth_returns_403(self, client):
        resp = client.get("/users/me")
        assert resp.status_code == 403

    def test_get_me_bad_token_returns_401(self, client):
        resp = client.get("/users/me", headers={"Authorization": "Bearer fake.token.here"})
        assert resp.status_code == 401


class TestUpdateProfile:
    def test_update_name_returns_updated_user(self, client, auth_headers):
        resp = client.put("/users/me", json={"first_name": "Mohammed"}, headers=auth_headers)
        assert resp.status_code == 200
        assert resp.json()["first_name"] == "Mohammed"

    def test_update_university(self, client, auth_headers):
        resp = client.put("/users/me", json={"university": "KFUPM"}, headers=auth_headers)
        assert resp.status_code == 200
        assert resp.json()["university"] == "KFUPM"

    def test_update_empty_body_is_noop(self, client, auth_headers, user_payload):
        resp = client.put("/users/me", json={}, headers=auth_headers)
        assert resp.status_code == 200
        assert resp.json()["first_name"] == user_payload["first_name"]


class TestChangePassword:
    def test_change_password_success(self, client, auth_headers, user_payload):
        resp = client.put("/users/me/password", json={
            "current_password": user_payload["password"],
            "new_password": "newpassword123",
        }, headers=auth_headers)
        assert resp.status_code == 200
        assert "updated" in resp.json()["message"].lower()

    def test_new_password_allows_login(self, client, auth_headers, user_payload):
        client.put("/users/me/password", json={
            "current_password": user_payload["password"],
            "new_password": "newpassword123",
        }, headers=auth_headers)
        login = client.post("/auth/login", json={
            "email": user_payload["email"],
            "password": "newpassword123",
        })
        assert login.status_code == 200

    def test_wrong_current_password_returns_400(self, client, auth_headers):
        resp = client.put("/users/me/password", json={
            "current_password": "wrongcurrent",
            "new_password": "newpassword123",
        }, headers=auth_headers)
        assert resp.status_code == 400

    def test_new_password_too_short_returns_422(self, client, auth_headers, user_payload):
        resp = client.put("/users/me/password", json={
            "current_password": user_payload["password"],
            "new_password": "short",
        }, headers=auth_headers)
        assert resp.status_code == 422


class TestDeleteAccount:
    def test_delete_account_removes_user(self, client, auth_headers):
        resp = client.delete("/users/me", headers=auth_headers)
        assert resp.status_code == 200

    def test_deleted_token_is_rejected(self, client, auth_headers):
        client.delete("/users/me", headers=auth_headers)
        me = client.get("/users/me", headers=auth_headers)
        assert me.status_code == 401
