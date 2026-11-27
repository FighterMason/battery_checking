"""requestId 中间件：生成 REQ 前缀 ID，写入上下文与 X-Request-Id 响应头。"""
import secrets
from datetime import datetime

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request

from app.core.envelope import set_request_id


def new_request_id() -> str:
    return f"REQ{datetime.now():%Y%m%d%H%M%S}{secrets.randbelow(10**6):06d}"


class RequestIdMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        rid = request.headers.get("X-Request-Id") or new_request_id()
        set_request_id(rid)
        response = await call_next(request)
        response.headers["X-Request-Id"] = rid
        return response
