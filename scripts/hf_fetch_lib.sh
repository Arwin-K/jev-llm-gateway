#!/bin/bash
# Shared helper: resumable, hash-verified download of pinned Hugging Face files into the standard
# HF cache layout (blobs/ + snapshots/<rev>/ symlinks + refs/main), usable with HF_HUB_OFFLINE=1.
# Uses `curl -C -` because Hugging Face's Xet CDN returned HTTP 403 on this network and
# huggingface_hub discarded partial files on connection resets. Source this file, then call
# fetch_repo REPO REVISION with lines of "path size kind hash" on stdin
# (kind: lfs = SHA-256 of the file, git = git blob SHA-1).

HUB="${HF_HUB_CACHE:-$HOME/.cache/huggingface/hub}"
TMP="${TMPDIR:-/tmp}/hf-pinned-download"

fetch_repo() {
  local repo="$1" rev="$2"
  local cache="$HUB/models--${repo//\//--}"
  mkdir -p "$TMP/$repo" "$cache/blobs" "$cache/snapshots/$rev" "$cache/refs"
  while read -r f size kind hash; do
    [ -z "$f" ] && continue
    local snap="$cache/snapshots/$rev/$f" out="$TMP/$repo/$f"
    # -L: the snapshot entry is a symlink; compare the size of the blob it points to.
    if [ -f "$snap" ] && [ "$(stat -L -f%z "$snap" 2>/dev/null || stat -L -c%s "$snap")" -eq "$size" ]; then
      echo "cached  $repo/$f"; continue
    fi
    mkdir -p "$(dirname "$out")" "$(dirname "$snap")"
    for attempt in $(seq 1 300); do
      have=$(stat -f%z "$out" 2>/dev/null || stat -c%s "$out" 2>/dev/null || echo 0)
      [ "$have" -ge "$size" ] && break
      curl -sS -L --connect-timeout 30 --speed-limit 1024 --speed-time 120 -C - -o "$out" \
        "https://huggingface.co/$repo/resolve/$rev/$f" \
        || echo "$(date '+%H:%M:%S') resume $repo/$f at $(stat -f%z "$out" 2>/dev/null || echo 0) bytes"
      sleep 3
    done
    have=$(stat -f%z "$out" 2>/dev/null || stat -c%s "$out")
    [ "$have" -eq "$size" ] || { echo "FAIL size $repo/$f: $have != $size"; exit 1; }
    if [ "$kind" = lfs ]; then got=$(shasum -a 256 "$out" | cut -d' ' -f1); else got=$(git hash-object "$out"); fi
    [ "$got" = "$hash" ] || { echo "FAIL hash $repo/$f: $got != $hash"; exit 1; }
    [ -f "$cache/blobs/$hash" ] || mv "$out" "$cache/blobs/$hash"
    rm -f "$out"
    depth=$(echo "$f" | tr -cd '/' | wc -c | tr -d ' ')
    up=$(printf '../%.0s' $(seq 1 $((depth + 2))))
    ln -sf "${up}blobs/$hash" "$snap"
    echo "ok      $repo/$f ($size bytes, $kind $hash)"
  done
  printf '%s' "$rev" > "$cache/refs/main"  # no trailing newline: huggingface_hub reads it verbatim
}
