---
name: excel-formula-repair-v2
description: Diagnose and minimally repair Excel formula defects using workbook evidence, explicit patch admission and reference-copy checks, then verify recalculation and preservation.
---

# Excel formula repair

Restore the existing workbook's intended calculations. Preserve sheet names (including whitespace), labels, source data, formats, layout and business assumptions. A plausible improvement to a working model is not evidence of a defect. Keep audit notes and optional improvements outside the workbook.

## Inspect calculation and copy behavior

Start with `inspect_book` and `audit_anchors` from the bundled scripts, then read focused regions around promising candidates with openpyxl. Both scanners produce hypotheses, not automatic repairs. Use labels, units, period headers, comparable formulas and precedents to establish intent. Avoid repeatedly printing the whole workbook.

Inspect `$` even when cached values are correct. Relative column/row references follow a copied formula; absolute ones stay fixed. For a series of periods, ask whether each operand should follow the destination period or remain on a shared assumption. A formula in the first period can produce the right value but have the wrong copy behavior. Use `copy_probe(formula, origin, targets)` to inspect horizontal/vertical translations and compare with existing peer formulas and labels. Never remove all `$` or assume every repeated fixed reference is wrong. Named ranges, structured references, dynamic references and special formulas may need manual inspection; the scanner does not cover them fully.

## Admit only necessary repairs

Make one patch list, with `sheet`, `cell`, `old`, `new`, `evidence`, `basis`, and `witnesses` for every edit. `evidence` must describe a contradiction in the original workbook and explain why the replacement resolves it without introducing a new convention. Supported bases:

- `broken_reference`: an invalid reference with an identifiable intended source.
- `parallel_formula`: a local outlier contradicted by equivalent unaffected peers.
- `period_or_label`: a referenced period/source disagrees with explicit headers or labels.
- `arithmetic_identity`: an existing total, unit or other workbook-defined identity is violated.
- `copy_semantics`: the row/column locking contradicts the intended copying direction and sources.

Each witness is `{"sheet": "…", "cell": "…"}` pointing to a nonempty cell in the **original input**, outside the full patch set. Include at least two distinct witnesses (one for a broken reference); use unaffected formulas, source labels or period headers that actually support the claim. Evidence cannot consist only of other proposed repairs. If a whole region is defective, its untouched headers, source facts or a separate equivalent region can still provide evidence. The admission helper checks these structural conditions; it cannot prove that your interpretation of the witnesses is correct.

Before adding an edit, ask: *What explicit relation is wrong before changing assumptions? Would this still be necessary after the already-supported root repairs?* Fix root causes; do not manually compensate their downstream symptoms. Changes justified only by invented scenarios, a more sophisticated business model, different financing/tax policies or a desire to eliminate every displayed discrepancy belong in sidecar suggestions. Do not broaden the repair scope to accommodate them. Copy semantics can justify a repair even when today's values match; that is distinct from inventing new business requirements.

Use `review_patches(input, patches)` to inspect admission results and witness values before writing. Reconsider every rejected patch and every expansion into another schedule; do not relabel weak evidence merely to pass the check. Read [the synthetic examples](references/example.md) only if the patch format or copy test is unclear.

## Apply, recalculate and submit

Use `apply_reviewed_patches(input, output, patches)`. It applies only admitted patches through the exact-scope OOXML writer. It preserves unrelated package parts and refuses shared/array/data-table formula changes. Keep `patches.json` and review output as sidecars. Regenerate from the original input whenever revising the patch list; do not accumulate experimental edits. Do not insert audit tabs, rename sheets, or broadly re-save with openpyxl.

Run `verify_patch_scope` before recalculation. Recalculate `output.xlsx` with the available native tool, then use `check_recalculated` to inspect new errors, changed values and a few important downstream results. Independently recheck the workbook relation that justified each repair cluster; self-consistency with your newly introduced assumptions is insufficient. Recheck anchor candidates against the patched formulas and evaluate rejected/remaining candidates honestly. Scope, cached values and absence of errors alone do not establish correctness.

Submit the minimally patched `output.xlsx`; use the separate recalculated copy for value checks, since engine serialization may rewrite unrelated package parts. Use the host's prescribed workflow if it explicitly requires cached output.

## Budget and helpers

Read the remaining time/calls returned by the host. With a five-minute budget, aim to finish candidate selection within three minutes and reserve the final minute and at least four requests for applying, recalculating, checking and submitting. Stop optional exploration earlier if needed. Submit the best supported patch, or an unchanged copy with an honest limitation, instead of exhausting the budget on extra scenarios. Never seek reference answers.

Each benchmark Python request is a fresh process; persist the patch list and reimport helpers:

```python
import sys, json
sys.path.insert(0, 'skill/scripts')
from repair_tools import inspect_book, verify_patch_scope, check_recalculated
from review_tools import audit_anchors, copy_probe, review_patches, apply_reviewed_patches
print(json.dumps({'inventory': inspect_book('input.xlsx', limit=10),
                  'anchors': audit_anchors('input.xlsx', limit=12)}, ensure_ascii=False))
```
