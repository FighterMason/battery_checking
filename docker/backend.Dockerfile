# ============================================================
# 后端镜像：FastAPI + 内嵌 Worker
# 构建上下文为仓库根目录（docker-compose.yml 中 context: .）
# ============================================================
FROM python:3.11-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1 \
    TZ=Asia/Shanghai

# 系统依赖：
# - WeasyPrint: pango/cairo/gdk-pixbuf + 中文字体
# - Pillow/OpenCV: libgl / libglib
# APT_MIRROR: 构建时可通过 --build-arg 指定 Debian 镜像加速（如 mirrors.aliyun.com），默认官方源
ARG APT_MIRROR=""
RUN if [ -n "$APT_MIRROR" ]; then \
        sed -i "s|deb.debian.org|${APT_MIRROR}|g" /etc/apt/sources.list.d/debian.sources; \
    fi \
    && apt-get update && apt-get install -y --no-install-recommends \
        libpango-1.0-0 libpangoft2-1.0-0 libpangocairo-1.0-0 \
        libcairo2 libgdk-pixbuf-2.0-0 libffi-dev \
        libgl1 libglib2.0-0 \
        fonts-noto-cjk \
        curl \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /srv/app

# 依赖安装源（构建时可通过 --build-arg 指定镜像加速，默认官方源）
ARG PIP_INDEX_URL=""
ENV PIP_INDEX_URL=${PIP_INDEX_URL}

# 先装依赖，利用镜像层缓存
# 含 [dev] 附加依赖（pytest/httpx），保证 CLAUDE.md 记载的
# `docker compose exec backend pytest` 在容器内可用（Demo 镜像，体积代价可接受）
COPY backend/pyproject.toml backend/README.md ./
RUN pip install --upgrade pip && pip install ".[dev]"

# 再拷贝代码
COPY backend/ ./

# 非 root 运行
RUN useradd -r -u 10001 appuser && mkdir -p /data/temp && chown -R appuser /data /srv/app
USER appuser

EXPOSE 8000

# 启动：先执行数据库迁移，再启动应用（内嵌 Worker + 启动恢复扫描）
# - exec：让 uvicorn 成为 PID 1 的子进程直接接收 SIGTERM，保证 docker stop 优雅退出
#   （否则 sh 不转发信号，10s 后被 SIGKILL，内嵌 Worker 任务被硬杀）
# - --proxy-headers：信任 nginx 反代的 X-Forwarded-*（真实客户端 IP/协议）；
#   --forwarded-allow-ips='*' 仅 compose 内网可达，backend 不暴露宿主端口，风险可控
CMD ["sh", "-c", "alembic upgrade head && exec uvicorn app.main:app --host 0.0.0.0 --port 8000 --proxy-headers --forwarded-allow-ips='*'"]
