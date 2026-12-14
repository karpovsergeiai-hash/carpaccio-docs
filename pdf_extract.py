"""Local Russian and English OCR for PDF pages, with no external process or network."""
from concurrent.futures import CancelledError
from pathlib import Path
from math import sqrt

import pymupdf
import os

TESSDATA = Path(__file__).resolve().parent / 'tessdata'
LANGUAGES = 'rus+eng'


def _scan_area(page, native):
    """Keep normal digital pages and already searchable scans on the fast path."""
    if not native.strip() or '\ufffd' in native:
        return True
    if sum(c.isalnum() for c in native) >= 100:
        return False
    # Some scanned PDFs have a digital page number, heading or stamp.
    bounds = page.rect * page.derotation_matrix
    area = sum((pymupdf.Rect(image['bbox']) & bounds).get_area()
               for image in page.get_image_info())
    if not bounds.get_area() or area < 0.35 * bounds.get_area():
        return False
    # A previous OCR pass often leaves a short invisible text layer.
    return not any(b[0] == 'ignore-text' for b in page.get_bboxlog())


def _recognize(page, native):
    for lang in LANGUAGES.split('+'):
        if not (TESSDATA / (lang + '.traineddata')).is_file():
            raise FileNotFoundError('Нет языковой модели OCR. Распакуйте приложение целиком.')
    # Limit large sheets to about 12 MP and cap either side to avoid huge pixmaps.
    w, h = page.rect.width, page.rect.height
    dpi = int(min(300, 72 * sqrt(12_000_000 / max(w*h, 1)), 72*12000 / max(w,h,1)))
    if dpi < 1:
        raise ValueError('Слишком большой размер страницы для OCR.')
    # Partial OCR removes the legible digital spans before rendering and restores
    # them in the text page, so a digital header is not transcribed twice.
    models = TESSDATA
    if os.name == 'nt' and not str(models).isascii() and models.parent == Path.cwd():
        models = Path(models.name)
    layer = page.get_textpage_ocr(language=LANGUAGES, dpi=dpi,
                                  tessdata=str(models), full=not native.strip())
    return page.get_text(textpage=layer, sort=True).strip()


def _numbers(numbers):
    return ', '.join(map(str,numbers[:12])) + ('…' if len(numbers) > 12 else '')


def read_pdf(path, warnings, progress=None, cancelled=None):
    pages, missing, failed = [], [], []
    recognized = 0
    last_error = None

    def check_cancel():
        if cancelled and cancelled():
            raise CancelledError()

    with pymupdf.open(path) as doc:
        if doc.needs_pass:
            raise ValueError('PDF защищён паролем. Сначала снимите защиту.')
        for number, page in enumerate(doc, 1):
            check_cancel()
            # Preserve replacement markers for broken fonts so OCR can repair them.
            flags = pymupdf.TEXTFLAGS_TEXT & ~pymupdf.TEXT_USE_CID_FOR_UNKNOWN_UNICODE
            native = page.get_text(sort=True, flags=flags)
            use_ocr = _scan_area(page, native)
            if progress:
                progress(number, len(doc), use_ocr)
            text = native
            if use_ocr:
                try:
                    candidate = _recognize(page, native)
                except Exception as exc:
                    failed.append(number)
                    last_error = exc
                else:
                    if candidate and candidate.split() != native.split():
                        text = candidate
                        recognized += 1
                    elif not candidate or '\ufffd' in native:
                        missing.append(number)
                check_cancel()
            pages.append(text)

    if not any(t.strip() for t in pages):
        if last_error:
            raise ValueError(f'Ошибка OCR на страницах {_numbers(failed)}. {last_error}') from last_error
        raise ValueError('OCR не нашёл текста в PDF. Проверьте качество и ориентацию скана.')
    if missing:
        warnings.append(f'Нет распознанного текста на страницах {_numbers(missing)}.')
    if failed:
        warnings.append(f'Сбой OCR на страницах {_numbers(failed)}. {last_error}')
    return '\n\n'.join(pages), recognized
