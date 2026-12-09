# Repair Without Redesign

**Evaluating Agent Skills for Excel Formula Debugging**

Can a reusable Skill help an agent repair complex Excel workbooks while preserving unrelated content? In our local adaptation of **SpreadsheetBench 2 Verified**, Skill v1 achieved **42.5% full-task success**, compared with **0.0% for Bare** and **25.0% for Skill v2**.

This is the A9 final project for the CUHK-Shenzhen NLP course, Fall 2026, by **LI MEI, LIU Qiuyi and HE YUAN**. These are descriptive results from 20 held-out tasks in **three workbook groups**, with two independent runs per condition (120 runs total). They are **not official leaderboard scores**.

## Reproduce the reported numbers

Python 3.10 or later is sufficient. This command uses the standard library, requires no account or API key, and does not call a model:

```bash
python3 scripts/reproduce.py
```

It checks the frozen Skill hashes, task coverage, paired input hashes, recorded scores and tool-event summaries, then writes `reproduced/main_table.md`, CSV tables, and a verification record. It reproduces statistics **from recorded scores**, not a fresh benchmark evaluation.

| Condition | Full-task success | Target-only pass rate* | Mean target-check score* | Preservation passes |
|---|---:|---:|---:|---:|
| Bare | 0/40 (0.0%) | 5.0% | 39.8% | 1/40 |
| Skill v1 | 17/40 (42.5%) | 47.5% | 84.2% | 27/40 |
| Skill v2 | 10/40 (25.0%) | 27.5% | 73.8% | 32/40 |

\* Post-hoc supplementary metrics. Every denominator is 40; non-submissions contribute zero to these aggregates. Target-only measures omit preservation checks. The mean target-check score is not the proportion of independent formulas repaired. The primary endpoint is unchanged.

Bare's two target-only successes both failed preservation. v2 preserved more workbooks than v1, but 22 of its runs passed preservation while leaving target repair incomplete, compared with 10 for v1. This suggests a possible cost of stricter repair admission within the fixed budget; the study does not isolate its causal mechanism.

## Use a Skill

Both versions are complete Skill folders with instructions, scripts, examples and agent metadata:

- [Skill v1](skills/excel-formula-repair/SKILL.md): evidence-based diagnosis, minimal OOXML patches, scope checks and recalculation checks.
- [Skill v2](skills/excel-formula-repair-v2/SKILL.md): adds witness-based patch admission, anchor auditing and formula-copy probes.

v1 was stronger on the held-out complete-repair metric. v2 is an experimental alternative, not an established improvement. The distributed Skill files are byte-identical to those used in the formal study.

Install the helper dependency and copy the chosen Skill into the directory configured by your agent:

```bash
python3 -m pip install -r requirements.txt
python3 scripts/install_skill.py --version v1 --destination /path/to/your-agent/skills
```

Use the actual Skill directory for your agent. The installer refuses to overwrite an existing Skill. Explicitly select **one** version for a run; loading both changes the experimental condition. A Skill is instructions and helpers for an agent, not a standalone model or automatic repair service.

Example request:

> Use the Excel formula repair Skill to identify and minimally repair supported formula defects in input.xlsx. Save output.xlsx, keep the patch log separately, and report which checks you actually performed.

The helper examples inside the frozen instructions assume the study mounted the Skill as `skill/`. Outside that harness, point Python to the chosen installed Skill's `scripts/` directory. Your host must provide file access, Python execution, a native spreadsheet recalculation tool, and a way to return the workbook. `openpyxl` itself does not calculate formulas.

## Try the synthetic example

```bash
python3 scripts/demo.py
```

The demo creates an invented workbook, applies the v1 and v2 patch formats, verifies their edit scope, and checks that v2 rejects a proposed repair used as its own witness. It calls no model and uses no benchmark answers. Use a fresh `--output` directory for another run.

For optional native recalculation:

```bash
python3 scripts/demo.py --output demo-output-recalculated --soffice /path/to/soffice
```

The numerical checks expect revenue 30 for the repaired row and 48 for an unchanged row. This toy demonstration is not evidence of benchmark accuracy.

## Regenerate the report figures

The optional entry point cited in the paper is also included:

```bash
python3 -m pip install -r requirements-report.txt
python3 report/build_report_assets.py
```

