# Native Mac Ollama models

The selected candidates are `qwen2.5:1.5b` (small) and `qwen2.5:7b` (medium). Ollama lists their downloads at approximately 986 MB and 4.7 GB respectively. Actual memory residency and load latency are unmeasured.

Install the native macOS Ollama app from https://docs.ollama.com/macos. After installing, use `ollama pull qwen2.5:1.5b`, then `ollama list` and `ollama ps`. With the server running locally, `make doctor-local` checks model tags, and `make chat PROMPT='Say hello' MODEL=small` sends one bounded request through the CLI. Do not equate a downloaded model with a successful inference.

The CLI targets Ollama's documented `http://127.0.0.1:11434/v1/chat/completions` compatibility surface: https://docs.ollama.com/api/openai-compatibility. On 2026-11-28 the CLI returned real answers from both tags and one Laya-routed `auto` answer (`evidence/testing/native-laya-cli-chat-smoke-20261128.txt`).

For medium, pull `qwen2.5:7b` only after checking free disk. Run one bounded `make chat PROMPT='Say hello' MODEL=medium`, then inspect `ollama ps` and Activity Monitor memory pressure. Record cold and warm load times, `size_vram`, and whether both tags remain loaded. An 18 GB unified-memory Mac may need sequential loading; sequential quality tests cannot establish simultaneous live routing. On 2026-11-28, `ollama ps` showed `qwen2.5:1.5b` at 1.2 GB and `qwen2.5:7b` at 4.8 GB, both 100% GPU; loading medium evicted small under default settings. Cold/warm load times and memory pressure remain unmeasured.
