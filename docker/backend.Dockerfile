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
COPY backend/pyproject.toml backend/README.md ./
RUN pip install --upgrade pip && pip install .

# 再拷贝代码
COPY backend/ ./

# 非 root 运行
RUN useradd -r -u 10001 appuser && mkdir -p /data/temp && chown -R appuser /data /srv/app
USER appuser

EXPOSE 8000

# 启动：先执行数据库迁移，再启动应用（内嵌 Worker + 启动恢复扫描）
CMD ["sh", "-c", "alembic upgrade head && uvicorn app.main:app --host 0.0.0.0 --port 8000"]
