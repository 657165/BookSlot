"""认证鉴权核心（零第三方依赖，仅用标准库）。

- 密码哈希：PBKDF2-HMAC-SHA256，格式 ``pbkdf2_sha256$iterations$salt$hash``。
- 令牌：手写 HS256 JWT，payload = {sub, role, account_no, patient_id, exp, iat}。
- 密钥：优先读环境变量 ZJU1_JWT_SECRET，默认演示密钥（课程作业用）。

患者端与管理端共用同一套 JWT，靠 role 区分：
    role='patient'  —— 患者，sub=account_no
    role='admin'    —— 管理员，sub=admin 用户名
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import secrets
import time
from datetime import timedelta

SECRET = os.getenv("ZJU1_JWT_SECRET", "zju1-appointment-demo-secret-change-me")
ALG = "HS256"
TOKEN_TTL_SECONDS = int(os.getenv("ZJU1_TOKEN_TTL", str(7 * 24 * 3600)))  # 默认 7 天
PBKDF2_ITER = 120_000


# ---------------------------------------------------------------- 密码哈希
def hash_password(password: str, *, iterations: int = PBKDF2_ITER) -> str:
    salt = secrets.token_hex(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), bytes.fromhex(salt), iterations)
    return f"pbkdf2_sha256${iterations}${salt}${base64.b64encode(dk).decode('ascii')}"


def verify_password(password: str, encoded: str | None) -> bool:
    if not encoded:
        return False
    try:
        algorithm, iter_s, salt, digest = encoded.split("$", 3)
        if algorithm != "pbkdf2_sha256":
            return False
        dk = hashlib.pbkdf2_hmac(
            "sha256", password.encode("utf-8"), bytes.fromhex(salt), int(iter_s)
        )
        return hmac.compare_digest(base64.b64encode(dk).decode("ascii"), digest)
    except (ValueError, TypeError):
        return False


# ---------------------------------------------------------------- JWT 编解码
def _b64url_encode(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def _b64url_decode(seg: str) -> bytes:
    pad = "=" * (-len(seg) % 4)
    return base64.urlsafe_b64decode(seg + pad)


def issue_token(payload: dict, *, ttl_seconds: int | None = None) -> str:
    now = int(time.time())
    body = dict(payload)
    body["iat"] = now
    body["exp"] = now + (ttl_seconds if ttl_seconds is not None else TOKEN_TTL_SECONDS)
    header = {"alg": ALG, "typ": "JWT"}
    h = _b64url_encode(json.dumps(header, separators=(",", ":")).encode("utf-8"))
    p = _b64url_encode(json.dumps(body, separators=(",", ":")).encode("utf-8"))
    sig = _b64url_encode(hmac.new(SECRET.encode("utf-8"), f"{h}.{p}".encode("ascii"), hashlib.sha256).digest())
    return f"{h}.{p}.{sig}"


def decode_token(token: str | None) -> dict | None:
    """返回 payload；签名无效 / 过期 / 格式错误一律返回 None。"""
    if not token:
        return None
    try:
        parts = token.split(".")
        if len(parts) != 3:
            return None
        h, p, sig = parts
        expected = _b64url_encode(
            hmac.new(SECRET.encode("utf-8"), f"{h}.{p}".encode("ascii"), hashlib.sha256).digest()
        )
        if not hmac.compare_digest(sig, expected):
            return None
        header = json.loads(_b64url_decode(h))
        if header.get("alg") != ALG:
            return None
        payload = json.loads(_b64url_decode(p))
        if int(payload.get("exp", 0)) <= int(time.time()):
            return None
        return payload
    except Exception:
        return None


def bearer_token(authorization: str | None) -> str | None:
    if not authorization:
        return None
    parts = authorization.strip().split(None, 1)
    if len(parts) == 2 and parts[0].lower() == "bearer":
        return parts[1]
    return None


def token_from_request(headers, query_params=None, authorization: str | None = None) -> str | None:
    """从请求中提取 JWT。

    线上分享网关会注入自己的 Authorization 头（覆盖/占用标准头），因此
    优先读取自定义头 X-Auth-Token / X-Token 与查询参数 token，最后才回退
    到标准 Authorization（本地直连开发时仍走标准头）。
    """
    raw = headers.get("x-auth-token") or headers.get("x-token")
    if raw:
        raw = raw.strip()
        tok = bearer_token(raw) or raw
        if tok:
            return tok
    if query_params is not None:
        q = query_params.get("token")
        if q:
            return str(q).strip()
    auth_val = authorization if authorization is not None else headers.get("authorization")
    return bearer_token(auth_val)


def patient_token(account_no: str, patient_id: str = "") -> str:
    return issue_token({
        "sub": account_no, "role": "patient",
        "account_no": account_no, "patient_id": patient_id,
    })


def admin_token(username: str) -> str:
    return issue_token({"sub": username, "role": "admin"})


def mask_account(account_no: str) -> str:
    """登录返回给前端的展示账号（手机号中间打码）。"""
    if len(account_no) >= 7:
        return account_no[:3] + "****" + account_no[-4:]
    return account_no
