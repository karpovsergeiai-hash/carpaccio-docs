"""Exercise the actual packaged Qt worker against a private temporary directory."""
import csv
from pathlib import Path
from tempfile import TemporaryDirectory
from PyQt6.QtCore import QEventLoop, QTimer, QSettings, Qt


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
        with (w.dest/'table.csv').open(encoding='utf-8-sig', newline='') as fp:
            if list(csv.reader(fp))[1:] != [['01'],['02']]:
                raise RuntimeError('Invalid XML records')
        w.close()
