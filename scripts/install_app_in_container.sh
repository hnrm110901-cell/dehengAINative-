#!/usr/bin/env bash
set -euo pipefail

export PATH="/usr/local/bin:/opt/homebrew/bin:$PATH"
ROOT_DIR="$(cd "$(dirname "$0")/.." && pwd)"
APP_SRC="$ROOT_DIR/apps/deheng_ai_erp"
SITE="frontend"

echo "==> 1. 同步 deheng_ai_erp 源码并安装到核心容器 Python 环境..."
for c in deheng-erpnext-backend-1 deheng-erpnext-queue-short-1 deheng-erpnext-queue-long-1 deheng-erpnext-scheduler-1; do
  if docker ps --format '{{.Names}}' | grep -qx "$c"; then
    docker exec -u root "$c" rm -rf /home/frappe/frappe-bench/apps/deheng_ai_erp
    docker cp "$APP_SRC" "$c:/home/frappe/frappe-bench/apps/deheng_ai_erp"
    docker exec -u root "$c" chown -R frappe /home/frappe/frappe-bench/apps/deheng_ai_erp
    docker exec "$c" /home/frappe/frappe-bench/env/bin/pip install --no-deps --no-build-isolation -e /home/frappe/frappe-bench/apps/deheng_ai_erp >/dev/null
    echo "   [OK] installed in $c"
  fi
done

echo "==> 2. 确保 apps.txt 包含 deheng_ai_erp 并同步静态 CSS/JS 资产到 frontend..."
docker exec deheng-erpnext-backend-1 bash -c 'grep -qx "deheng_ai_erp" /home/frappe/frappe-bench/sites/apps.txt || echo "deheng_ai_erp" >> /home/frappe/frappe-bench/sites/apps.txt'
docker exec deheng-erpnext-backend-1 bash -c 'mkdir -p /home/frappe/frappe-bench/sites/assets/deheng_ai_erp/css /home/frappe/frappe-bench/sites/assets/deheng_ai_erp/js && cp /home/frappe/frappe-bench/apps/deheng_ai_erp/deheng_ai_erp/public/css/deheng_apple_hig.css /home/frappe/frappe-bench/sites/assets/deheng_ai_erp/css/deheng_apple_hig.css && cp /home/frappe/frappe-bench/apps/deheng_ai_erp/deheng_ai_erp/public/js/deheng_apple_hig.js /home/frappe/frappe-bench/sites/assets/deheng_ai_erp/js/deheng_apple_hig.js'
docker exec deheng-erpnext-frontend-1 bash -c 'mkdir -p /home/frappe/frappe-bench/sites/assets/deheng_ai_erp/css /home/frappe/frappe-bench/sites/assets/deheng_ai_erp/js'
docker cp "$APP_SRC/deheng_ai_erp/public/css/deheng_apple_hig.css" deheng-erpnext-frontend-1:/home/frappe/frappe-bench/sites/assets/deheng_ai_erp/css/deheng_apple_hig.css
docker cp "$APP_SRC/deheng_ai_erp/public/js/deheng_apple_hig.js" deheng-erpnext-frontend-1:/home/frappe/frappe-bench/sites/assets/deheng_ai_erp/js/deheng_apple_hig.js

echo "==> 3. 清理此前临时手工注入的 app.html 标签（由 hooks.py app_include_css 正式接管）..."
docker exec deheng-erpnext-backend-1 bash -c '
APP_HTML="/home/frappe/frappe-bench/apps/frappe/frappe/www/app.html"
if grep -q "deheng_apple_hig.css" "$APP_HTML"; then
  sed -i "/deheng_apple_hig.css/d" "$APP_HTML"
fi
'

echo "==> 4. 在站点 $SITE 安装或迁移 deheng_ai_erp..."
docker exec deheng-erpnext-backend-1 bash -e -c "
cd /home/frappe/frappe-bench
if ! bench --site $SITE list-apps | grep -qx 'deheng_ai_erp'; then
  bench --site $SITE install-app deheng_ai_erp
fi
bench --site $SITE migrate
bench --site $SITE clear-cache
"

echo "==> 5. 重启 backend 容器加载新钩子与路由..."
docker restart deheng-erpnext-backend-1 >/dev/null
sleep 4

echo "==> 6. 静态资产与服务健康验证..."
CSS_CODE=$(curl -s -o /dev/null -w "%{http_code}" http://localhost:18080/assets/deheng_ai_erp/css/deheng_apple_hig.css)
JS_CODE=$(curl -s -o /dev/null -w "%{http_code}" http://localhost:18080/assets/deheng_ai_erp/js/deheng_apple_hig.js)
APP_CODE=$(curl -s -o /dev/null -w "%{http_code}" http://localhost:18080/api/method/ping)
echo "   CSS HTTP: $CSS_CODE | JS HTTP: $JS_CODE | API ping HTTP: $APP_CODE"
if [ "$CSS_CODE" != "200" ] || [ "$JS_CODE" != "200" ] || [ "$APP_CODE" != "200" ]; then
  echo "ERROR: health check failed!"
  exit 1
fi
echo "==> DONE: deheng_ai_erp 已正式安装并激活！"
