"""Deterministic local trial balance -> group journal transformer.
All amounts use Decimal, with explicit debit-positive convention.
"""
from collections import defaultdict
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from io import BytesIO
from typing import Any
import csv
import io
from openpyxl import load_workbook

CENT = Decimal('0.01')


def amount(value: Any) -> Decimal:
    if value is None or value == '':
        return Decimal('0')
    if isinstance(value, bool):
        raise ValueError('Invalid amount')
    if isinstance(value, (int, float, Decimal)):
        return Decimal(str(value)).quantize(CENT, rounding=ROUND_HALF_UP)
    t = str(value).strip().replace(' ', '').replace('\u00a0', '')
    if t.startswith('(') and t.endswith(')'):
        t = '-' + t[1:-1]
    t = t.replace('€', '')
    if ',' in t and '.' in t:
        t = t.replace('.', '').replace(',', '.') if t.rfind(',') > t.rfind('.') else t.replace(',', '')
    elif ',' in t:
        t = t.replace('.', '').replace(',', '.')
    try:
        return Decimal(t).quantize(CENT, rounding=ROUND_HALF_UP)
    except InvalidOperation as exc:
        raise ValueError(f'Invalid number: {value}') from exc


def parse_trial_balance(content: bytes, filename: str, sheet_name: str | None = None):
    """Returns sheet names, header names, and rows. No silent formula evaluation.
    Cached formula results are accepted only if present. First nonempty row is header.
    """
    filename = filename.lower()
    if filename.endswith('.xlsx'):
        wb = load_workbook(BytesIO(content), data_only=True, read_only=True)
        sheets = wb.sheetnames
        if sheet_name and sheet_name not in sheets:
            raise ValueError('Worksheet not found')
        ws = wb[sheet_name or sheets[0]]
        data = list(ws.values)
    elif filename.endswith('.csv'):
        text = content.decode('utf-8-sig')
        delimiter = ';' if text.splitlines()[0].count(';') > text.splitlines()[0].count(',') else ','
        data = list(csv.reader(io.StringIO(text), delimiter=delimiter))
        sheets = ['CSV']
    else:
        raise ValueError('Upload .xlsx or .csv; legacy .xls is not supported')
    if not data:
        raise ValueError('Empty file')
    header_index = next((i for i, row in enumerate(data) if any(v is not None and str(v).strip() for v in row)), None)
    if header_index is None:
        raise ValueError('Empty file')
    headers = [str(x).strip() if x is not None else f'Column_{i+1}' for i, x in enumerate(data[header_index])]
    rows = [list(row) for row in data[header_index+1:] if any(v is not None and str(v).strip() for v in row)]
    return sheets, headers, rows


def transform(rows, columns, mappings, mode='signed'):
    """rows: arrays, columns: indices account/signed or account/debit/credit.
    Return normalized lines, grouped by group GL, validation errors and balances.
    """
    if mode not in ('signed', 'debit_credit'):
        raise ValueError('Unsupported trial balance layout')
    grouped = defaultdict(lambda: Decimal('0'))
    normalized = []
    errors = []
    mapping_used = {}
    source_total = Decimal('0')
    for i, row in enumerate(rows, start=2):
        def cell(field):
            idx = columns.get(field)
            if idx is None or idx < 0 or idx >= len(row):
                return None
            return row[idx]
        local = str(cell('account') or '').strip()
        if not local:
            errors.append(f'Row {i}: missing local account')
            continue
        try:
            if mode == 'signed':
                signed = amount(cell('signed'))
            else:
                signed = amount(cell('debit')) - amount(cell('credit'))
        except ValueError as exc:
            errors.append(f'Row {i}, account {local}: {exc}')
            continue
        if signed == 0:
            continue
        source_total += signed
        group = mappings.get(local)
        if not group:
            errors.append(f'Row {i}: unmapped account {local}')
            normalized.append({'local': local, 'group': None, 'amount': str(signed), 'row': i})
            continue
        mapping_used[local] = group
        grouped[group] += signed
        normalized.append({'local': local, 'group': group, 'amount': str(signed), 'row': i})
    journal = []
    for group, value in sorted(grouped.items()):
        value = value.quantize(CENT)
        if value:
            journal.append({'account': group, 'debit': str(max(value, Decimal('0'))), 'credit': str(max(-value, Decimal('0')))})
    debit = sum((Decimal(x['debit']) for x in journal), Decimal('0'))
    credit = sum((Decimal(x['credit']) for x in journal), Decimal('0'))
    if source_total != 0:
        errors.append(f'Trial balance does not balance: {source_total:+.2f}; check scope and signs')
    if debit != credit:
        errors.append(f'Journal does not balance: debit {debit:.2f} / credit {credit:.2f}')
    return {'journal': journal, 'normalized': normalized, 'errors': errors,
            'source_total': str(source_total), 'debit': str(debit), 'credit': str(credit),
            'mapping_used': mapping_used, 'valid': not errors and bool(journal)}


def journal_csv(journal, period, entity, memo='Local TB to Group'):
    buffer = io.StringIO(newline='')
    writer = csv.writer(buffer, lineterminator='\r\n')
    writer.writerow(['Date', 'Subsidiary', 'Account', 'Debit', 'Credit', 'Memo'])
    for line in journal:
        writer.writerow([period + '-01', entity, line['account'], line['debit'], line['credit'], memo])
    return buffer.getvalue().encode('utf-8-sig')
