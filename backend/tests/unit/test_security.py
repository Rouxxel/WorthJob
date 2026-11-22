"""Unit tests for password hashing, JWT tokens and the per-user limiter key."""

import uuid
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import jwt
import pytest
from argon2 import PasswordHasher

from src.core_specs.configuration.config_loader import config_loader
from src.core_specs.configuration.settings import get_settings
from src.utils import security
from src.utils.errors import AppError
from src.utils.limiter import user_or_ip_key

pytestmark = pytest.mark.unit


def test_hash_and_verify_password():
    hashed = security.hash_password("Str0ng!Passw0rd")
    assert hashed.startswith("$argon2id$")
    assert "Str0ng!Passw0rd" not in hashed
    assert security.verify_password(hashed, "Str0ng!Passw0rd")
    assert not security.verify_password(hashed, "wrong")


def test_disabled_or_invalid_hash_never_matches():
    assert not security.verify_password("!", "anything")
    assert not security.verify_password("not-a-hash", "anything")
    assert security.password_needs_rehash("!")


def test_weak_parameters_need_rehash():
    weak = PasswordHasher(time_cost=1, memory_cost=8, parallelism=1).hash("x")
    assert security.password_needs_rehash(weak)
    assert not security.password_needs_rehash(security.hash_password("x"))


def test_token_roundtrip_claims():
    user_id = uuid.uuid4()
    token, expires_in = security.create_access_token(user_id)
    claims = security.decode_access_token(token)
    assert claims["sub"] == str(user_id)
    assert claims["typ"] == "access"
    assert claims["iss"] == config_loader["auth"]["token_issuer"]
    assert claims["exp"] - claims["iat"] == expires_in == 1440 * 60


def test_expired_token():
    past = datetime.now(UTC) - timedelta(days=2)
    token, _ = security.create_access_token(uuid.uuid4(), now=past)
    with pytest.raises(AppError) as error:
        security.decode_access_token(token)
    assert error.value.error_code == "AUTH_TOKEN_EXPIRED"


def _forge(claims, secret=None, algorithm="HS256"):
    key = secret or get_settings().jwt_secret.get_secret_value()
    return jwt.encode(claims, key, algorithm=algorithm)


def _claims(**overrides):
    now = int(datetime.now(UTC).timestamp())
    base = {
        "sub": str(uuid.uuid4()),
        "iat": now,
        "exp": now + 600,
        "jti": "x",
        "iss": config_loader["auth"]["token_issuer"],
        "typ": "access",
    }
    base.update(overrides)
    return {k: v for k, v in base.items() if v is not None}


@pytest.mark.parametrize(
    "token_factory",
    [
        lambda: _forge(_claims(), secret="another-secret-that-is-long-enough-to-sign-tokens"),
        lambda: _forge(_claims(iss="someone-else")),
        lambda: _forge(_claims(typ="refresh")),
        lambda: _forge(_claims(sub="not-a-uuid")),
        lambda: _forge(_claims(jti=None)),
        lambda: "not.a.jwt",
        lambda: _forge(_claims()) + "tampered",
    ],
    ids=[
        "wrong-secret",
        "wrong-issuer",
        "wrong-type",
        "bad-sub",
        "missing-jti",
        "garbage",
        "tampered",
    ],
)
def test_invalid_tokens_are_rejected(token_factory):
    with pytest.raises(AppError) as error:
        security.decode_access_token(token_factory())
    assert error.value.status_code == 401
    assert error.value.error_code == "AUTH_INVALID_TOKEN"


def test_none_algorithm_is_rejected():
    token = jwt.encode(_claims(), key=None, algorithm="none")
    with pytest.raises(AppError):
        security.decode_access_token(token)


def _request(headers, host="203.0.113.7"):
    return SimpleNamespace(headers=headers, client=SimpleNamespace(host=host))


def test_limiter_key_per_user_or_ip():
    user_id = uuid.uuid4()
    token, _ = security.create_access_token(user_id)
    assert user_or_ip_key(_request({"authorization": f"Bearer {token}"})) == f"user:{user_id}"
    assert user_or_ip_key(_request({"authorization": "Bearer garbage"})) == "ip:203.0.113.7"
    assert user_or_ip_key(_request({"authorization": "Basic abc"})) == "ip:203.0.113.7"
    assert user_or_ip_key(_request({})) == "ip:203.0.113.7"
