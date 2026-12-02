# travel_agent/auth/auth.py
"""JWT 会话与密码校验。"""

import hashlib
import hmac
import secrets
from datetime import datetime, timedelta, timezone
from typing import Optional

import jwt
from fastapi import Request, HTTPException

from ..config import JWT_SECRET

SESSION_COOKIE = "travel_session"
SESSION_MAX_AGE = 72 * 60 * 60
_JWT_SECRET = JWT_SECRET or secrets.token_hex(32)
_JWT_ALGORITHM = "HS256"


def _scrypt(password: str, salt: bytes) -> str:
    return hashlib.scrypt(
        password.encode(), salt=salt, n=2**15, r=8, p=3, maxmem=64 * 1024 * 1024,
    ).hex()


def hash_password(password: str) -> str:
    """保存带随机盐的 scrypt 哈希。"""
    salt = secrets.token_bytes(16)
    return f"scrypt${salt.hex()}${_scrypt(password, salt)}"


def verify_password(password: str, stored: str) -> bool:
    """验证现有账号和新账号的密码。"""
    try:
        if stored.startswith("scrypt$"):
            _, salt, expected = stored.split("$", 2)
            return hmac.compare_digest(_scrypt(password, bytes.fromhex(salt)), expected)
        salt, expected = stored.split(":", 1)
        legacy = hashlib.sha256(f"{salt}{password}".encode()).hexdigest()
        return hmac.compare_digest(legacy, expected)
    except (ValueError, AttributeError):
        return False


def create_token(user_id: str) -> str:
    """签发 JWT Token，72 小时过期。"""
    now = datetime.now(timezone.utc)
    payload = {
        "sub": user_id,
        "iat": now,
        "exp": now + timedelta(seconds=SESSION_MAX_AGE),
    }
    return jwt.encode(payload, _JWT_SECRET, algorithm=_JWT_ALGORITHM)


def verify_token(token: str) -> Optional[str]:
    """验证 JWT Token，返回 user_id 或 None。"""
    try:
        payload = jwt.decode(token, _JWT_SECRET, algorithms=[_JWT_ALGORITHM], options={"require": ["sub", "exp"]})
        return payload.get("sub")
    except jwt.PyJWTError:
        return None


def get_user_id_from_request(req: Request) -> str:
    """验证 API Bearer token 或浏览器会话 Cookie。"""
    authorization = req.headers.get("Authorization")
    if authorization is None:
        token = req.cookies.get(SESSION_COOKIE)
    else:
        scheme, _, value = authorization.partition(" ")
        token = value.strip() if scheme.lower() == "bearer" else None
    if not token:
        raise HTTPException(401, "未登录，请先注册/登录")
    user_id = verify_token(token)
    if not user_id:
        raise HTTPException(401, "Token 无效或已过期，请重新登录")
    return user_id
