"""安全基础用例：口令哈希与 JWT（不依赖数据库）。"""

from __future__ import annotations

import time

import pytest
from app.core.config import settings
from app.core.security import (
    TokenError,
    decode_token,
    encode_token,
    hash_password,
    verify_password,
)


def test_hash_and_verify_password() -> None:
    hashed = hash_password("Kb@123456")
    assert hashed.startswith("scrypt$")
    assert hashed.count("$") == 5
    assert verify_password("Kb@123456", hashed) is True
    assert verify_password("Kb@123457", hashed) is False


def test_hash_is_salted() -> None:
    """同一密码两次哈希必须不同（随机盐）。"""
    assert hash_password("same-password") != hash_password("same-password")


def test_verify_rejects_garbage() -> None:
    assert verify_password("x", "") is False
    assert verify_password("x", "not-a-hash") is False
    assert verify_password("x", "bcrypt$1$2$3$4$5") is False


def test_token_roundtrip() -> None:
    token = encode_token(42, extra_claims={"role": "manager"})
    payload = decode_token(token)
    assert payload["sub"] == "42"
    assert payload["role"] == "manager"
    assert payload["iss"] == settings.token_issuer
    assert payload["exp"] > payload["iat"]


def test_token_expired() -> None:
    token = encode_token(1, ttl_minutes=0)
    time.sleep(1.1)
    with pytest.raises(TokenError):
        decode_token(token)


def test_token_tampered_payload() -> None:
    token = encode_token(1)
    header, payload, signature = token.split(".")
    forged = f"{header}.{payload[:-2]}AA.{signature}"
    with pytest.raises(TokenError):
        decode_token(forged)


def test_token_wrong_secret(monkeypatch: pytest.MonkeyPatch) -> None:
    token = encode_token(1)
    monkeypatch.setattr(settings, "jwt_secret", "another-secret")
    with pytest.raises(TokenError):
        decode_token(token)


def test_token_rejects_alg_none() -> None:
    """alg=none 的降级攻击必须被拒绝。"""
    import base64
    import json

    def b64(obj: dict) -> str:
        raw = json.dumps(obj, separators=(",", ":")).encode()
        return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()

    forged = (
        f"{b64({'alg': 'none', 'typ': 'JWT'})}.{b64({'sub': '1', 'iss': settings.token_issuer})}."
    )
    with pytest.raises(TokenError):
        decode_token(forged)
