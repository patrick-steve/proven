#!/usr/bin/env python3
import sys
import csv
import re
from decimal import Decimal, InvalidOperation
from datetime import datetime

def detect_delimiters_and_decimal(headers, sample_rows):
    """
    Detects if the field separator is comma or semicolon,
    and if the decimal mark is dot or comma.
    """
    # We primarily rely on the fact that if the file is semicolon-separated,
    # decimal commas might be present. If comma-separated, decimal dots are common,
    # but decimal commas are possible if fields are quoted.
    # However, a simpler heuristic: check the number of columns.
    # If split by ';' gives 3+ consistent columns, it's ';'.
    # If split by ',' gives 3+ consistent columns, it's ','.
    
    # Let's check the first data row to infer structure.
    if not sample_rows:
        return ',', '.'
        
    first_row = sample_rows[0]
    # Try splitting by ';'
    sep_count_semi = first_row.count(';')
    sep_count_comma = first_row.count(',')
    
    # If semi count is high and comma count is low/absent in the context of headers,
    # it's likely semi-separated.
    # A more robust way: use the header line.
    header_str = headers if isinstance(headers, str) else ','.join(headers)
    
    # Actually, better to just look at the raw text of the first line if we have it.
    # Let's assume we can access the raw file content for detection logic in main.
    # Here we just return defaults if unknown, but main will do the real detection.
    return ',', '.'

def main():
    if len(sys.argv) < 2:
        print("Usage: run.py <file>", file=sys.stderr)
        sys.exit(1)
    
    path = sys.argv[1]
    
    try:
        # Read raw file to detect delimiters accurately
        with open(path, 'r', encoding='utf-8') as f:
            content = f.read()
            lines = content.splitlines()
            if not lines:
                sys.exit("No data")
            
            header_line = lines[0].strip()
            data_lines = lines[1:]
            
            # Detect delimiter: count commas and semicolons in header
            # If headers are 'date;item;amount', semi count > 0, comma count 0.
            # If 'date,item,amount', comma count > 0, semi count 0.
            semi_count = header_line.count(';')
            comma_count = header_line.count(',')
            
            # If both are present, it's tricky, but usually one is dominant for separation.
            # Standard heuristic: if ';' is present and ',' is not (or less), use ';'.
            if semi_count > 0 and semi_count >= comma_count:
                delimiter = ';'
            else:
                delimiter = ','
            
            # Detect decimal mark
            # Look at the 'amount' column in the first valid data row.
            decimal_mark = '.'
            first_data_line = data_lines[0].strip() if data_lines else ""
            # Split by detected delimiter
            cols = first_data_line.split(delimiter)
            if len(cols) >= 3:
                amt_str = cols[2].strip()
                if ',' in amt_str and '.' not in amt_str:
                    decimal_mark = ','
                elif '.' in amt_str and ',' not in amt_str:
                    decimal_mark = '.'
                # If both or neither, assume default dot, but we'll handle both in parsing.
            
            # Parse CSV using csv reader with detected delimiter
            import io
            fobj = io.StringIO(content)
            reader = csv.DictReader(fobj, delimiter=delimiter)
            
            totals = {}
            
            for row in reader:
                date_val = row.get('date', '').strip()
                amt_raw = row.get('amount', '').strip()
                
                if not date_val or not amt_raw:
                    continue
                
                # Parse Date
                # Assume DD/MM/YYYY as per SKILL.md, but handle MM/DD/YYYY if first num > 12
                # Split date string by /
                parts = date_val.split('/')
                if len(parts) < 3:
                    continue
                try:
                    p0 = int(parts[0])
                    p1 = int(parts[1])
                    p2 = int(parts[2])
                except ValueError:
                    continue
                    
                # Determine order
                day, month = p0, p1
                # Heuristic: if first number > 12, it must be day (since month <= 12 usually, 
                # unless it's MM/DD and month is valid but day is invalid? No.
                # If p0 > 12, it cannot be month, so it is Day. (DD/MM/YYYY)
                # If p1 > 12, it cannot be month, so it is Day. (MM/DD/YYYY)
                if p0 > 12 and p1 <= 12:
                    day, month = p0, p1
                elif p1 > 12 and p0 <= 12:
                    day, month = p1, p0
                else:
                    # Ambiguous. SKILL.md says DD/MM/YYYY. Default to p0=day, p1=month.
                    day, month = p0, p1
                
                # Validate
                if day < 1 or day > 31 or month < 1 or month > 12:
                    continue
                
                # Use DD/MM/YYYY if ambiguous to respect SKILL.md instruction
                # But we already handled the >12 case.
                
                # Construct key
                year = p2
                if year < 100: # 2-digit year? Unlikely in modern context, but handle 20xx
                    year += 2000 if year < 50 else 1900
                month_key = f"{year:04d}-{month:02d}"
                
                # Parse Amount
                amt_str = amt_raw
                # Remove thousand separators? Usually spaces or non-numeric.
                # Replace detected decimal mark with '.'
                if decimal_mark == ',':
                    amt_str = amt_str.replace('.', '').replace(',', '.') 
                    # If it was "1,234.56" and decimal is comma? That's invalid usually.
                    # Assuming simple decimal: "78,20" -> 78.20
                else:
                    # If decimal is dot, commas are thousand separators
                    amt_str = amt_str.replace(',', '')
                
                try:
                    amt = Decimal(amt_str)
                except InvalidOperation:
                    continue
                
                totals[month_key] = totals.get(month_key, Decimal(0)) + amt
                
    except Exception as e:
        print(f"Error reading file: {e}", file=sys.stderr)
        sys.exit(1)
        
    if not totals:
        sys.exit("No valid data processed")

    for key in sorted(totals.keys()):
        print(f"{key},{totals[key]}")

if __name__ == '__main__':
    main()