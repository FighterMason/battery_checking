# ============================================================
# MinIO 自建镜像：官方镜像源（Docker Hub 下架 / quay.io 转私有）均无法匿名拉取，
# 改为从官方源码固定版本编译（架构 §10.1、ADR）。
#
# 版本锚定：RELEASE.2025-04-22T22-12-26Z（保留完整控制台功能的社区版）
#   commit 0d7408fc9969 → Go 伪版本 v0.0.0-20250422221226-0d7408fc9969
#   经 goproxy.cn / proxy.golang.org 双向核实（2026-11-28）
# ============================================================

# ---------- 编译阶段 ----------
FROM golang:1.24-bookworm AS build
ARG MINIO_VERSION=v0.0.0-20250422221226-0d7408fc9969
# 国内构建可传 GOPROXY=https://goproxy.cn,direct（compose build arg）
ARG GOPROXY=""
RUN if [ -n "$GOPROXY" ]; then go env -w GOPROXY="$GOPROXY"; fi \
    && CGO_ENABLED=0 go install github.com/minio/minio@${MINIO_VERSION}

# ---------- 运行阶段 ----------
FROM debian:bookworm-slim
ARG APT_MIRROR=""
RUN if [ -n "$APT_MIRROR" ]; then \
        sed -i "s|deb.debian.org|${APT_MIRROR}|g" /etc/apt/sources.list.d/debian.sources; \
    fi \
    && apt-get update && apt-get install -y --no-install-recommends \
        ca-certificates curl \
    && rm -rf /var/lib/apt/lists/* \
    && useradd -r -u 10002 -m minio && mkdir -p /data && chown minio /data

COPY --from=build /go/bin/minio /usr/local/bin/minio

USER minio
EXPOSE 9000 9001
VOLUME ["/data"]

ENTRYPOINT ["minio"]
CMD ["server", "/data", "--console-address", ":9001"]
