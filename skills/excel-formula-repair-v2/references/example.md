# Synthetic patch and copy examples

Suppose a workbook's `Quarterly` sheet labels B4 as units, C4 as price and D4 as revenue. D4 is `=B4+C4`, while independent peer rows multiply the two inputs. A supported patch could be:

```json
{"sheet":"Quarterly","cell":"D4","old":"=B4+C4","new":"=B4*C4",
 "basis":"arithmetic_identity",
 "evidence":"The units and unit-price headers require multiplication to obtain revenue; unchanged peer rows use that identity.",
 "witnesses":[{"sheet":"Quarterly","cell":"B3"},{"sheet":"Quarterly","cell":"C3"},{"sheet":"Quarterly","cell":"D5"}]}
```

Use real cells and evidence from the current workbook. A statement like “revenue should grow faster in a new scenario” does not justify changing this calculation. A proposed patch cannot serve as an independent witness for another proposed patch. Admission checks presence, immutability and evidence category; it does not certify meaning.

For a copy example, suppose a row represents each period's cost divided by that same period's revenue. A first-period formula `=F7/$F$3` produces the same current result as `=F7/F$3`, but copying right yields different denominators. Inspect:

```python
print(copy_probe('=F7/$F$3', 'F8', ['G8', 'H8']))
print(copy_probe('=F7/F$3', 'F8', ['G8', 'H8']))
```

The first keeps F3 fixed; the second follows G3 and H3. Use actual period headers and unaffected peer formulas to decide. If F3 instead holds a common reference price for every period, keeping the column fixed can be correct. Matching today's numeric result does not settle the question.