This packaging adapter reads the released evaluation records and uses built-in Helvetica fonts instead of a machine-specific font directory. It writes the workflow/result PDFs and data snapshot under the ignored `report/paper/figures/` and `report/evidence/` directories. It does not run models or modify the course report.

## Evaluation protocol

- Model: `gpt-6.1-sol`, `medium`, standard/default service tier.
- Budget: 300 seconds and 15 workbook-tool requests per run, including submission. Each command has a 60-second limit and returns at most 8,000 characters.
- Input: corrupted workbook and task instruction only. Reference workbooks and grading coordinates were withheld during inference.
- Conditions: Bare, Skill v1 and Skill v2, with identical inputs and common tools. Skill scripts are part of the intervention, so this is not a text-only prompt ablation.
- Repetitions: two fresh sessions per condition and task. The client had no controllable sampling seed. The recorded selection seed controls task selection/order only.
- Grading: all 120 model runs ended before reference-based scoring. There were 115 submissions and 5 budget-exhausted non-submissions; all five count as primary failures.
- Engine: local macOS LibreOffice **26.8.3.1**. The official Linux/UNO execution environment was not reproduced.

See [the protocol](docs/PROTOCOL.md), [environment versions](environment.json), [task list and order](evaluation/tasks.json), and [metric definitions](docs/METRICS.md).

## Repository map

| Path | Contents |
|---|---|
| `skills/` | Two frozen Skill versions |
| `scripts/reproduce.py` | Offline table generation and tool-event metric replay |
| `scripts/demo.py` | Executable synthetic repair example |
| `scripts/fetch_benchmark.py` | Dataset acquisition, SHA-256 checking, optional fixed evaluator download |
| `evaluation/` | Frozen split/manifest, 120 recorded results, analysis, compact tool events and provenance |
| `archive/controller/` | Historical inference/grading source for inspection; runtime path redacted |
| `docs/REPRODUCING.md` | Boundaries between statistics replay, regrading and new inference |

The original `evaluation/PROTOCOL.md` is the frozen Chinese protocol retained for provenance. `docs/PROTOCOL.md` is an English explanation of the final experiment. Historical source under `archive/` is **not** a portable full-inference command. See its [README](archive/README.md).

## When not to use it

Do not use these helpers to redesign a workbook, invent business assumptions, or make unsupported changes just to remove error displays. The writer rejects shared, array and data-table formula edits. Macros, external links, complex structured references and special calculation features need an appropriate native workflow and additional review. Evidence admission and exact edit scope do not prove semantic correctness.

If there is insufficient workbook evidence, report the uncertainty instead of guessing. Maintain the original file. Use the separately recalculated copy for validation and keep the minimally patched workbook as the deliverable, subject to the host's caching requirements.

## Limits and provenance

Twenty tasks from three related workbook groups provide limited evidence for generalization. Time and token observations depend on the hosted service and local hardware. Reported input-token counts include repeated/cached contexts and are not subscription cost estimates. Skill text bytes/words can be audited directly, but an isolated tokenizer-based Skill load cost was not measured.

A post-inference wrapper correction distinguished ordinary scored cell mismatches from infrastructure errors. It applied uniformly to all 115 submissions, changed neither upstream scores nor thresholds, and did not rerun models. The original correction record is included in `evaluation/grading-adapter.json`.

Public traces are compact, allowlisted projections of actual tool events. They retain timings, counts, usage and evidence flags, while omitting raw model text, tool payloads, account/session identifiers and local paths. Original workbooks, full execution logs, and course submission files containing student IDs/contact details are not distributed here. This release cannot independently regrade sealed workbooks without those original artifacts.

## Sources and acknowledgments

- [SpreadsheetBench 2 Verified](https://spreadsheetbench.github.io/blog/spreadsheetbench-2-verified/)
- [Benchmark code](https://github.com/RUCKBReasoning/SpreadsheetBench-2), fixed commit `3f71185636520f659f1edf303bd1b4d5451bb46b`
- [Verified dataset](https://huggingface.co/datasets/KAKA22/SpreadsheetBench-v2)
- [Agent Skills specification](https://agentskills.io/home)
- [CUHK-Shenzhen NLP course project requirements](https://nlp-course-cuhksz.github.io/final-project.html)

Developed as a course project. The course report contains the author contribution and AI-use statements. Benchmark data and evaluator code remain subject to their upstream terms; this repository provides acquisition instructions instead of redistributing them.
