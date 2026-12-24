import os

import pytest
from fastapi.testclient import TestClient
from pymongo import MongoClient
from pymongo.errors import ServerSelectionTimeoutError
from test_catalog import load
from twiggy_common.config import get_settings

DB = "twiggy_test_accounts"
PROFILE = {"diet": "veg", "allergens": ["peanut"], "city": "Bengaluru", "budget": 500}
SIGNUP = {
    "name": "Asha",
    "email": "Asha@Example.com",
    "password": "correct horse",
    "city": "pune",
    "address": {"line1": "1 Test Road"},
    "diet": "jain",
    "allergens": [],
    "default_budget": 400,
}


@pytest.fixture
def client(monkeypatch):
    env = {
        "MONGODB_DATABASE": DB,
        "JWT_SECRET": "test-secret-" * 4,
        "APP_ENV": "test",
        "AUTH_RATE_LIMIT_PER_MINUTE": "100",
        "EVAL_RATE_LIMIT_PER_MINUTE": "100",
    }
    for key, value in env.items():
        monkeypatch.setenv(key, value)
    get_settings.cache_clear()
    with MongoClient(get_settings().mongodb_uri, serverSelectionTimeoutMS=2000) as mongo:
        try:
            mongo.drop_database(DB)
        except ServerSelectionTimeoutError:
            if os.getenv("REQUIRE_MONGO"):
                raise
            pytest.skip("MongoDB is not running")
        load("seed_accounts", "scripts/seed.py").seed(mongo[DB])
        with TestClient(load("accounts_main", "services/commerce-api/app/main.py").app) as c:
            assert c.get("/health/ready").status_code == 200
            yield c
        mongo.drop_database(DB)
    get_settings.cache_clear()


def bearer(token):
    return {"authorization": f"Bearer {token}"}


def test_eval_token_creates_a_fresh_user_each_time(client):
    tokens = [client.post("/api/eval/token", json=PROFILE).json()["token"] for _ in range(2)]
    first, second = (client.get("/api/v1/users/me", headers=bearer(t)).json() for t in tokens)
    assert first["user_id"] != second["user_id"]
    assert (first["diet"], first["allergens"], first["default_budget"]) == ("veg", ["peanut"], 500)


@pytest.mark.parametrize("change", [{"allergens": ["peanuts"]}, {"city": "Atlantis"}])
def test_eval_token_rejects_bad_profiles(client, change):
    assert client.post("/api/eval/token", json=PROFILE | change).status_code == 422


def test_signup_login_and_profile(client):
    access = client.post("/api/v1/auth/signup", json=SIGNUP).json()["access_token"]
    assert client.post("/api/v1/auth/signup", json=SIGNUP).status_code == 409
    login = {"email": "asha@example.com", "password": "correct horse"}
    assert client.post("/api/v1/auth/login", json=login).status_code == 200
    wrong = client.post("/api/v1/auth/login", json=login | {"password": "wrong-password"})
    assert wrong.status_code == 401 and "wrong-password" not in wrong.text
    url = "/api/v1/users/me"
    updated = client.patch(url, json={"default_budget": 900}, headers=bearer(access)).json()
    assert (updated["default_budget"], updated["city"]) == (900, "Pune")
    assert "password_hash" not in updated
    assert client.patch(url, json={"city": "Delhi"}, headers=bearer(access)).status_code == 422
    assert client.get(url).status_code == 401
    assert client.get(url, headers=bearer(access + "x")).status_code == 401


def test_refresh_rotates_and_replay_revokes(client):
    first = client.post("/api/v1/auth/signup", json=SIGNUP).json()
    old = {"refresh_token": first["refresh_token"]}
    second = client.post("/api/v1/auth/refresh", json=old).json()
    assert second["refresh_token"] != first["refresh_token"]
    assert client.post("/api/v1/auth/refresh", json=old).status_code == 401
    me = client.get("/api/v1/users/me", headers=bearer(second["access_token"]))
    assert me.status_code == 401


def test_logout_revokes_access(client):
    headers = bearer(client.post("/api/v1/auth/signup", json=SIGNUP).json()["access_token"])
    assert client.post("/api/v1/auth/logout", headers=headers).status_code == 204
    assert client.get("/api/v1/users/me", headers=headers).status_code == 401


def test_rate_limit(client, monkeypatch):
    monkeypatch.setenv("EVAL_RATE_LIMIT_PER_MINUTE", "1")
    get_settings.cache_clear()
    codes = [client.post("/api/eval/token", json=PROFILE).status_code for _ in range(3)]
    assert 429 in codes
