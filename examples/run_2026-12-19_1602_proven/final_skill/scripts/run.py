import sys
import csv
from collections import defaultdict

def determine_decimal_separator(s):
    if '.' not in s and ',' not in s:
        return '.'
    if '.' in s and ',' in s:
        return '.' if s.rfind('.') > s.rfind(',') else ','
    parts = s.split(',')
    if len(parts) == 2 and len(parts[1]) == 2:
        return ','
    return '.'

def parse_amount(s, dec_sep):
    s = s.strip().replace(' ', '')
    thousands = '.' if dec_sep == ',' else ','
    return float(s.replace(thousands, '').replace(dec_sep, '.'))

def main():
    if len(sys.argv) < 2:
        sys.exit("Missing input file path")
    
    path = sys.argv[1]
    totals = defaultdict(float)
    
    with open(path, 'r', newline='', encoding='utf-8') as f:
        content = f.read()
        header = content.split('\n')[0]
        delimiter = ';' if ';' in header else ','
        
        reader = csv.reader(content.splitlines(), delimiter=delimiter)
        next(reader, None)
        
        for row in reader:
            if len(row) < 3:
                continue
            
            date_str = row[0].strip()
            amount_str = row[-1].strip()
            
            if not date_str or not amount_str:
                continue
            
            parts = date_str.split('/')
            if len(parts) != 3:
                continue
                
            try:
                a = int(parts[0])
                b = int(parts[1])
                c = int(parts[2])
            except ValueError:
                continue
            
            if a > 12:
                d, m, y = a, b, c
            elif b > 12:
                d, m, y = b, a, c
            else:
                d, m, y = a, b, c
            
            if y < 100:
                y += 2000 if y < 50 else 1900
            
            month_key = f"{y:04d}-{m:02d}"
            
            dec_sep = determine_decimal_separator(amount_str)
            amt = parse_amount(amount_str, dec_sep)
            
            totals[month_key] += amt

    for month in sorted(totals):
        print(f"{month},{totals[month]:.2f}")

if __name__ == "__main__":
    main()