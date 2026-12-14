"""CSV and Excel import. No type inference for string identifiers."""
import csv
import io
import posixpath
import re
from collections import Counter, defaultdict
from datetime import datetime
from itertools import zip_longest
from zipfile import ZipFile
from defusedxml.ElementTree import fromstring
from openpyxl import load_workbook
from openpyxl.utils import get_column_letter, coordinate_to_tuple
from documents import decode

csv.field_size_limit(128 * 1024 * 1024)


def csv_rows(path):
    text = decode(path.read_bytes())
    match = re.match(r'^sep=(.)\r?\n', text, flags=re.I)
    if match:
        sep = match[1]
        text = text[match.end():]
    else:
        # Prefer the delimiter with a consistent width, even with decimal commas.
        def score(sep):
            reader = csv.reader(io.StringIO(text, newline=''), delimiter=sep)
            widths = Counter()
            for i, row in enumerate(reader):
                if i >= 60:
                    break
                if row:
                    widths[len(row)] += 1
            if not widths:
                return (0, 0)
            width, freq = widths.most_common(1)[0]
            return (freq if width > 1 else 0, width)
        sep = max(',;\t|', key=score)
    yield from csv.reader(io.StringIO(text, newline=''), delimiter=sep, strict=True)


def relation_map(book, source):
    directory, name = posixpath.split(source)
    rels = posixpath.join(directory, '_rels', name + '.rels')
    if rels not in book.NameToInfo:
        return {}
    targets = {}
    for rel in fromstring(book.read(rels)):
        if rel.get('TargetMode') == 'External':
            continue
        target = posixpath.normpath(posixpath.join(directory, rel.get('Target'))).lstrip('/')
        targets[rel.get('Id')] = (target, rel.get('Type', '').rsplit('/', 1)[-1].lower())
    return targets


def excel_notes(path):
    """Read both Excel notes and modern threaded comments without loading whole sheets."""
    notes = defaultdict(lambda: defaultdict(list))
    with ZipFile(path) as book:
        persons = {}
        for file in book.namelist():
            if file.startswith('xl/persons/') and file.endswith('.xml'):
                for p in fromstring(book.read(file)).findall('.//{*}person'):
                    persons[p.get('id')] = p.get('displayName', '')
        rels = relation_map(book, 'xl/workbook.xml')
        for sheet in fromstring(book.read('xl/workbook.xml')).findall('.//{*}sheet'):
            rid = next((v for k, v in sheet.attrib.items() if k.endswith('}id')), None)
            if rid not in rels:
                continue
            sheet_notes = notes[sheet.get('name')]
            parts = relation_map(book, rels[rid][0])
            for file, kind in sorted(parts.values(), key=lambda p: p[1] == 'comments'):
                if kind not in ('comments', 'threadedcomment', 'threadedcomments'):
                    continue
                tree = fromstring(book.read(file))
                authors = [a.text or '' for a in tree.findall('.//{*}author')]
                threaded = kind != 'comments'
                for item in tree.findall('.//{*}threadedComment' if threaded else './/{*}comment'):
                    cell = coordinate_to_tuple(item.get('ref'))
                    if threaded:
                        uid = item.get('personId', '')
                        author = persons.get(uid, uid)
                    elif cell in sheet_notes:
                        continue  # Excel's compatibility copy of a thread
                    else:
                        index = int(item.get('authorId', '0'))
                        author = authors[index] if index < len(authors) else ''
                    text = ''.join(''.join(n.itertext()) for n in item.findall('{*}text'))
                    sheet_notes[cell].append((author, text))
    return notes


def cell_text(value, number_format=''):
    if value is None:
        return ''
    if isinstance(value, datetime):
        return value.isoformat(sep=' ') if value.time() else value.date().isoformat()
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        if float(value).is_integer():
            value = int(value)
            if re.fullmatch('0{2,}', number_format or ''):
                return str(value).zfill(len(number_format))
    return str(value)


