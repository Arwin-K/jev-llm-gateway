#!/bin/sh
# `make ui`: run the terminal chat with the local SearXNG for web access.
# - Starts SearXNG first when web access is on (LAYA_GATEWAY_WEB is not "off") and waits until it is healthy.
# - Removes the container again when the chat ends (/quit, Ctrl+C, an error, or a closed terminal).
# - If SearXNG was already running (e.g. `make web-up` or another chat), it is left running.
# - If Docker is not running, the chat still opens, without web access.
# A SIGKILL cannot be trapped; `make web-down` cleans up after one.
set -u

url="${LAYA_GATEWAY_WEB_SEARXNG_URL:-http://127.0.0.1:8888}"
compose_file="deploy/searxng/compose.yaml"
ui_command="${LAYA_UI_COMMAND:-.venv-laya/bin/laya-gateway ui}"
started=0

healthy() {
  curl -fsS "$url/healthz" >/dev/null 2>&1
}

stop_searxng() {
  if [ "$started" = 1 ]; then
    started=0
    echo "Stopping SearXNG…" >&2
    docker compose -f "$compose_file" down >/dev/null 2>&1 || echo "SearXNG did not stop cleanly; run: make web-down" >&2
  fi
}

if [ "${LAYA_GATEWAY_WEB:-auto}" = off ]; then
  :
elif healthy; then
  echo "SearXNG is already running at $url; leaving it running after the chat." >&2
elif ! docker info >/dev/null 2>&1; then
  echo "Docker is not running, so web access is unavailable this session (start Docker Desktop to enable it)." >&2
else
  trap stop_searxng EXIT
  trap 'exit 130' INT
  trap 'exit 143' TERM
  trap 'exit 129' HUP
  echo "Starting SearXNG for web access…" >&2
  sh scripts/searxng_secret.sh >&2
  started=1  # owned from here, so an interrupt during startup still removes the container
  if docker compose -f "$compose_file" up -d >/dev/null 2>&1; then
    sh scripts/searxng_wait.sh "$url" >&2 || echo "Continuing without web access." >&2
  else
    echo "SearXNG failed to start; continuing without web access (details: make web-up)." >&2
  fi
fi

HF_HUB_OFFLINE=1 $ui_command
status=$?
stop_searxng
exit "$status"
