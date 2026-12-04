#!/bin/sh
set -eu
. /lzcapp/pkg/content/runtime/secrets.sh
service=$1
case "$service" in backend-web|websocket|scheduler) ;; *) exit 2;; esac
runtime=/lzcapp/pkg/content/runtime
mkdir -p "/app/$service"
cd /app
for shared in common launcher; do ln -sfn "$runtime/$shared" "/app/$shared"; done
# The service locates writable logs relative to its source path. Keep the package
# read-only and copy only this service into the container's ephemeral filesystem.
cp -R "$runtime/$service/." "/app/$service/"
export PYTHONPATH=/app:/opt/zhinianboke/python PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
export HOST=0.0.0.0 ENVIRONMENT=production SQL_ECHO=false RUNNING_IN_DOCKER=true TZ=Asia/Shanghai
export MYSQL_HOST=mysql MYSQL_PORT=3306 MYSQL_USER=xianyu MYSQL_DATABASE=xianyu_data
export REDIS_HOST=redis REDIS_PORT=6379
export STATIC_DIR=/app/static BACKUP_DIR=/app/backups
export BACKEND_WEB_SERVICE_URL=http://backend-web:8089 WEBSOCKET_SERVICE_URL=http://websocket:8090
export SCHEDULER_SERVICE_URL=http://scheduler:8091 FRONTEND_SERVICE_URL=http://frontend:80
MYSQL_PASSWORD=$(secret mysql-password)
REDIS_PASSWORD=$(secret redis-password)
INTERNAL_API_TOKEN=$(secret internal-api-token)
export MYSQL_PASSWORD REDIS_PASSWORD INTERNAL_API_TOKEN
if [ "$service" = backend-web ]; then
    INITIAL_ADMIN_PASSWORD=$(secret admin-password)
    export INITIAL_ADMIN_PASSWORD
    mkdir -p "$STATIC_DIR/uploads" "$STATIC_DIR/qrcode"
    for asset in /app/backend-web/static/qrcode/*; do
        dest="$STATIC_DIR/qrcode/${asset##*/}"
        if [ -f "$asset" ] && [ ! -e "$dest" ]; then cp "$asset" "$dest"; fi
    done
fi
python3 /lzcapp/pkg/content/runtime/readiness.py wait "$service"
exec python3 "/app/$service/main.py"
