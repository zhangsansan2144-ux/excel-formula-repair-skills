# Metric definitions

| Metric | Definition |
|---|---|
| Full-task success | Recorded upstream aggregate accuracy is 1 for a sealed submission; no submission gives 0. Both target and preservation criteria must meet the evaluator's requirements. |
| Target-only pass rate | Modification accuracy is 1 and modification failure count is 0, divided by all 40 runs. Preservation is ignored. Post-hoc. |
| Mean target-check score | Mean of per-run modification accuracies over all 40 runs, assigning zero to non-submissions only in this derived aggregate. Raw absent scores stay null. Post-hoc. |
| Preservation passes | Submitted runs with upstream-reported regression accuracy equal to 1. This can include tolerated/rounded differences. |
| Preserved but incomplete | Preservation passes while modification accuracy is below 1. |
| Tool execution seconds | Sum of the recorded response durations, rounded to three decimals per run. |
| Python errors | Historical name for tool events with a nonzero, non-null exit code; it is an operational count, not a diagnosis of error cause. |

The upstream grader rounds accuracy values to four decimals and promotes regression accuracy at least 0.998 to 1. Consequently, a preservation pass is not a guarantee of zero changed cells. Raw failure counts and overflow counts remain in the result records. The release uses the existing scores and does not apply a new threshold.

The modification checks may cover downstream values, labels and structural cells as well as root formulas. Their mean score must not be described as a fraction of independent erroneous formulas repaired.

Main results: Bare 0/40; v1 17/40; v2 10/40. Target-only passes: 2/40, 19/40, 11/40. Preservation passes: 1/40, 27/40, 32/40. Preserved-but-incomplete runs: 1, 10, 22.
