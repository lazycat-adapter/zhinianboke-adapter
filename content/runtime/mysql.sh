#!/bin/sh
set -eu
. /lzcapp/pkg/content/runtime/secrets.sh
if [ "${1:-}" = health ]; then
    MYSQL_PWD=$(cat /lzcapp/var/private/mysql-password)
    export MYSQL_PWD
    exec mysql --protocol=tcp -h 127.0.0.1 -u "$MYSQL_USER" "$MYSQL_DATABASE" -Nse 'SELECT 1'
fi
MYSQL_PASSWORD=$(secret mysql-password)
MYSQL_ROOT_PASSWORD=$(secret mysql-root-password)
export MYSQL_PASSWORD MYSQL_ROOT_PASSWORD
exec docker-entrypoint.sh mysqld --character-set-server=utf8mb4 --collation-server=utf8mb4_unicode_ci \
    --max-connections=4000 --max-connect-errors=100000 --max-allowed-packet=256M --default-time-zone=+08:00
