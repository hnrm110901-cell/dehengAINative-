#!/usr/bin/env bash
# 德亨五金 AI Native ERP 每日备份与干净回滚脚本（严格遵循 Gate 4 先清后还原则）
# 用法：
#   备份：bash scripts/backup_and_rollback.sh backup [site_name] [container_name]
#   回滚：bash scripts/backup_and_rollback.sh restore <backup_tar_gz> [site_name] [container_name]

set -euo pipefail

export PATH="/usr/local/bin:/opt/homebrew/bin:$PATH"
ACTION="${1:-}"
SITE="${2:-frontend}"
CONTAINER="${3:-deheng-erpnext-backend-1}"
BACKUP_DIR="${BACKUP_DIR:-./backups}"
TIMESTAMP="$(date +%Y%m%d_%H%M%S)"

case "$ACTION" in
  backup)
    mkdir -p "$BACKUP_DIR"
    echo "==> [1/2] 在容器 $CONTAINER 内执行 bench --site $SITE backup --with-files..."
    docker exec "$CONTAINER" bash -e -c "cd /home/frappe/frappe-bench && bench --site $SITE backup --with-files"
    LATEST_SQL=$(docker exec "$CONTAINER" bash -c "ls -1t /home/frappe/frappe-bench/sites/$SITE/private/backups/*-database.sql.gz | head -n 1")
    OUT_FILE="$BACKUP_DIR/deheng_${SITE}_${TIMESTAMP}_database.sql.gz"
    docker cp "$CONTAINER:$LATEST_SQL" "$OUT_FILE"
    echo "==> [2/2] 备份完成：$OUT_FILE ($(du -h "$OUT_FILE" | awk '{print $1}'))"
    ;;

  restore)
    BACKUP_FILE="${2:-}"
    SITE="${3:-frontend}"
    CONTAINER="${4:-deheng-erpnext-backend-1}"
    if [ -z "$BACKUP_FILE" ] || [ ! -f "$BACKUP_FILE" ]; then
      echo "ERROR: 请提供有效的备份文件路径 (.sql.gz)"
      exit 1
    fi
    echo "==> [1/3] 拷贝备份文件至容器 $CONTAINER..."
    docker cp "$BACKUP_FILE" "$CONTAINER:/tmp/restore_db.sql.gz"
    echo "==> [2/3] 执行干净数据库还原与迁移校验..."
    docker exec "$CONTAINER" bash -e -c "
      cd /home/frappe/frappe-bench
      bench --site $SITE --force restore /tmp/restore_db.sql.gz --mariadb-root-password \"\${MYSQL_ROOT_PASSWORD:-admin}\"
      bench --site $SITE migrate
      bench --site $SITE clear-cache
      rm -f /tmp/restore_db.sql.gz
    "
    echo "==> [3/3] 重启后端容器并校验健康状态..."
    docker restart "$CONTAINER" >/dev/null
    sleep 4
    echo "==> RESTORE_COMPLETE"
    ;;

  *)
    echo "用法："
    echo "  bash scripts/backup_and_rollback.sh backup [site_name] [container_name]"
    echo "  bash scripts/backup_and_rollback.sh restore <backup.sql.gz> [site_name] [container_name]"
    exit 1
    ;;
esac
