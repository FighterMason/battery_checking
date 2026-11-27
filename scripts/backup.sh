#!/usr/bin/env bash
# 备份（架构 §10.4）：PostgreSQL dump + MinIO 数据卷快照
# 用法: bash scripts/backup.sh [输出目录，默认 ./backups]
set -euo pipefail
# Git Bash(MSYS) 下禁止把 /backup 等容器路径转换为 Windows 路径；Linux 下无副作用
export MSYS_NO_PATHCONV=1

OUT_DIR="${1:-./backups}"
DATE=$(date +%F_%H%M%S)
mkdir -p "$OUT_DIR"

echo "== 1/2 数据库备份 =="
docker compose exec -T postgres pg_dump -U battery battery_checking \
  > "$OUT_DIR/backup_${DATE}.sql"
echo "  -> $OUT_DIR/backup_${DATE}.sql ($(du -h "$OUT_DIR/backup_${DATE}.sql" | cut -f1))"

echo "== 2/2 对象存储快照 =="
docker run --rm -v battery-checking_minio-data:/data:ro -v "$(pwd)/$OUT_DIR":/backup \
  alpine tar czf "/backup/minio_${DATE}.tar.gz" -C /data .
echo "  -> $OUT_DIR/minio_${DATE}.tar.gz ($(du -h "$OUT_DIR/minio_${DATE}.tar.gz" | cut -f1))"

echo "备份完成: $OUT_DIR"
