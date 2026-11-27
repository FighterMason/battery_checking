# ============================================================
# 前端镜像：Vue3 构建产物 + Nginx（静态托管 + /api 反向代理）
# ============================================================

# ---------- 构建阶段 ----------
FROM node:20-alpine AS build
WORKDIR /build
ARG NPM_REGISTRY=""
RUN if [ -n "$NPM_REGISTRY" ]; then npm config set registry "$NPM_REGISTRY"; fi
COPY frontend/package.json frontend/package-lock.json* ./
RUN npm ci --no-audit --no-fund || npm install --no-audit --no-fund
COPY frontend/ ./
RUN npm run build

# ---------- 运行阶段 ----------
FROM nginx:1.27-alpine
COPY docker/nginx.conf /etc/nginx/templates/default.conf.template
COPY --from=build /build/dist /usr/share/nginx/html
# nginx 官方镜像支持 /etc/nginx/templates 下 envsubst 模板
ENV BACKEND_HOST=backend BACKEND_PORT=8000
EXPOSE 80
