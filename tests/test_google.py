import time

import jwt
import pytest
from app import google
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi import HTTPException
from test_accounts import SIGNUP, bearer, client  # noqa: F401

KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)
CLAIMS = {"sub": "g1", "email": "asha@example.com", "email_verified": True,
          "aud": "cid", "iss": "https://accounts.google.com"}


@pytest.fixture(autouse=True)
def fake_keys(monkeypatch):
    class Keys:
        def get_signing_key_from_jwt(self, _):
            return type("K", (), {"key": KEY.public_key()})

    monkeypatch.setattr(google, "keys", lambda: Keys())


def token(**change):
    claims = CLAIMS | {"exp": int(time.time()) + 60} | change
    return jwt.encode(claims, KEY, algorithm="RS256")


def test_verify_accepts_only_good_tokens():
    assert google.verify(token(), "cid")["sub"] == "g1"
    for bad in ({"aud": "other"}, {"iss": "evil"}, {"exp": 1}, {"email_verified": False}):
        with pytest.raises(HTTPException):
            google.verify(token(**bad), "cid")


def test_new_user_needs_a_profile_then_signs_in(client, monkeypatch):  # noqa: F811
    real = google.verify
    monkeypatch.setattr(google, "verify", lambda credential, _: real(credential, "cid"))
    url, body = "/api/v1/auth/google", {"credential": token()}
    assert client.post(url, json=body).json()["needs_profile"]
    profile = {k: v for k, v in SIGNUP.items() if k not in ("email", "password")}
    assert "access_token" in client.post(url, json=body | {"profile": profile}).json()
    assert "access_token" in client.post(url, json=body).json()


def test_password_account_is_linked_only_when_signed_in(client, monkeypatch):  # noqa: F811
    real = google.verify
    monkeypatch.setattr(google, "verify", lambda credential, _: real(credential, "cid"))
    access = client.post("/api/v1/auth/signup", json=SIGNUP).json()["access_token"]
    url, body = "/api/v1/auth/google", {"credential": token()}
    assert client.post(url, json=body).status_code == 409
    assert client.post(f"{url}/link", json=body).status_code == 401
    other = {"credential": token(email="x@example.com")}
    assert client.post(f"{url}/link", json=other, headers=bearer(access)).status_code == 409
    assert client.post(f"{url}/link", json=body, headers=bearer(access)).status_code == 200
    assert "access_token" in client.post(url, json=body).json()


def test_small_clock_differences_are_tolerated():
    now = int(time.time())
    assert google.verify(token(iat=now + 10), "cid")["sub"] == "g1"
    for bad in ({"iat": now + 600}, {"exp": now - 600}):
        with pytest.raises(HTTPException):
            google.verify(token(**bad), "cid")
