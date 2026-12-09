# Synthetic example

A quarterly table has the labels Quantity, Unit price and Revenue. In three periods, Revenue multiplies the period's quantity and price. In another period it adds them. The labels, units, and parallel-period pattern jointly support changing addition to multiplication.

```json
[
  {
    "sheet": "Quarterly",
    "cell": "D8",
    "old": "=D5+D6",
    "new": "=D5*D6",
    "evidence": "Revenue has currency units; Quantity is units and Unit price is currency/unit. Parallel periods multiply their corresponding inputs."
  }
]
```

Check the changed result against the existing source quantity times price. Verify that no other formulas, labels or package parts were modified. A different cell using a legitimate weighted average must not be changed to match a neighboring simple average just because the formulas differ. A cash forecast that could be made more sophisticated is a redesign proposal, not automatically a defect.

This invented example demonstrates the procedure; it is not a template of cells or fixes to apply to other workbooks.
