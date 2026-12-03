# Everyday prompts for the router

The first router was trained only on benchmark prompts: GSM8K math, MMLU multiple choice and MBPP code. In the chat UI it could not tell easy messages from hard ones. "hello" and "prove the twin prime conjecture" got nearly the same scores, and no prompt ever stayed on the small model. This page describes the everyday training set added to fix that, and how to rebuild it.

## What is in it

| Source | Prompts | License | What it adds |
|---|---|---|---|
| [databricks-dolly-15k](https://huggingface.co/datasets/databricks/databricks-dolly-15k) @ `bdd27f4` | 640 (80 from each of 8 categories) | CC BY-SA 3.0 | open/closed/general QA, classification, brainstorming, information extraction, summarization, creative writing |
| [OpenAssistant oasst1](https://huggingface.co/datasets/OpenAssistant/oasst1) @ `fdf72ae` | 400 English opening messages | Apache-2.0 | what real users type first: advice, explanations, code help, opinions |
| `data/everyday_casual_v1.json` (this repository) | 166 | repository license | greetings, thanks, small talk, questions about the assistant, quick math, conversions, facts, edits, simple advice, and a few harder everyday requests |

- Prompts are capped at 2,000 characters, and duplicate and toxic oasst1 messages are removed.
- Prompts are grouped: one Dolly row, one oasst1 conversation, or one casual intent with its surface variants ("hi", "hello", "hey"). Each group goes to train (70%), validation (15%) or test (15%) by hash, so variants of one message never sit on both sides of a split.
- The sources are downloaded and hash-checked into `data/everyday_sources/`, which git ignores. Nothing is redistributed.

## How prompts are labelled

A router needs, per prompt and per model, "was this model's answer good enough?" Everyday prompts have no answer key, so:

1. **Answer.** `qwen2.5:1.5b` (small) and `qwen2.5:7b` (medium) answer every prompt the way the CLI serves them: up to 256 output tokens, temperature 0, seed 0.
2. **Judge.** `phi4:14b` (MIT, a different model family, so no model grades itself) scores each answer from 1 to 5 against a fixed rubric. It does not know which model wrote the answer, and it sees Dolly's human answer as a reference. The rubric checks facts, arithmetic and code. It gives a brief, friendly reply to a casual message full marks and does not reward length.
3. **Label.** A score of 4 or more counts as correct. This threshold was fixed before any labels existed (`docs/DECISIONS.md`, 2026-11-30).

Labels use the same row format as benchmark results, so the existing trainer and exporter read them unchanged. Test-split labels are written to a separate file that no training step reads.

The judge stands in for human grading. In a 30-prompt pilot it caught factual errors and gave the two models different pass rates (small 15/30, 7B 23/30), but nobody has audited it by hand.

## Rebuild or extend it

```bash
make fetch-everyday            # pinned, hash-checked sources
make everyday-manifest         # runs/everyday-manifest-<EVERYDAY_RUN>.jsonl
ollama pull phi4:14b           # judge, 9.1 GB, once
make everyday-label            # ~8 h awake on an M3 Pro; resumable if interrupted
make distilbert-everyday       # retrain the router on benchmark + everyday labels
make export-everyday-router    # package it for the CLI
```

### Faster: grade and retrain on a Colab GPU

Answering stays on the Mac, so the labels describe the models as the CLI serves them. Grading (about 5.4 h of the 8 h on an M3 Pro) and retraining move to Colab:

```bash
make everyday-answers          # Mac, ~2.8 h awake from scratch; resumable
make everyday-colab-bundle     # Mac: runs/everyday-colab-bundle-<EVERYDAY_RUN>.zip, SHA-256 per file
```

1. Put the bundle in `MyDrive/everyday-colab/`.
2. Open `notebooks/everyday_colab.ipynb` in Colab on a GPU runtime and choose **Run all**.

The notebook:
- verifies the bundle;
- installs the Mac's Ollama version;
- refuses a judge whose digest differs from the Mac's;
- re-grades the 60 Mac pilot answers and stops if fewer than 54 pass/fail outcomes agree (`docs/DECISIONS.md`, 2026-12-02);
- grades everything else, resumably on Drive;
- writes the labels, keeping test labels in their own file;
- retrains DistilBERT on CUDA;
- downloads a hashed results zip.

Back on the Mac:

```bash
make everyday-colab-import RESULTS=~/Downloads/everyday-colab-results-<run>-<time>.zip
make export-everyday-router
make everyday-router-eval      # validation once, against the pre-registered adoption rule
```

To cover more of the traffic you actually see, add groups to `data/everyday_casual_v1.json` (or a new version of it) and rerun. Answers and grades already in place are kept.

## Results

The first labelled run (`everyday-colab-20261130`) graded all 2,411 answers on a Colab T4. Colab and Mac judges agreed on pass/fail for 57 of 60 pilot answers.

The retrained router ranks everyday prompts much better: mean AURC 0.220, against 0.404 for the benchmark-only router. It is not worse on benchmarks. It still keeps no prompt on the small model at the 0.90 target, so under the pre-registered rule it did not replace the CLI default. Full results: `docs/EXPERIMENTS.md` (2026-12-02/03).
