# Example

Run `python3 scripts/demo.py` from the repository root. Generated workbooks and patch lists are written to the ignored `demo-output/` directory, so no benchmark data is needed or distributed.

The invented error is `Quarterly!D4 = B4+C4`, where headers identify units, unit price and revenue. Both versions replace it with `=B4*C4`. v2 additionally requires independent nonempty witnesses outside the proposed patch set. The demo tests that a self-witness is rejected.

`verify_patch_scope` verifies the exact package edits. It does not prove that a proposed business interpretation is correct. An optional LibreOffice run checks the toy numerical values; it is not an evaluation of model repair ability.
