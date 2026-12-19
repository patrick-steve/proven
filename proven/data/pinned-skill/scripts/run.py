#!/usr/bin/env python3
import sys
import re
from collections import defaultdict


def _read_rows(path):
    try:
        import openpyxl
        wb = openpyxl.load_workbook(path, data_only=True)
        ws = wb.worksheets[0]
        rows = []
        for r in ws.iter_rows(values_only=True):
            rows.append(list(r))
        return rows
    except Exception:
        pass

    # fallback: parse CSV/TSV
    sep = "\t" if "\t" in open(path).readline() else ","
    rows = []
    with open(path, newline="") as fh:
        for line in fh:
            line = line.rstrip("\n")
            if not line:
                continue
            rows.append(line.split(sep))
    return rows


def _to_number(v):
    if v is None:
        return None
    if isinstance(v, (int, float)):
        return float(v)
    s = str(v).replace(",", "").strip()
    try:
        return float(s)
    except ValueError:
        return None


def _month_key(date_val):
    if hasattr(date_val, "year") and hasattr(date_val, "month"):
        return (date_val.year, date_val.month)
    s = str(date_val).strip()
    m = re.search(r"(\d{4})[-/](\d{1,2})", s)
    if m:
        return (int(m.group(1)), int(m.group(2)))
    parts = [p for p in re.split(r"[-/ ]", s) if p]
    if len(parts) == 3:
        for order in ((1, 2, 0), (0, 1, 2)):  # MM/DD/YY then DD/MM/YY
            try:
                a, b, c = (int(parts[i]) for i in order)
                y, mo, d = parts[order[2]], parts[order[0]], parts[order[1]]
                yr = int(y)
                if yr < 100:
                    yr += 2000
                if 1 <= a <= 12 and 1 <= b <= 31:
                    return (yr, a)
            except (ValueError, IndexError):
                pass
    return None


def main():
    if len(sys.argv) < 2:
        print("Usage: run.py <spreadsheet>", file=sys.stderr)
        sys.exit(1)
    path = sys.argv[1]
    rows = _read_rows(path)
    if not rows:
        sys.exit("No data rows found.")

    header = [str(c).strip().lower() if c is not None else "" for c in rows[0]]
    data = rows[1:]

    col_date = col_amt = None
    for i, h in enumerate(header):
        if h == "date" and col_date is None:
            col_date = i
        if h == "amount" and col_amt is None:
            col_amt = i
    if col_date is None or col_amt is None:
        col_date, col_amt = 0, 2

    totals = defaultdict(float)
    for r in data:
        if not r or len(r) <= max(col_date, col_amt):
            continue
        key = _month_key(r[col_date])
        amt = _to_number(r[col_amt])
        if key and amt is not None:
            totals[key] += amt

    for (year, month) in sorted(totals):
        print(f"{year:04d}-{month:02d},{totals[(year, month)]:.2f}")


if __name__ == "__main__":
    main()