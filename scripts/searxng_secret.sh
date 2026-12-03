#!/bin/sh
# Create deploy/searxng/searxng.env with a random SEARXNG_SECRET, once. The file is git-ignored and
# readable only by you; an existing file is left untouched.
set -eu
env_file="deploy/searxng/searxng.env"
if [ -f "$env_file" ]; then
  exit 0
fi
umask 077
printf 'SEARXNG_SECRET=%s\n' "$(openssl rand -hex 32)" > "$env_file"
echo "created $env_file"
