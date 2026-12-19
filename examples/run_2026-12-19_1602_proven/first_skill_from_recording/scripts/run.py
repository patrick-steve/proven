import sys
from datetime import datetime
from collections import defaultdict

try:
    from odf.opendocument import load
    from odf.table import Table, TableRow, TableCell
except ImportError as e:
    sys.exit("ERROR: need the 'odfpy' package (pip install odfpy). %s" % e)


def get_text(cell):
    from odf.text import P
    parts = []
    for p in cell.getElementsByType(P):
        parts.append(p.firstChild.data if p.firstChild else "")
    return "".join(parts).strip()


def main():
    path = sys.argv[1] if len(sys.argv) > 1 else "sales.ods"
    doc = load(path)
    sheet = doc.spreadsheet.getElementsByType(Table)[0]

    dates = []
    amounts = []
    for tr in sheet.getElementsByType(TableRow):
        cells = tr.getElementsByType(TableCell)
        if not cells or len(cells) < 3:
            continue
        date_txt = get_text(cells[0])
        amt_txt = get_text(cells[2])
        if not date_txt or not amt_txt:
            continue
        if not amt_txt.replace(".", "").replace(",", "").isdigit():
            continue  # skip header row

        d = datetime.strptime(date_txt, "%m/%d/%y")
        dates.append(d)
        amounts.append(float(amt_txt.replace(",", "")))

    totals = defaultdict(float)
    total_amounts = 0.0
    for d, a in zip(dates, amounts):
        totals[d.strftime("%Y-%m")] += a
        total_amounts += a

    for month in sorted(totals):
        print("%s,%s" % (month, "%.2f" % totals[month]))


if __name__ == "__main__":
    main()