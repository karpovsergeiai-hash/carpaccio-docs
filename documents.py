"""Text and XML readers for Carpaccio Docs."""
import csv
import json
import re
from collections import Counter
from lxml import etree, html


def decode(raw):
    if raw.startswith((b'\xff\xfe\0\0', b'\0\0\xfe\xff')):
        return raw.decode('utf-32')
    if raw.startswith((b'\xff\xfe', b'\xfe\xff')):
        return raw.decode('utf-16')
    try:
        text = raw.decode('utf-8-sig')
    except UnicodeDecodeError:
        text = raw.decode('cp1251')
    if '\0' in text:
        raise ValueError("Проверьте кодировку файла. Для UTF-16 нужен маркер BOM.")
    return text


def compact_lines(text):
    return re.sub(r'(?m)(?:^[ \t]*\n){2,}', '\n', text)


def html_text(raw):
    # Decode explicitly so an absent charset never implies ISO-8859-1.
    doc = html.fromstring(decode(raw), parser=html.HTMLParser(no_network=True))
    for node in doc.xpath('//head|//script|//style|//template|//noscript'):
        node.drop_tree()
    for node in doc.iter():
        if node.tag in ('br', 'p', 'div', 'section', 'li', 'tr', 'article',
                        'h1', 'h2', 'h3', 'h4', 'h5', 'h6', 'header', 'footer'):
            if node.tag != 'br':
                node.text = '\n' + (node.text or '')
            node.tail = '\n' + (node.tail or '')
        elif node.tag in ('th', 'td'):
            node.tail = '\t' + (node.tail or '')
    return doc.text_content().strip()


def word_text(path):
    from docx import Document
    from docx.table import Table

    def blocks(doc):
        for part in doc.iter_inner_content():
            if isinstance(part, Table):
                for row in part.rows:
                    yield ' | '.join('\n'.join(blocks(cell)) for cell in row.cells)
            else:
                yield part.text
    return '\n'.join(blocks(Document(path)))


def extract_text(path, compact, warnings):
    ext = path.suffix.lower()
    if ext == '.docx':
        text = word_text(path)
    elif ext == '.pdf':
        import pymupdf
        with pymupdf.open(path) as doc:
            if doc.needs_pass:
                raise ValueError('PDF защищён паролем. Сначала снимите защиту.')
            pages = [page.get_text(sort=True) for page in doc]
            empty = sum(not p.strip() for p in pages)
            if empty == len(pages):
                raise ValueError('В PDF нет текста. Для сканов требуется распознавание (OCR).')
            if empty:
                warnings.append(f'Страниц без текста: {empty}. Сканы не распознаны.')
            text = '\n\n'.join(pages)
    elif ext in ('.html', '.htm'):
        text = html_text(path.read_bytes())
    else:
        text = decode(path.read_bytes())
        if ext == '.json':
            # Validate but keep duplicate keys, numeric precision and leading indentation.
            json.loads(text)
    if not text.strip():
        raise ValueError('Не найден текст для экспорта.')
    text = text.replace('\r\n', '\n').replace('\r', '\n')
    return compact_lines(text) if compact else text


