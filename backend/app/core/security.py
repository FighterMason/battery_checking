"""认证与凭证（需求 §12.2、§16.1）：用户 JWT + 机器人设备令牌双通道。

机器人令牌格式：``{robotCode}.{secret}``，服务端按 robotCode 定位设备后校验 secret 的 bcrypt 散列。
"""
from datetime import datetime, timedelta, timezone

import bcrypt
import jwt

from app.core.config import get_settings
from app.core.errors import unauthenticated


def hash_password(plain: str) -> str:
    return bcrypt.hashpw(plain.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def verify_password(plain: str, hashed: str) -> bool:
    try:
        return bcrypt.checkpw(plain.encode("utf-8"), hashed.encode("utf-8"))
    except ValueError:
        return False


def issue_user_token(user_id: str, role_codes: list[str]) -> tuple[str, int]:
    settings = get_settings()
    expires_in = settings.jwt_expires_seconds
    payload = {
        "sub": user_id,
        "roles": role_codes,
        "typ": "user",
        "exp": datetime.now(timezone.utc) + timedelta(seconds=expires_in),
        "iat": datetime.now(timezone.utc),
    }
    return jwt.encode(payload, settings.jwt_secret, algorithm="HS256"), expires_in


def decode_user_token(token: str) -> dict:
    settings = get_settings()
    try:
        payload = jwt.decode(token, settings.jwt_secret, algorithms=["HS256"])
    except jwt.PyJWTError:
        raise unauthenticated()
    if payload.get("typ") != "user":
        raise unauthenticated()
    return payload


def split_robot_token(token: str) -> tuple[str, str]:
    """拆出 robotCode 与 secret；格式错误视为未认证。"""
    if "." not in token:
        raise unauthenticated("设备凭证格式错误")
    robot_code, secret = token.split(".", 1)
    if not robot_code or not secret:
        raise unauthenticated("设备凭证格式错误")
    return robot_code, secret
