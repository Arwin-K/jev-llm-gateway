#!/bin/bash
# Resumable, hash-verified download of the pinned open datasets used for the everyday-prompt router
# training set (docs/EVERYDAY_ROUTER_DATA.md):
#   databricks/databricks-dolly-15k  (CC BY-SA 3.0)  human-written instructions in 8 task categories
#   OpenAssistant/oasst1             (Apache-2.0)    real user messages; opening prompts only are used
# Files land in data/everyday_sources/ (git-ignored). Nothing is redistributed.
set -euo pipefail
OUT="${1:-data/everyday_sources}"
mkdir -p "$OUT"

fetch() {  # repo revision path size sha256
  local repo="$1" rev="$2" f="$3" size="$4" hash="$5" out="$OUT/$(basename "$3")"
  if [ -f "$out" ] && [ "$(shasum -a 256 "$out" | cut -d' ' -f1)" = "$hash" ]; then echo "cached  $out"; return; fi
  for attempt in $(seq 1 100); do
    have=$(stat -f%z "$out" 2>/dev/null || stat -c%s "$out" 2>/dev/null || echo 0)
    [ "$have" -ge "$size" ] && break
    curl -sS -L --connect-timeout 30 --speed-limit 1024 --speed-time 120 -C - -o "$out" \
      "https://huggingface.co/datasets/$repo/resolve/$rev/$f" || echo "resume $f at $have bytes"
    sleep 2
  done
  got=$(shasum -a 256 "$out" | cut -d' ' -f1)
  [ "$got" = "$hash" ] || { echo "FAIL hash $f: $got != $hash"; exit 1; }
  echo "ok      $out ($size bytes, sha256 $hash)"
}

fetch databricks/databricks-dolly-15k bdd27f4d94b9c1f951818a7da7fd7aeea5dbff1a databricks-dolly-15k.jsonl \
  13085339 2df9083338b4abd6bceb5635764dab5d833b393b55759dffb0959b6fcbf794ec
fetch OpenAssistant/oasst1 fdf72ae0827c1cda404aff25b6603abec9e3399b 2023-04-12_oasst_prompts.messages.jsonl.gz \
  12783960 621ccd86a6ef320ca4e24c137121bd4b39bcc7a0df839f0897fcc965ef2076ed
