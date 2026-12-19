---
name: sales-monthly-totals
description: Calculate monthly sales totals from a spreadsheet (sales.ods) and build a bar chart. Use when summarizing date/amount data by month (Sep–Nov 2026) in LibreOffice Calc.
---
```

## Inputs
- A LibreOffice Calc file named `sales` (in *Recent Documents*), sheet `sales`, with column A `date` (MM/DD/YY), B `item`, C `amount`, and data in rows 2–29.

## Steps
1. Open `sales` from the LibreOffice *Recent Documents* screen (columns are `date`, `item`, `amount`; data rows 2–29).
2. Add header `month` in `E1` and `total` in `F1`.
3. In `E2:E4` type the month labels `2026-09`, `2026-10`, `2026-11`.
4. In `F2:F4` use a month-sum formula, e.g. `=SUMPRODUCT(MONTH(A2:A29)=9,C2:C29)` then fill down to total each month.
5. Select range `E1:F4` and insert a Bar chart (Insert → Chart).
6. Close the chart and save the file.

## Done when
`scripts/run.py` runs against `sales.ods` and prints the three totals (one per month, sorted by month):
```
2026-09,1276.87
2026-10,2071.85
2026-11,2260.40