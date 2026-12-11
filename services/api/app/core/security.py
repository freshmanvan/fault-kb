"""安全基础：口令哈希与 JWT 签发/校验。

**为什么用标准库实现、不引第三方包**
- `hashlib.scrypt` 是 OpenSSL 提供的**内存硬**算法，抗 GPU 爆破，能力上等价于 argon2 的量级；
- HS256 JWT 就是 `base64url(header).base64url(payload).hmac_sha256(...)`，逻辑简单到可审；
- 好处：依赖为零，冻结环境/内网离线部署不会因为一个 C 扩展装不上而卡住。

**升级路径（不改变调用方）**
- 想换 argon2：只改 `hash_password` / `verify_password` 的实现，哈希串自带算法前缀
  （当前 `scrypt$n$r$p$salt$hash`），`verify_password` 按前缀分派即可平滑迁移；
- 想换 PyJWT：`encode_token` / `decode_token` 的签名不变，替换内部实现即可。
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import secrets
import time
from typing import Any

from app.core.config import settings

# ---- scrypt 参数（N=2^14, r=8, p=1 约需 16MB 内存，单次 ~50ms）----
SCRYPT_N = 2**14
SCRYPT_R = 8
SCRYPT_P = 1
SCRYPT_DKLEN = 32
SALT_BYTES = 16

_HASH_SCHEME = "scrypt"


class TokenError(Exception):
    """JWT 无效/过期/签名不符。"""


def _b64e(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def _b64d(text: str) -> bytes:
    padding = "=" * (-len(text) % 4)
    return base64.urlsafe_b64decode((text + padding).encode("ascii"))


# --------------------------------------------------------------------------- 口令


def hash_password(password: str) -> str:
    """生成 `scrypt$n$r$p$salt$hash`；每次调用用新随机盐。"""
    if not password:
        raise ValueError("password 不能为空")
    salt = secrets.token_bytes(SALT_BYTES)
    derived = hashlib.scrypt(
        password.encode("utf-8"),
        salt=salt,
        n=SCRYPT_N,
        r=SCRYPT_R,
        p=SCRYPT_P,
        dklen=SCRYPT_DKLEN,
    )
    return "$".join(
        [_HASH_SCHEME, str(SCRYPT_N), str(SCRYPT_R), str(SCRYPT_P), _b64e(salt), _b64e(derived)]
    )


def verify_password(password: str, stored: str) -> bool:
    """常数时间比较；格式不认识时返回 False（不抛错，避免泄露内部信息）。"""
    if not password or not stored:
        return False
    parts = stored.split("$")
    if len(parts) != 6 or parts[0] != _HASH_SCHEME:
        return False
    try:
        n, r, p = int(parts[1]), int(parts[2]), int(parts[3])
        salt = _b64d(parts[4])
        expected = _b64d(parts[5])
    except (ValueError, TypeError):
        return False
    try:
        actual = hashlib.scrypt(
            password.encode("utf-8"), salt=salt, n=n, r=r, p=p, dklen=len(expected)
        )
    except ValueError:
        return False
    return hmac.compare_digest(actual, expected)


# --------------------------------------------------------------------------- JWT


def _signing_input(header_b64: str, payload_b64: str) -> bytes:
    return f"{header_b64}.{payload_b64}".encode("ascii")


def encode_token(
    subject: str | int,
    extra_claims: dict[str, Any] | None = None,
    ttl_minutes: int | None = None,
) -> str:
    """签发 HS256 token；`sub` 为字符串（JWT 规范要求）。"""
    now = int(time.time())
    ttl = settings.access_token_ttl_minutes if ttl_minutes is None else ttl_minutes
    payload: dict[str, Any] = {
        "sub": str(subject),
        "iss": settings.token_issuer,
        "iat": now,
        "exp": now + ttl * 60,
        "jti": secrets.token_hex(8),
    }
    if extra_claims:
        payload.update(extra_claims)

    header = {"alg": settings.jwt_algorithm, "typ": "JWT"}
    header_b64 = _b64e(json.dumps(header, separators=(",", ":")).encode("utf-8"))
    payload_b64 = _b64e(
        json.dumps(payload, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    )
    signature = hmac.new(
        settings.jwt_secret.encode("utf-8"),
        _signing_input(header_b64, payload_b64),
        hashlib.sha256,
    ).digest()
    return f"{header_b64}.{payload_b64}.{_b64e(signature)}"


def decode_token(token: str, *, verify_exp: bool = True) -> dict[str, Any]:
    """校验签名/算法/签发方/过期时间，返回 payload；失败抛 TokenError。"""
    if not token or token.count(".") != 2:
        raise TokenError("token 结构不合法")
    header_b64, payload_b64, signature_b64 = token.split(".")
    try:
        header = json.loads(_b64d(header_b64))
        payload = json.loads(_b64d(payload_b64))
        signature = _b64d(signature_b64)
    except (ValueError, TypeError) as exc:
        raise TokenError("token 无法解析") from exc

    # 只接受配置的算法，杜绝 alg=none 之类的降级攻击
    if header.get("alg") != settings.jwt_algorithm:
        raise TokenError("不支持的签名算法")

    expected = hmac.new(
        settings.jwt_secret.encode("utf-8"),
        _signing_input(header_b64, payload_b64),
        hashlib.sha256,
    ).digest()
    if not hmac.compare_digest(expected, signature):
        raise TokenError("签名校验失败")

    if payload.get("iss") != settings.token_issuer:
        raise TokenError("签发方不匹配")

    if verify_exp:
        exp = payload.get("exp")
        if not isinstance(exp, int):
            raise TokenError("缺少过期时间")
        if int(time.time()) >= exp:
            raise TokenError("token 已过期")

    if not payload.get("sub"):
        raise TokenError("缺少 sub")
    return payload
