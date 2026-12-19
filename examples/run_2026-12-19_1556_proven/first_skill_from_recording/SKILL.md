---
name: monthly-sales-summary
description: Summarize a sales spreadsheet by month (YYYY-MM) and total amount. Use when given a spreadsheet with date, item, and amount columns and you need a per-month total.
---

## Inputs
- Path to a spreadsheet file (e.g., `sales` / `sales.ods` or `sales.xlsx`) with columns `date`, `item`, `amount`.

## Steps
1. Confirm the spreadsheet opens and shows the `sales` sheet with columns `date` (A), `item` (B), `amount` (C).
2. Insert a `month` (E) and `total` (F) header row, with one distinct month label per row (e.g., `2026-09`, `2026-10`, `2026-11`).
3. In each `total` cell, use `=SUMPRODUCT(MONTH(A2:A29)=9,C2:C29)` style formula matching the month in that row.
4. Verify the per-month totals (e.g., 1,276.87 / 2,071.85 / 2,260.40).
5. Add a column bar chart titled from the `total` column ("Column F") with the `month` labels on the axis.
6. Run `scripts/run.py <spreadsheet path>` to output the per-month totals as `YYYY-MM,total`.

## Done when
- `scripts/run.py` prints one line per month in the form `YYYY-MM,total`.
- The sheet contains `month` and `total` columns with matching SUMPRODUCT formulas and a column chart.