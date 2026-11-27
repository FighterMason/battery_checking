"""统一响应封装与 requestId 上下文（需求 §12.3/12.4/12.5）。"""
from contextvars import ContextVar
from typing import Any

_request_id: ContextVar[str] = ContextVar("request_id", default="")


def set_request_id(rid: str) -> None:
    _request_id.set(rid)


def get_request_id() -> str:
    return _request_id.get()


def ok(data: Any = None, message: str = "success") -> dict:
    return {"code": "OK", "message": message, "data": data, "requestId": get_request_id()}


def page_envelope(items: list, page: int, page_size: int, total: int) -> dict:
    return ok({"items": items, "page": page, "pageSize": page_size, "total": total})


def error_body(code: str, message: str, retryable: bool,
               details: dict | None = None) -> dict:
    body: dict[str, Any] = {"code": code, "message": message,
                            "retryable": retryable, "requestId": get_request_id()}
    if details:
        body["details"] = details
    return body