def xlsx_sheets(path, notes, warnings):
    notes.update(excel_notes(path))
    data = load_workbook(path, read_only=True, data_only=True, keep_links=False)
    formulas = None
    missing = 0

    def rows(sheet, source):
        nonlocal missing
        sheet.reset_dimensions()
        source.reset_dimensions()
        for values, original in zip_longest(sheet.rows, source.rows, fillvalue=()):
            row = []
            for cell, raw in zip_longest(values, original):
                value = getattr(cell, 'value', None)
                if value is None and getattr(raw, 'data_type', '') == 'f':
                    formula = getattr(raw.value, 'text', raw.value)
                    value = f'Формула: {formula}'
                    missing += 1
                row.append(cell_text(value, getattr(raw, 'number_format', '')))
            yield row

    try:
        formulas = load_workbook(path, read_only=True, data_only=False, keep_links=False)
        for sheet in data.worksheets:
            yield sheet.title, rows(sheet, formulas[sheet.title])
        if missing:
            warnings.append(f'Формул без сохранённого результата: {missing}. Записан текст формул.')
    finally:
        data.close()
        if formulas is not None:
            formulas.close()


def xls_sheets(path, notes, warnings):
    import xlrd
    book = xlrd.open_workbook(path, on_demand=True, formatting_info=True)
    def value(c):
        if c.ctype == xlrd.XL_CELL_DATE:
            return cell_text(xlrd.xldate_as_datetime(c.value, book.datemode))
        if c.ctype == xlrd.XL_CELL_BOOLEAN:
            return str(bool(c.value))
        if c.ctype == xlrd.XL_CELL_ERROR:
            return xlrd.error_text_from_code.get(c.value, '#ERROR')
        fmt = book.format_map.get(book.xf_list[c.xf_index].format_key)
        return cell_text(c.value, getattr(fmt, 'format_str', ''))

    try:
        for i in range(book.nsheets):
            sheet = book.sheet_by_index(i)
            for (r, c), note in sheet.cell_note_map.items():
                notes[sheet.name][r+1, c+1].append((note.author, note.text))
            yield sheet.name, ([value(cell) for cell in row] for row in sheet.get_rows())
            book.unload_sheet(i)
    finally:
        book.release_resources()


def convert_table(path, stage, warnings):
    main = stage / 'file.csv'
    if path.suffix.lower() == '.csv':
        with main.open('w', encoding='utf-8-sig', newline='') as stream:
            csv.writer(stream).writerows(csv_rows(path))
        if main.stat().st_size <= 3:
            raise ValueError('CSV пуст.')
        return

    notes = defaultdict(lambda: defaultdict(list))
    sheets = xlsx_sheets if path.suffix.lower() == '.xlsx' else xls_sheets
    material = []
    width = 0
    values = {}
    for index, (title, rows) in enumerate(sheets(path, notes, warnings)):
        spool = stage / f'{index}.tmp'
        material.append((title, spool))
        by_row = defaultdict(list)
        for r, c in notes[title]:
            by_row[r].append(c)
        with spool.open('w', encoding='utf8', newline='') as stream:
            writer = csv.writer(stream)
            blanks = 0
            for number, row in enumerate(rows, 1):
                while row and row[-1] == '':
                    row.pop()
                for col in by_row.get(number, ()):
                    if col <= len(row):
                        values[title, number, col] = row[col-1]
                if not row:
                    blanks += 1
                    continue
                for _ in range(blanks):
                    writer.writerow([])
                blanks = 0
                width = max(width, len(row))
                writer.writerow(row)

    if width:
        multi = len(material) > 1
        with main.open('w', encoding='utf-8-sig', newline='') as stream:
            writer = csv.writer(stream)
            if multi:
                writer.writerow(['sheet', *(get_column_letter(i+1) for i in range(width))])
            for title, spool in material:
                with spool.open(encoding='utf8', newline='') as src:
                    for row in csv.reader(src):
                        writer.writerow(([title] if multi else []) + row + ['']*(width-len(row)))
    elif not any(notes.values()):
        raise ValueError('В книге нет заполненных ячеек.')
    else:
        warnings.append('В книге есть только комментарии.')
    if any(notes.values()):
        with (stage / 'file_comments.csv').open('w', encoding='utf-8-sig', newline='') as stream:
            writer = csv.writer(stream)
            writer.writerow(('sheet', 'cell', 'row', 'column', 'value', 'author', 'comment'))
            for title, cells in notes.items():
                for (r, c), items in sorted(cells.items()):
                    letter = get_column_letter(c)
                    for author, note in items:
                        writer.writerow((title, letter+str(r), r, letter,
                                         values.get((title, r, c), ''), author, note))
