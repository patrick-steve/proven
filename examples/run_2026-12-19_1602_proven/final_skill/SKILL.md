---
name: sales-monthly-totals
description: Calculate monthly sales totals from a CSV file and print them sorted by month. Use when summarizing date/amount data by month in Sept, Oct, Nov 2026.
---

## Inputs
- A CSV file path is passed as the first command-line argument.
- The file contains a header row. The delimiter is either a comma (`,`) or a semicolon (`;`).
- Columns: `date`, `item`, `amount`. The `amount` column is the last column.
- The `date` column uses **day/month/year** format (DD/MM/YYYY) with slash separators. Detection rule: if the first number is > 12, it is the Day. If the first is ≤ 12 and the second is > 12, it is the Month. Otherwise, assume the first is the Day (per the recorder's standard).
- The `amount` column contains decimal numbers. The decimal separator and thousands separator are detected from the values (e.g., `1,234.56` vs `1.234,56`).

## Steps
1. Read the input CSV file using `sys.argv[1]`.
2. Detect the delimiter by examining the header row (if `;` is present, use `;`, otherwise `,`).
3. Parse each row, skipping the header. Extract the date and amount (last column).
4. Parse the date:
   - Split by `/`.
   - Interpret parts based on value magnitude to determine Day/Month/Year (standard DD/MM/YYYY assumed if ambiguous).
   - Normalize 2-digit years to 4 figures.
5. Parse the amount:
   - Detect if `.` or `,` is the decimal separator based on occurrence and position (digits following the last separator are decimals, usually 1-2 digits).
   - Remove thousands separators and convert to float.
6. Aggregate amounts by month (YYYY-MM).
7. Print results as `YYYY-MM,total` sorted by month.

## Done when
`scripts/run.py` runs against the input file and prints the monthly totals (one per line, sorted by month):
`YYYY-MM,amount`

## Repair log
- Computer: bare, newer, older — Failed on import `odf` (odfpy not installed). Changed to use `csv` and `datetime` from Python standard library.
- Computer: smaller — Read SKILL.md which said MM/DD/YY, but data was DD/MM/YYYY. Changed SKILL.md to explicitly state DD/MM/YYYY and instructed date parsing to handle this correctly.
- Computer: teammate — Failed to parse rows because the file used semicolon separators and European decimal formats (`78,20`). Implemented automatic delimiter detection and decimal/thousands separator normalization.