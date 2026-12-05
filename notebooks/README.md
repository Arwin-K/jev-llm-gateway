# Colab serving notebook

`day1_vllm.ipynb` runs on an explicitly selected Colab GPU runtime. First create a source archive from a **committed** local revision:

```bash
git archive --format=zip -o jev-source.zip HEAD
shasum -a 256 jev-source.zip
git rev-parse HEAD
```

Enter the archive SHA-256 in the notebook and upload the zip. This pins the notebook to the exact uploaded source without publishing a local commit. The notebook installs the gateway package from that archive, checks GPU allocation, installs vLLM in a notebook-local environment, starts a loopback server, checks readiness, sends two bounded requests, downloads a JSON result, and stops the server. Colab execution has not occurred; GPU, quota, and wheel compatibility are unknown. Do not turn this into a public tunnel.

For `day6_nvidia.ipynb`, also paste the full `git rev-parse HEAD` value as `SOURCE_REVISION`. Its environment record keeps both that revision and the archive digest; the digest verifies the uploaded bytes, while the revision identifies the committed source. The Day 6 notebook generates synthetic serving prompts and saves bounded benchmark/profile artifacts separately from the Day 1 smoke notebook.

The notebook's vLLM version is a starting pin, not a verified Colab combination. If installation fails, record the actual GPU/CUDA/Python/wheel facts and update the pin in a new checkpoint; do not report the experiment as run.

## DistilBERT training notebook

`day3_distilbert.ipynb` is a user-started virtual GPU workflow. Commit the source first, make a SHA-256-verified source zip, and upload private train/validation label JSONL files separately. The notebook checks CUDA before and after installing dependencies, validates the three-tier recorded-cost labels and split separation without printing prompt text, uses the pinned model revision shown in the notebook, and downloads the trained artifact plus runtime metadata. It does not provision compute, create labels, use the held-out test split, or run paid services. The current project audit found no trainable labels yet; see `docs/STATUS.md` and `docs/EXPERIMENTS.md`.

## Everyday router: grading and retraining on Colab

`everyday_colab.ipynb` is the Colab half of the everyday-router split described in `docs/EVERYDAY_ROUTER_DATA.md`. The Mac answers every prompt with both local models (`make everyday-answers`) and packs a SHA-256-indexed bundle (`make everyday-colab-bundle`). The bundle contains committed scripts, the manifest, answers, Mac pilot grades and benchmark train inputs. The notebook then does the following:
- verifies the bundle;
- installs the Mac's Ollama version and refuses a judge whose digest differs from the Mac's;
- checks Mac-versus-Colab judge agreement against the pre-registered gate;
- grades every answer (resumable from Drive) and writes labels, with the test split in its own file;
- retrains DistilBERT on CUDA;
- returns a hashed results zip.

Import it with `make everyday-colab-import RESULTS=<zip>`, then run `make export-everyday-router` and `make everyday-router-eval`. Ollama stays on loopback inside the runtime. The notebook does not provision compute or call paid services.

The old `day3_distilbert.ipynb` expects the retired three-tier recorded-cost labels and does not apply to this router.

## vLLM throughput and latency on a Colab T4

`vllm_t4_benchmark.ipynb` is a self-contained measurement run, needing no source upload, for one question: how fast does vLLM serve Qwen 2.5 on the GPU Colab assigns? A free T4 is enough.
- **Server:** vLLM 0.33.0, pinned; its install docs list compute capability 7.5+ (T4) as supported. It runs on loopback in float16, with the Hugging Face model revision pinned at run time.
- **Benchmark:** vLLM's own `vllm bench serve` measures two workloads, using random 256-token prompts with exactly 128 output tokens (`--ignore-eos`):
  - throughput: 200 requests, 16 at a time;
  - single-request latency: 20 requests, one at a time.
- **Models:** `Qwen/Qwen2.5-1.5B-Instruct`, then optionally `Qwen/Qwen2.5-7B-Instruct-AWQ`. The float16 7B does not fit a T4. A failed 7B run is recorded and does not discard the 1.5B result.
- **Output:** a zip with `summary.json`, every raw vLLM result JSON, the benchmark and server logs, and the GPU and package versions.

Run it with Runtime → Change runtime type → **T4 GPU**, then **Run all**. It has not been run yet, so no throughput figure exists until it is.
