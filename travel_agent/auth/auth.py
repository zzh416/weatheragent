# travel_agent/auth/auth.py
"""JWT Token 签发/验证 + bcrypt 密码哈希"""

import os
import hashlib
import secrets
from datetime import datetime, timedelta
from typing import Optional
import jwt
from fastapi import Request, HTTPException

# JWT 密钥（生产环境应放 .env）
_JWT_SECRET = os.getenv("JWT_SECRET", secrets.token_hex(32))
_JWT_ALGORITHM = "HS256"
_TOKEN_EXPIRE_HOURS = 72


def hash_password(password: str) -> str:
    """用 SHA-256 + 随机盐对密码做哈希，返回 salt:hash 格式。"""
    salt = secrets.token_hex(16)
    h = hashlib.sha256(f"{salt}{password}".encode()).hexdigest()
    return f"{salt}:{h}"


def verify_password(password: str, stored: str) -> bool:
    """验证密码是否匹配存储的 salt:hash。"""
    try:
        salt, h = stored.split(":", 1)
        return hashlib.sha256(f"{salt}{password}".encode()).hexdigest() == h
    except (ValueError, AttributeError):
        return False


def create_token(user_id: str) -> str:
    """签发 JWT Token，72 小时过期。"""
    payload = {
        "sub": user_id,
        "iat": datetime.utcnow(),
        "exp": datetime.utcnow() + timedelta(hours=_TOKEN_EXPIRE_HOURS),
    }
    return jwt.encode(payload, _JWT_SECRET, algorithm=_JWT_ALGORITHM)


def verify_token(token: str) -> Optional[str]:
    """验证 JWT Token，返回 user_id 或 None。"""
    try:
        payload = jwt.decode(token, _JWT_SECRET, algorithms=[_JWT_ALGORITHM])
        return payload.get("sub")
    except jwt.PyJWTError:
        return None


def get_user_id_from_request(req: Request) -> str:
    """从请求 Authorization header 提取并验证 user_id，失败抛 401。"""
    auth = req.headers.get("Authorization", "")
    if not auth.startswith("Bearer "):
        raise HTTPException(401, "未登录，请先注册/登录")
    user_id = verify_token(auth[7:])
    if not user_id:
        raise HTTPException(401, "Token 无效或已过期，请重新登录")
    return user_id
