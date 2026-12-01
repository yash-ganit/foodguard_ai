#!/bin/sh
set -eu

mkdir -p /root/.databricks
if [ -f /run/host-databricks/token-cache.json ]; then
    cp /run/host-databricks/token-cache.json /root/.databricks/token-cache.json
fi

exec "$@"
