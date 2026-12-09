# Final experiment protocol

This document summarizes the frozen formal study in English. The original protocol and its hash are preserved in `evaluation/PROTOCOL.md` and `evaluation/manifest.json`. This release does not amend the tested Skills or results.

## Selection and separation

The original group-based split is `evaluation/split-v1.json`. Workbook groups 01 and 03 were development-only; groups 04, 06 and 09 formed the 26-task held-out pool. Color-formatting tasks were excluded before examining final scores. Twenty tasks were selected using only group/category metadata, with quotas 7/6/7 and 2–3 tasks in each of nine formula-error categories. Among eligible subsets, the one minimizing SHA-256 of the fixed selection string and ordered task IDs was selected. Six other held-out tasks remained unused.

The exact selection and 120-job order are in the manifest. The second repetition reverses task order and changes the cyclic order of conditions. The seed is an ordering/selection seed; the model's sampling seed was not configurable. Repeated tasks are correlated within three source workbooks.

## Intervention and common budget

Each task has Bare, v1 and v2 runs in each of two repetitions. Bare has the same Python, recalculation and submit tools but no repair Skill. v1 and v2 receive their frozen instructions and helpers. The model and budget are fixed for all conditions: gpt-6.1-sol / medium / default service tier; 300 seconds, 15 workbook requests, 60 seconds per command, 8,000 returned characters. Code-wrapper calls do not add to the workbook request count. There is no token cap.

All six copies for a task have identical input hashes. Each run uses a fresh session and task directory. Neither task ID/category filenames, reference workbooks, grading coordinates nor other runs' results are available to the evaluated model. The common instruction is retained in `archive/task-prompt-example.md`.

## Submission and evaluation

Submission seals one output workbook and ends workbook tool access. Budget exhaustion or normal completion without submission is a primary failure with no fabricated raw cell score. Model/transport/configuration faults stop execution and are not ordinary zero scores. All attempts and any replacements are recorded; the released results contain no performance-selected reruns.

Only after all 120 valid terminal outcomes were reached were held-out reference files loaded for scoring. Scoring uses the pinned upstream evaluator with local LibreOffice 26.8.3.1 recalculation. This is a macOS adaptation, not the official Linux/UNO environment. Engine-dependent cached values and special formulas may differ.

An evaluation-wrapper bug initially treated legitimate mismatch messages as infrastructure failures. The post-inference adapter accepts those messages only when corresponding cell-failure evidence exists and still rejects missing, ungraded or unknown errors. It was applied uniformly to all 115 submitted artifacts. It changed neither scoring rules nor submissions and performed no new inference.

## Analysis

The primary endpoint is full-task success over 40 planned runs per condition. Five budget-exhausted non-submissions count as failures. Target-only pass rate and mean target-check score were added after the primary analysis and are marked post-hoc. Counts of preservation passes use the upstream reported regression accuracy, including its rounding and tolerance behavior.

Tool time is summed from recorded request durations. Total elapsed time also includes generation, waiting and orchestration. The difference is not a pure measure of model thinking. Input-token totals include cached/repeated contexts and do not directly measure subscription usage. Results by task, repetition, category and workbook group are descriptive, not independent large-sample evidence.
