#!/bin/bash
# Resumable, hash-verified download of the pinned DistilBERT base model (Apache-2.0, ~268 MB) used by
# the open success-classifier router. Afterwards run with HF_HUB_OFFLINE=1.
set -euo pipefail
source "$(dirname "$0")/hf_fetch_lib.sh"

fetch_repo distilbert/distilbert-base-uncased 12040accade4e8a0f71eabdb258fecc2e7e948be <<'EOF'
config.json 483 git 150367d8744161cd17b3f6462a14f3a9648752da
tokenizer_config.json 48 git e5c73d8a50df1f56fb5b0b8002d7cf4010afdccb
vocab.txt 231508 git fb140275c155a9c7c5a3b3e0e77a9e839594a938
tokenizer.json 466062 git 949a6f013d67eb8a5b4b5b46026217b888021b88
model.safetensors 267954768 lfs 5e3f1108e3cb34ee048634875d8482665b65ac713291a7e32396fb18f6ff0063
EOF

echo "DistilBERT base present and verified. Use HF_HUB_OFFLINE=1 for runs."
