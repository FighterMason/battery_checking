#!/usr/bin/env bash
# 恢复演练（架构 §10.4 / 需求 §17.4-3）：导入 dump + 解包 MinIO 数据
# 用法: bash scripts/restore.sh <backup.sql> <minio.tar.gz>
# 警告：会覆盖当前数据库与对象存储内容，仅用于演练/灾难恢复。
set -euo pipefail
# Git Bash(MSYS) 下禁止把 /data 等容器路径转换为 Windows 路径；Linux 下无副作用
export MSYS_NO_PATHCONV=1

SQL_FILE="${1:?用法: bash scripts/restore.sh <backup.sql> <minio.tar.gz>}"
TAR_FILE="${2:?用法: bash scripts/restore.sh <backup.sql> <minio.tar.gz>}"

echo "== 1/3 停止 backend（避免恢复期间写入） =="
docker compose stop backend

echo "== 2/3 恢复数据库 =="
docker compose exec -T postgres psql -U battery -d battery_checking \
  -c "DROP SCHEMA public CASCADE; CREATE SCHEMA public;"
docker compose exec -T postgres psql -U battery -d battery_checking < "$SQL_FILE"

echo "== 3/3 恢复对象存储 =="
docker run --rm -v battery-checking_minio-data:/data -v "$(pwd):/backup:ro" \
  alpine sh -c "rm -rf /data/* && tar xzf /backup/${TAR_FILE#./} -C /data"

docker compose start backend
echo "恢复完成。请执行验收用例（pytest / 模拟器五条演示路径）验证。"
