"""Conversion boundary. Publish complete files only, never replace existing paths."""
from dataclasses import dataclass
from itertools import count
from pathlib import Path
from tempfile import TemporaryDirectory
import os

from documents import extract_text, convert_xml
from tables import convert_table

TABLES = {'.xlsx', '.xls', '.csv'}
TEXT = {'.txt', '.docx', '.pdf', '.html', '.htm', '.json', '.js', '.py', '.md'}
SUPPORTED = TEXT | TABLES | {'.xml'}
FOLDER = 'Carpaccio Docs — Результаты'


@dataclass
class Result:
    paths: list[Path]
    warnings: list[str]
    ocr_pages: int = 0


def publish(stage, output, stem):
    parts = sorted(stage.glob('file*'))
    if not parts:
        raise ValueError('Нет данных для сохранения.')
    for index in count(1):
        base = stem if index == 1 else f'{stem} ({index})'
        paths = [output / (base + p.name[4:]) for p in parts]
        if any(os.path.lexists(p) for p in paths):
            continue
        created = []
        try:
            for src, dest in zip(parts, paths):
                if os.name == 'nt':
                    src.rename(dest)  # Windows refuses to replace an existing destination.
                else:
                    os.link(src, dest)
                created.append((src, dest))
            return paths
        except OSError as error:
            for src, dest in created:
                if os.name == 'nt':
                    dest.rename(src)
                else:
                    dest.unlink()
            if not isinstance(error, FileExistsError):
                raise


def convert(path, output, compact=False, *, progress=None, cancelled=None):
    path, output = Path(path), Path(output)
    ext = path.suffix.lower()
    if ext not in SUPPORTED:
        raise ValueError(f'Формат {ext or "без расширения"} не поддерживается.')
    if not path.is_file():
        raise ValueError('Исходный файл не найден.')
    output.mkdir(parents=True, exist_ok=True)
    warnings = []
    recognized = 0
    with TemporaryDirectory(dir=output, prefix='.carpaccio-') as tmp:
        stage = Path(tmp)
        if ext == '.xml':
            convert_xml(path, stage, warnings)
        elif ext in TABLES:
            convert_table(path, stage, warnings)
        else:
            text, recognized = extract_text(path, compact, warnings, progress, cancelled)
            (stage / 'file.txt').write_text(text, encoding='utf8')
        return Result(publish(stage, output, path.stem), warnings, recognized)
