"""Exercise the actual packaged Qt worker against a private temporary directory."""
import csv
from pathlib import Path
from tempfile import TemporaryDirectory
from PyQt6.QtCore import QEventLoop, QTimer, QSettings, Qt


def scan_image():
    """Render a bilingual page, keeping only pixels for the OCR fixture."""
    import pymupdf
    with pymupdf.open() as paper:
        page = paper.new_page(width=460,height=200)
        page.insert_font(fontname='cyr',fontbuffer=pymupdf.Font('helv').buffer)
        page.insert_text((35,60),'Проверка документов',fontsize=24,fontname='cyr')
        page.insert_text((35,100),'Invoice number 12345',fontsize=21,fontname='cour')
        return page.get_pixmap(dpi=240)


def check(app, window_type):
    from docx import Document
    from openpyxl import Workbook
    import pymupdf
    import xlrd

    with TemporaryDirectory() as tmp:
        folder = Path(tmp)
        settings = QSettings(str(folder/'prefs.ini'), QSettings.Format.IniFormat)
        w = window_type(settings)
        w.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
        w.show()
        app.processEvents()
        if app.windowIcon().pixmap(32,32).isNull():
            raise RuntimeError('No application icon')
        (folder/'table.xml').write_text('<list><row id="01"/><row id="02"/></list>', encoding='utf8')
        (folder/'letter.xml').write_text('<letter><p>Тест</p><p>OK</p></letter>',encoding='utf8')
        doc = Document()
        doc.add_paragraph('Test')
        doc.save(folder/'test.docx')
        wb = Workbook()
        wb.active.append(['001','NA'])
        wb.save(folder/'book.xlsx')
        with pymupdf.open() as pdf:
            pdf.new_page().insert_text((72,72),'Example PDF')
            scan = pdf.new_page(width=460,height=200)
            scan.insert_image(scan.rect, pixmap=scan_image())
            if scan.get_text().strip():
                raise RuntimeError('Test scan contains digital text')
            pdf.save(folder/'example.pdf')
        w.dest = folder/'out'
        w.add_files(folder/f for f in ['table.xml','letter.xml','test.docx','book.xlsx','example.pdf'])
        loop = QEventLoop()
        w.run_batch()
        w.worker.finished.connect(loop.quit)
        QTimer.singleShot(30000,loop.quit)
        loop.exec()
        app.processEvents()
        if w.busy or w.success != 5 or w.errors or w.warn:
            raise RuntimeError([r.detail for r in w.rows])
        if {p.name for p in w.dest.iterdir()} != {'table.csv','letter.txt','test.txt','book.csv','example.txt'}:
            raise RuntimeError('Unexpected output files')
        if (w.dest/'letter.txt').read_text(encoding='utf8') != 'Тест\nOK':
            raise RuntimeError('Invalid XML document output')
        text = (w.dest/'example.txt').read_text(encoding='utf8')
        if w.rows[-1].result.ocr_pages != 1 or not all(
                v in text for v in ['Example PDF', 'Проверка документов', 'Invoice number 12345']):
            raise RuntimeError(f'Packaged OCR failed: {text!r}')
        with (w.dest/'table.csv').open(encoding='utf-8-sig', newline='') as fp:
            if list(csv.reader(fp))[1:] != [['01'],['02']]:
                raise RuntimeError('Invalid XML records')
        w.close()
