---
name: excel-formula-repair
description: Diagnose and repair formula defects in existing Excel workbooks, preserving unrelated formulas, data and workbook structure; verify scoped changes after recalculation.
---

# Excel formula repair

Repair the existing workbook's intended calculation. A plausible redesign is not evidence that the original is defective. Preserve source facts, labels, formats, sheet names (including whitespace), layout and model assumptions unless the requested correction demonstrably requires changing them. Record optional business improvements as unresolved suggestions outside the workbook.

## Find evidence before changing cells

Start with a compact inventory and candidate scan using `scripts/repair_tools.py`. Candidate flags are hypotheses, not repair instructions. Read nearby labels, periods, units and precedents for the most relevant regions. Do not print every cell in a large workbook.

Look for broken references, inconsistent neighboring formula patterns, omitted or repeated terms, mismatched units/signs, wrong aggregation boundaries, incorrect lookup ranges, and constants embedded where a source reference is intended. Require workbook-internal evidence: consistent parallel periods, an explicit arithmetic identity, or a clearly identified source and label. A note suggesting a more sophisticated tax, debt or forecast model does not by itself justify rebuilding a working schedule.

For each proposed edit, record `sheet`, `cell`, `old`, `new` (an Excel formula), and `evidence` in a JSON patch list. State what should change and why the surrounding logic should stay. Prioritize high-confidence root causes over downstream symptoms. Do not fill intentional blanks or replace an error with a guessed number merely to eliminate the error display.

## Apply the smallest supported patch

Use `apply_patches(input, output, patches)` to edit ordinary existing cell formulas or replace a demonstrably incorrect constant with a formula. This helper changes only declared worksheet cells inside the XLSX package and preserves all other package parts. It refuses shared, array and data-table formula edits rather than silently flattening them. If a necessary edit is unsupported, explain that limitation and use an equally scoped supported method; do not rebuild or broadly re-save the workbook as a shortcut.

Keep audit records in `repair-log.json` or another sidecar file. Do not insert an audit tab, diagnostic labels, support schedules, comments or new business formulas into unrelated cells. When revising a patch, regenerate output from the original input and the full current patch list so reverted experiments cannot leak into the submission.

## Verify independently of your proposed answer

1. Run `verify_patch_scope(input, output, patches)` before recalculation. This checks that only declared cell values/formulas changed and other package parts stayed identical. It does **not** prove the formulas are correct.
2. Recalculate the candidate with the available native calculation tool. Use `check_recalculated(input, recalculated, patches)` and inspect the changed cells and a few important downstream results. Distinguish pre-existing errors from newly introduced ones; an unchanged error count is not sufficient.
3. Check the original task-specific relation using evidence independent of the formula you just wrote: a source total, a comparable period, a unit relationship, or another existing independent identity. A check created from the same new assumptions merely tests self-consistency.
4. Review changes outside the intended impact region. Revert unsubstantiated edits. Cached values can legitimately change downstream, so do not demand that all formula results remain equal to the defective input.

Submit the minimally patched `output.xlsx`, retaining its formulas and original package structure; use the separate recalculated copy for value checks. Do not substitute the recalculated copy just to obtain caches, because engine serialization can rewrite unrelated parts. In an environment that requires cached output, use its prescribed preservation workflow.

## Work within the execution budget

Read the available time and tool-call budget. Batch related inspection into compact outputs, avoid repeatedly dumping the workbook, and reserve time for writing, one recalculation, checking and submission. With a short budget, stop low-confidence exploration early and submit the best supported patch (or an unchanged copy with an honest limitation). Do not spend the final calls on an optional stress-test suite and miss submission. Only claim the checks actually performed; local validation is not benchmark correctness.

## Helper use

In the benchmark workspace, use the provided Python tool; each request runs a fresh process:

```python
import sys, json
sys.path.insert(0, 'skill/scripts')
from repair_tools import inspect_book, apply_patches, verify_patch_scope, check_recalculated
print(json.dumps(inspect_book('input.xlsx'), ensure_ascii=False))
```

Read focused regions with openpyxl without saving the workbook. Persist the evidence-backed patch list as `patches.json`. In later calls, import the helper again and load that file, then apply/verify. Paths and decisions must come from the current task; never search for reference answers. See [a small worked example](references/example.md) for the patch format and the difference between a defect and a redesign.
