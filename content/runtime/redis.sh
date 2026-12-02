#!/bin/sh
set -eu
. /lzcapp/pkg/content/runtime/secrets.sh
if [ "${1:-}" = health ]; then
    REDISCLI_AUTH=$(cat /lzcapp/var/private/redis-password)
    export REDISCLI_AUTH
    [ "$(redis-cli --raw ping)" = PONG ]
    exit
fi
password=$(secret redis-password)
exec docker-entrypoint.sh redis-server - <<CONFIG
bind 0.0.0.0
requirepass $password
maxmemory 256mb
maxmemory-policy allkeys-lru
appendonly yes
dir /data
CONFIG
