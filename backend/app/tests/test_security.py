"""Unit tests for password hashing and access tokens — no database required."""

import time
import uuid

import jwt
import pytest

from app.core.config import get_settings
from app.core.exceptions import UnauthorizedError
from app.core.security import (
    create_access_token,
    decode_access_token,
    generate_refresh_token,
    hash_password,
    hash_refresh_token,
    verify_password,
)


class _FakeUser:
    """Duck-typed stand-in for a User row — only token fields are needed."""

    def __init__(self) -> None:
        self.id = uuid.uuid4()
        self.organization_id = uuid.uuid4()


class TestPasswordHashing:
    def test_roundtrip(self):
        hashed = hash_password("correct horse battery staple")
        assert verify_password(hashed, "correct horse battery staple")
        assert not verify_password(hashed, "wrong")

    def test_hashes_differ_per_call(self):
        assert hash_password("same") != hash_password("same")


class TestAccessTokens:
    def test_roundtrip(self):
        user = _FakeUser()
        token = create_access_token(user)
        payload = decode_access_token(token)
        assert payload["sub"] == str(user.id)
        assert payload["org"] == str(user.organization_id)
        assert payload["type"] == "access"

    def test_tampered_token_rejected(self):
        token = create_access_token(_FakeUser())
        with pytest.raises(UnauthorizedError):
            decode_access_token(token[:-2] + "xx")

    def test_wrong_secret_rejected(self):
        settings = get_settings()
        forged = jwt.encode(
            {"sub": str(uuid.uuid4()), "type": "access", "exp": int(time.time()) + 60},
            "a-different-secret-that-is-long-enough",
            algorithm=settings.jwt_algorithm,
        )
        with pytest.raises(UnauthorizedError):
            decode_access_token(forged)


class TestRefreshTokens:
    def test_hash_matches_generator(self):
        raw, hashed = generate_refresh_token()
        assert hash_refresh_token(raw) == hashed

    def test_raw_tokens_are_unique(self):
        assert generate_refresh_token()[0] != generate_refresh_token()[0]
