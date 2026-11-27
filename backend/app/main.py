"""应用装配（架构 §3.1）：中间件、异常处理、路由、启动恢复。"""
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.core import errors
from app.core.envelope import error_body, ok
from app.core.request_id import RequestIdMiddleware
from app.infra.db import register_models

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    from app.worker.queue import start_worker, stop_worker
    from app.worker.recovery import recover_on_startup
    register_models()
    start_worker()
    recover_on_startup()
    yield
    stop_worker()


def create_app() -> FastAPI:
    app = FastAPI(title="电池包智能识别与入库报告系统 Demo API",
                  version="0.1.0", lifespan=lifespan)

    app.add_middleware(RequestIdMiddleware)
    # Demo 环境放开 CORS 便于前后端分离开发；生产由 nginx 同源代理
    app.add_middleware(CORSMiddleware, allow_origins=["*"],
                       allow_methods=["*"], allow_headers=["*"])

    @app.exception_handler(errors.BizError)
    async def biz_error_handler(request: Request, exc: errors.BizError):
        return JSONResponse(
            status_code=exc.http_status,
            content=error_body(exc.code, exc.message, exc.retryable, exc.details))

    @app.exception_handler(RequestValidationError)
    async def validation_handler(request: Request, exc: RequestValidationError):
        return JSONResponse(
            status_code=400,
            content=error_body("VALIDATION_ERROR", "参数格式或必填项错误",
                               False, {"errors": exc.errors()}))

    @app.exception_handler(Exception)
    async def unhandled_handler(request: Request, exc: Exception):
        logger.exception("未处理异常: %s", request.url.path)
        return JSONResponse(
            status_code=500,
            content=error_body("INTERNAL_ERROR", "服务内部错误", True))

    from app.api.robot import heartbeat as robot_heartbeat
    from app.api.robot import images as robot_images
    from app.api.robot import tasks as robot_tasks
    from app.api.web import (audit as web_audit, auth, dashboard,
                             exceptions as web_exceptions, images, reports,
                             review, settings as web_settings, tasks)

    prefix = "/api/v1"
    app.include_router(auth.router, prefix=prefix)
    app.include_router(dashboard.router, prefix=prefix)
    app.include_router(tasks.router, prefix=prefix)
    app.include_router(images.router, prefix=prefix)
    app.include_router(review.router, prefix=prefix)
    app.include_router(reports.router, prefix=prefix)
    app.include_router(web_exceptions.router, prefix=prefix)
    app.include_router(web_audit.router, prefix=prefix)
    app.include_router(web_settings.router, prefix=prefix)
    app.include_router(robot_tasks.router, prefix=prefix)
    app.include_router(robot_images.router, prefix=prefix)
    app.include_router(robot_heartbeat.router, prefix=prefix)

    @app.get(f"{prefix}/health")
    def health():
        return ok({"status": "UP"})

    return app


app = create_app()
