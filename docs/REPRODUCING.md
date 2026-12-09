# Reproduction guide and boundaries

## 1. Replay statistics from released records

```bash
python3 scripts/reproduce.py
```

This is the fully executable, offline reproduction path. It regenerates main and supplementary tables, per-run and group results, and trace metrics from the recorded scores and compact tool events. It checks their agreement with the saved study analyses. It does not need a model, LibreOffice, or benchmark downloads. Checksums establish consistency of released records, not independent proof of original model behavior.

The executable synthetic example is separate:

```bash
python3 -m pip install -r requirements.txt
python3 scripts/demo.py
```

## 2. Acquire the original benchmark and evaluator

Download from upstream and verify the exact archive hash:

```bash
python3 scripts/fetch_benchmark.py --download --upstream
```

Or use an already downloaded ZIP:

```bash
python3 scripts/fetch_benchmark.py --archive /path/to/spreadsheetbench-v2-verified.zip
```

The script writes only the selected task metadata unless `--extract-inputs` is requested. `--include-references` is a separate evaluator-only option. Never expose the reference folders or grading metadata to an evaluated agent. The upstream download option retrieves only pinned, hash-checked source files and does not execute them. Consult upstream installation instructions for evaluator dependencies and licensing.

SHA-256: `217f73179be93137f0c56e33c926e2ac9501398b6db506d2f14c017912d06d1c`.

Upstream commit: `3f71185636520f659f1edf303bd1b4d5451bb46b`.

## 3. Independently regrade original submissions

The public release does not include the 115 sealed workbooks or full input/recalculation caches, so it cannot independently rerun their grading. Those artifacts remain in the original project workspace. The recorded input/submission hashes, grader commit, environment, scores, failure counts and wrapper correction are released for audit. Do not label statistics replay as regrading.

On the original machine, the archived controller's grading path stages original input/reference files, recalculates input/reference and sealed output copies, and calls `evaluation.py` with one worker. The frozen inference files and post-inference adapter are available under `archive/controller/`. The original full workspace contains their dependencies and guard records; copying those files alone into a new directory is insufficient.

## 4. Run a new model experiment

A new experiment requires an agent host providing bounded Python execution, native recalculation and one-shot submission, plus a model account. The original used a specific Codex app-server binary and hosted gpt-6.1-sol / medium, with existing ChatGPT sign-in. That hosted model and protocol may not be available in another environment. No account tokens or executable client binaries are distributed.

Use a new output directory and new manifest. Preserve the frozen 20 tasks, two repetitions, three conditions, identical inputs and common budgets. Mount only the selected Skill in its condition. Withhold task labels/reference data and grading feedback until all inference has ended. Record model/engine/client versions, actual budgets, usage, all valid failures and infrastructure exceptions. Compare new results separately; do not overwrite or merge them into the published 120 runs.

A portable host integration would need to adapt runtime paths, macOS Seatbelt rules, client protocol and checkpoint guard records. `archive/controller/` documents the historical implementation, not a turnkey cross-platform inference runner. The original runtime path is explicitly redacted. Both Skill versions themselves are portable Python/openpyxl helpers, subject to the documented formula limitations.

## Checks performed for this release

The packaging process recomputed all tables without inference, checked compact trace sums against the original analyses, verified both Skills against frozen hashes, and exercised both patch formats on an invented workbook. Native demo recalculation, when used, is a separate packaging check and does not alter the experiment's engine or results. Full formal inference was not rerun for this release.
