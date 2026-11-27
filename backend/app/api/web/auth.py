"""认证接口（需求 §14.1）：登录限流、统一错误提示、审计。"""
from datetime import datetime

from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session

from app.api.schemas import ChangePasswordRequest, LoginRequest
from app.core import errors
from app.core.envelope import ok
from app.core.permission import Actor, get_current_user
from app.core.rate_limit import login_limiter
from app.core.security import issue_user_token, verify_password
from app.domain.audit import service as audit
from app.domain.user.models import SysUser
from app.infra.db import get_db

router = APIRouter(prefix="/auth", tags=["Auth"])


@router.post("/login")
def login(payload: LoginRequest, request: Request, db: Session = Depends(get_db)):
    client_ip = request.client.host if request.client else "unknown"
    login_limiter.check(client_ip)

    user = db.query(SysUser).filter_by(username=payload.username).first()
    # 统一提示，不泄露账户是否存在（需求 §8.1）
    if (user is None or user.status != "ENABLED"
            or not verify_password(payload.password, user.passwordHash)):
        audit.emit(db, actor_type="USER", actor_id=None, action="auth.login",
                   result="FAILED", source_ip=client_ip,
                   summary={"username": payload.username})
        raise errors.unauthenticated("用户名或密码错误")

    user.lastLoginAt = datetime.now()
    token, expires_in = issue_user_token(user.id, list(user.roleCodes or []))
    audit.emit(db, actor_type="USER", actor_id=user.id, action="auth.login",
               source_ip=client_ip)
    return ok({
        "accessToken": token, "tokenType": "Bearer", "expiresIn": expires_in,
        "user": {"id": user.id, "username": user.username,
                 "displayName": user.displayName, "roleCodes": user.roleCodes},
    })


@router.get("/me")
def me(actor: Actor = Depends(get_current_user)):
    user = actor.user
    return ok({"id": user.id, "username": user.username,
               "displayName": user.displayName, "roleCodes": user.roleCodes})


@router.post("/logout")
def logout(request: Request, actor: Actor = Depends(get_current_user),
           db: Session = Depends(get_db)):
    audit.emit(db, actor_type="USER", actor_id=actor.actor_id, action="auth.logout",
               source_ip=request.client.host if request.client else None)
    return ok(None)


@router.post("/change-password")
def change_password(payload: ChangePasswordRequest,
                    actor: Actor = Depends(get_current_user),
                    db: Session = Depends(get_db)):
    """修改本人密码（需求 §AUTH-05，P1）。"""
    from app.core.security import hash_password
    user = actor.user
    if not verify_password(payload.oldPassword, user.passwordHash):
        raise errors.business_validation_failed("PASSWORD_INCORRECT", "原密码错误")
    user.passwordHash = hash_password(payload.newPassword)
    db.flush()
    audit.emit(db, actor_type="USER", actor_id=actor.actor_id,
               action="auth.password-changed")
    return ok(None)
