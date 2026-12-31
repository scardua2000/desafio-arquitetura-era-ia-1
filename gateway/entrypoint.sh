#!/bin/sh
set -eu
/app/docker/prod_entrypoint.sh --config /gateway/config.yaml --port 4000 &
proxy_pid=$!
trap 'kill "$proxy_pid" 2>/dev/null || true' TERM INT EXIT
python /gateway/bootstrap.py
wait "$proxy_pid"
