#!/bin/sh
set -eu
# Use this container's DNS server so replacing the backend does not require a frontend restart.
dns=$(awk '$1 == "nameserver" && $2 ~ /^[0-9a-fA-F:.]+$/ {
    if (index($2, ":")) print "[" $2 "]"; else print $2
    exit
}' /etc/resolv.conf)
[ -n "$dns" ]
sed "s/@DNS@/$dns/" /lzcapp/pkg/content/runtime/frontend.conf > /etc/nginx/conf.d/default.conf
nginx -t
exec nginx -g 'daemon off;'
