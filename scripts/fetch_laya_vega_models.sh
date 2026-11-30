#!/bin/bash
# Resumable, hash-verified download of the pinned models used by the Laya vega fit experiment.
# All repositories are Apache-2.0 and ungated. Total about 1.8 GB. Afterwards run with HF_HUB_OFFLINE=1.
set -euo pipefail
source "$(dirname "$0")/hf_fetch_lib.sh"

# vega-U engine for the default 0.8B reader: exactly vegaml's runtime allow-list at the repo root.
fetch_repo nandakishorm/vega-U 3243ade3da192d0ba0e1f0405bb1a110023a87b9 <<'EOF'
config.json 68 git bf1d83d2104a8edc0fe631785bc38ff7e93d1235
vega_config.json 2552 git c92eb46450a8206b25d9765933b810b8acb05ed9
engine.safetensors 57433776 lfs 78f96be7c6a06abb873e573fcf9e43ef467010a30c72cd6cac32538cd7078db8
port.safetensors 8397120 lfs 398ae79d5e3956a3ed809d500fbdf57982d303c719e464bb81ba12a5ee7d23bd
stats.npz 58314 lfs f891292bb7cb2a7616bb925a3c2fe182c72b2899f36c16494445229bed1d3a12
EOF

fetch_repo Qwen/Qwen3.5-0.8B 2fc06364715b967f1860aea9cf38778875588b17 <<'EOF'
config.json 2907 git 715f0448b9d38103211f0ad88bbb4d6e4f4be8c9
model.safetensors.index.json 50900 git f691cefdb79d73270895ebd6d9594ddcecfc1838
tokenizer_config.json 16709 git fae3ce993e07c092ad024dde45e592379fde91bb
chat_template.jinja 7755 git 0ef09f214eaa6d9bca297988afc1454b5827b2c7
preprocessor_config.json 390 git 2ea84a437d448ff71b08df68fdd949d5cc4ebb64
video_preprocessor_config.json 385 git 3ba673a5ad7d4d13f54155ecd38b2a94a6dac8fe
merges.txt 3353259 git a494e019ca1502219fd0128658b979e5f05ae8e8
vocab.json 6722759 git 0aa0ce0658d60ac4a5d609f4eadb0e8e43514176
LICENSE 11544 git f938136e3adacfd92be087f6e113b5d6d97f678f
tokenizer.json 12807982 lfs 5f9e4d4901a92b997e463c1f46055088b6cca5ca61a6522d1b9f64c4bb81cb42
model.safetensors-00001-of-00001.safetensors 1746942600 lfs 04b1c301231dd422b8860db31311ab2721511346a32cb1e079c4c4e5f1fe4696
EOF

echo "All Laya vega models present and verified. Use HF_HUB_OFFLINE=1 for runs."
