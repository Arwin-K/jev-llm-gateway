#!/bin/sh
# Wait up to 30 s for the local SearXNG instance to report healthy.
set -eu
url="${1:-http://127.0.0.1:8888}"
i=0
while [ "$i" -lt 30 ]; do
  if curl -fsS "$url/healthz" >/dev/null 2>&1; then
    echo "SearXNG ready at $url"
    exit 0
  fi
  i=$((i + 1))
  sleep 1
done
echo "SearXNG did not become healthy at $url; see: docker compose -f deploy/searxng/compose.yaml logs" >&2
exit 1