def xml_table(root, csv_path, warnings):
    """Expand a homogeneous record list. Keep metadata and index repeated siblings."""
    uris = {}
    def qname(name):
        if not name.startswith('{'):
            return name
        uri, key = name[1:].split('}', 1)
        if uri not in uris:
            uris[uri] = f'ns{len(uris)+1}'
        return uris[uri] + ':' + key

    def children(node):
        return [child for child in node if isinstance(child.tag, str)]

    def fields(node, key, ignore=None):
        for attribute, value in node.attrib.items():
            yield key + '/@' + qname(attribute), value
        kids = children(node)
        if (not kids and not node.attrib) or (node.text and node.text.strip()):
            yield key + ('/#text' if kids else ''), node.text or ''
        counts = Counter(k.tag for k in kids)
        index = Counter()
        for child in kids:
            if child.tag == ignore:
                continue
            index[child.tag] += 1
            suffix = f'[{index[child.tag]}]' if counts[child.tag] > 1 else ''
            name = key + '/' + qname(child.tag) + suffix
            yield from fields(child, name)
            if child.tail and child.tail.strip():
                yield name + '/#tail', child.tail

    parent = root
    prefix = qname(root.tag)
    shared = {}
    while True:
        kids = children(parent)
        counts = Counter(k.tag for k in kids)
        groups = [tag for tag, n in counts.items() if n > 1]
        if len(groups) == 1 and not any(k.tail and k.tail.strip() for k in kids):
            tag = groups[0]
            shared.update(fields(parent, prefix, tag))
            records = [k for k in kids if k.tag == tag]
            prefix += '/' + qname(tag)
            break
        if len(kids) == 1 and not (kids[0].tail or '').strip():
            shared.update(fields(parent, prefix, kids[0].tag))
            parent = kids[0]
            prefix += '/' + qname(parent.tag)
            continue
        records = [parent]
        break

    def rows():
        for record in records:
            yield shared | dict(fields(record, prefix))
    keys = {}
    for row in rows():
        keys.update(dict.fromkeys(row))
        if len(keys) > 1024:
            break
    with csv_path.open('w', encoding='utf-8-sig', newline='') as stream:
        if len(keys) > 1024 or len(keys) * len(records) > 10_000_000:
            warnings.append('Для широкой таблицы использованы столбцы «запись, путь, значение».')
            writer = csv.writer(stream)
            writer.writerow(('record', 'path', 'value'))
            for i, row in enumerate(rows(), 1):
                writer.writerows((i, key, val) for key, val in row.items())
        else:
            writer = csv.DictWriter(stream, fieldnames=list(keys))
            writer.writeheader()
            writer.writerows(rows())


def is_table(root):
    """Match the record group that xml_table can expand without merging rows."""
    node = root
    while len(node):
        if (node.text or '').strip() or any((k.tail or '').strip() for k in node):
            return False
        counts = Counter(k.tag for k in node)
        groups = [tag for tag, n in counts.items() if n > 1]
        if len(groups) == 1:
            tag = groups[0]
            key = etree.QName(tag).localname.lower()
            if key in {'p', 'paragraph', 'para', 'section', 'div', 'line', 'абзац'}:
                return False
            records = [k for k in node if k.tag == tag]
            return (any(len(k) or k.attrib for k in records)
                    or key in {'row','record','item','entry','товар','запись','строка'})
        if len(node) != 1:
            return False
        node = node[0]
    return False


def xml_text(root):
    """Keep attributes, field names and mixed prose in reading order."""
    lines = []
    def visit(node, depth):
        tag = etree.QName(node).localname
        pad = '  ' * depth
        attrs = ', '.join(f'{etree.QName(k).localname}={v}' for k,v in node.attrib.items())
        if attrs:
            lines.append(f'{pad}{tag} ({attrs})')
        if not len(node) or (node.text or '').strip() or any((k.tail or '').strip() for k in node):
            text = ''.join(node.itertext()).strip()
            if text:
                plain = tag.lower() in {'p','paragraph','para','line','абзац'} or attrs
                lines.append(pad + ('' if plain else tag + ': ') + text)
            for child in node.iterdescendants():
                for key, val in child.attrib.items():
                    lines.append(f'{pad}  {etree.QName(child).localname}.{etree.QName(key).localname}: {val}')
        else:
            if node is not root and not attrs:
                lines.append(pad + tag)
            for child in node:
                visit(child, depth + int(bool(depth or attrs or node is not root)))
    visit(root, 0)
    if not lines:
        raise ValueError('В XML нет текста или значений.')
    return '\n'.join(lines)


def convert_xml(path, stage, warnings):
    parser = etree.XMLParser(resolve_entities=False, no_network=True,
                             load_dtd=False, remove_comments=False)
    try:
        with path.open('rb') as source:
            doc = etree.parse(source, parser)
    except etree.XMLSyntaxError as exc:
        line, column = exc.position
        raise ValueError(f'Некорректный XML. Строка {line}, столбец {column}. Проверьте теги и кодировку.') from exc
    if doc.docinfo.doctype:
        raise ValueError('XML с объявлением DTD не поддерживается.')
    etree.strip_tags(doc, etree.Comment, etree.ProcessingInstruction)
    root = doc.getroot()
    if is_table(root):
        xml_table(root, stage / 'file.csv', warnings)
    else:
        (stage / 'file.txt').write_text(xml_text(root), encoding='utf8')
