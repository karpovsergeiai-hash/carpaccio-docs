import ctypes
import os
import sys
from concurrent.futures import CancelledError
from pathlib import Path
from PyQt6.QtCore import Qt, QThread, pyqtSignal, QSize, QStandardPaths, QSettings, QUrl
from PyQt6.QtGui import QIcon, QPixmap, QPainter, QDesktopServices, QPalette, QColor
from PyQt6.QtSvg import QSvgRenderer
from PyQt6.QtWidgets import (QApplication, QWidget, QLabel, QPushButton, QFrame, QVBoxLayout,
    QHBoxLayout, QStackedWidget, QListWidget, QListWidgetItem, QCheckBox, QFileDialog,
    QProgressBar, QMessageBox, QAbstractItemView)
from convert import convert, SUPPORTED, TABLES, FOLDER

ASSETS = Path(__file__).parent / 'assets'
GOLD, MUTED = '#ebc788', '#abaeb8'
GLYPHS = {
    'upload':'M12 16V3m-6 6 6-6 6 6M3 15v4a2 2 0 0 0 2 2h14a2 2 0 0 0 2-2v-4',
    'lock':'M6 10h12q2 0 2 2v7q0 2-2 2H6q-2 0-2-2v-7q0-2 2-2M7 10V7a5 5 0 0 1 10 0v3M12 14v3',
    'plus':'M5 12h14M12 5v14',
    'folder':'M2 7V5q0-2 2-2h5l3 3h8q2 0 2 2v10q0 2-2 2H4q-2 0-2-2V7Zm0 2h20',
    'arrow':'M3 12h17M14 5l7 7-7 7',
    'cross':'M6 6l12 12M6 18 18 6',
    'external':'M14 4h6v6M20 4l-10 10M10 5H5q-1 0-1 1v13q0 1 1 1h13q1 0 1-1v-5',
}

def icon(key, color=GOLD, size=18):
    svg = f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24"><path d="{GLYPHS[key]}" stroke="{color}" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round" fill="none"/></svg>'
    pix = QPixmap(size*2, size*2)
    pix.fill(Qt.GlobalColor.transparent)
    paint = QPainter(pix)
    QSvgRenderer(svg.encode()).render(paint)
    paint.end()
    pix.setDevicePixelRatio(2)
    return QIcon(pix)

def label(text='', name=''):
    w = QLabel(text)
    w.setTextFormat(Qt.TextFormat.PlainText)
    w.setObjectName(name)
    return w

def symbol(name, size, color=GOLD):
    w = label()
    w.setPixmap(icon(name, color, size).pixmap(QSize(size, size), 2))
    return w

def button(text, callback, style='', glyph='', color=GOLD):
    w = QPushButton(text)
    w.setCursor(Qt.CursorShape.PointingHandCursor)
    w.setObjectName(style)
    if glyph:
        w.setIcon(icon(glyph, color))
        w.setIconSize(QSize(17,17))
    if callback:
        w.clicked.connect(callback)
    return w

def layout(horizontal=False, gap=8, parent=None, pad=0):
    box = QHBoxLayout(parent) if horizontal else QVBoxLayout(parent)
    box.setContentsMargins(pad,pad,pad,pad)
    box.setSpacing(gap)
    return box

STYLE = """
QWidget {color:#f3f1ec;font:14px 'Segoe UI';}
QWidget#root {background:#111216;}
QLabel#title {font-size:25px;font-weight:700;}
QLabel#lead {font-size:19px;font-weight:600;}
QLabel#muted {color:#abaeb8;font-size:13px;}
QLabel#medium {font-weight:600;}
QLabel#filetype {color:#ebc788;background:#332c24;border-radius:7px;font-size:11px;font-weight:700;}
QFrame#card,QWidget#queue {background:#1b1c22;border-radius:14px;border:1px solid #30313b;}
QFrame#drop {background:#191a20;border:2px dashed #464650;border-radius:16px;}
QFrame#drop[hover="true"] {background:#27231e;border-color:#e4bf80;}
QPushButton {background:#2b2d35;border:1px solid #40424b;border-radius:8px;padding:8px 14px;font-weight:600;}
QPushButton:hover {background:#383a44;border-color:#64626a;}
QPushButton:pressed {background:#444551;}
QPushButton:focus {border-color:#e7c68c;}
QPushButton#flat {background:transparent;color:#cdcdd4;border:1px solid transparent;padding:6px 9px;}
QPushButton#flat:hover {background:#33343b;color:white;}
QPushButton#gold {background:#e8c486;color:#1c1914;font-size:15px;padding:11px 22px;border:0;border-radius:10px;}
QPushButton#gold:hover {background:#f8d99e;}
QPushButton#gold:disabled {background:#36363b;color:#9999a4;}
QPushButton:disabled {color:#797982;}
QListWidget {background:transparent;border:0;outline:0;}
QListWidget::item {border-top:1px solid #30313a;}
QListWidget::item:hover {background:#23242b;}
QCheckBox {spacing:9px;color:#dcdae1;}
QCheckBox::indicator {width:17px;height:17px;}
QProgressBar {background:#282931;border:0;border-radius:3px;}
QProgressBar::chunk {background:#e8c486;border-radius:3px;}
QToolTip {color:white;background:#2c2d36;border:1px solid #50525b;padding:5px;}
QScrollBar:vertical {background:#1b1c22;width:10px;}
QScrollBar::handle:vertical {background:#565866;border-radius:5px;min-height:26px;}
QScrollBar::add-line:vertical,QScrollBar::sub-line:vertical {height:0;}
"""

class Worker(QThread):
    started_file = pyqtSignal(int)
    page_progress = pyqtSignal(int, int, int, bool)
    completed = pyqtSignal(int, object, str)

    def __init__(self, files, dest, compact):
        super().__init__()
        self.files, self.dest, self.compact = files, dest, compact

    def run(self):
        for i, path in enumerate(self.files):
            if self.isInterruptionRequested():
                break
            self.started_file.emit(i)
            try:
                result = convert(path, self.dest, self.compact,
                                 progress=lambda n, total, ocr: self.page_progress.emit(i, n, total, ocr),
                                 cancelled=self.isInterruptionRequested)
            except CancelledError:
                break
            except Exception as exc:
                self.completed.emit(i, None, str(exc) or type(exc).__name__)
            else:
                self.completed.emit(i, result, '')


class FileRow(QWidget):
    def __init__(self, path, remove):
        super().__init__()
        self.path, self.result = path, None
        row = layout(True, 12, self)
        row.setContentsMargins(8,5,4,5)
        tag = label(path.suffix.upper()[1:6] or '?', 'filetype')
        tag.setFixedSize(51,36)
        tag.setAlignment(Qt.AlignmentFlag.AlignCenter)
        row.addWidget(tag)
        col = layout(gap=1)
        self.title = label('', 'medium')
        self.subtitle = label('', 'muted')
        col.addWidget(self.title)
        col.addWidget(self.subtitle)
        row.addLayout(col, 1)
        self.status = label()
        row.addWidget(self.status)
        self.remove = button('', remove, 'flat', 'cross', MUTED)
        self.remove.setToolTip('Убрать из списка')
        row.addWidget(self.remove)
        self.detail = str(path.parent)
        self.setToolTip(str(path))

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.fit_text()

    def fit_text(self):
        for lab, string in [(self.title, self.path.name), (self.subtitle, self.detail)]:
            lab.setMinimumWidth(0)
            lab.setText(lab.fontMetrics().elidedText(string, Qt.TextElideMode.ElideMiddle,
                                                     max(60,self.width()-255)))
    def show_status(self, state, detail='', color=MUTED):
        self.status.setText(state)
        self.status.setStyleSheet('color:'+color)
        self.detail = detail or str(self.path.parent)
        self.setToolTip(str(self.path)+'\n'+self.detail)
        self.fit_text()


class Window(QWidget):
    def __init__(self, settings=None):
        super().__init__()
        self.setWindowTitle('Carpaccio Docs')
        self.setObjectName('root')
        self.setAcceptDrops(True)
        self.resize(790, 585)
        self.setMinimumSize(680, 535)
        self.settings = settings or QSettings('Carpaccio', 'Docs')
        self.default = Path(QStandardPaths.writableLocation(QStandardPaths.StandardLocation.DesktopLocation)) / FOLDER
        self.dest = Path(self.settings.value('destination', str(self.default)))
        self.rows = []
        self.worker = None
        self.busy = False
        main = layout(gap=16, parent=self, pad=24)
        head = layout(True, 12)
        logo = label()
        logo.setPixmap(QApplication.windowIcon().pixmap(QSize(50,50), 2))
        head.addWidget(logo)
        brand = layout(gap=1)
        brand.addWidget(label('Carpaccio Docs','title'))
        brand.addWidget(label('Подготовка документов для нейросетей','muted'))
        head.addLayout(brand,1)
        head.addWidget(symbol('lock',16,MUTED))
        head.addWidget(label('Локально на ПК','muted'))
        main.addLayout(head)
        self.pages = QStackedWidget()
        main.addWidget(self.pages,1)
        self.drop = QFrame()
        self.drop.setObjectName('drop')
        self.pages.addWidget(self.drop)
        empty = layout(gap=8, parent=self.drop)
        empty.addStretch()
        for w in [symbol('upload',36),label('Перетащите файлы сюда','lead'),
                  label('PDF, Word, Excel, XML, CSV, TXT, HTML, JSON, Markdown, Python и JS','muted')]:
            empty.addWidget(w,0,Qt.AlignmentFlag.AlignHCenter)
        empty.addSpacing(8)
        empty.addWidget(button(' Выбрать файлы',self.choose,'','plus'),0,Qt.AlignmentFlag.AlignHCenter)
        empty.addStretch()
        queue = QWidget()
        queue.setObjectName('queue')
        self.pages.addWidget(queue)
        body = layout(gap=4,parent=queue,pad=10)
        bar = layout(True)
        bar.addSpacing(8)
        self.count = label('','medium')
        bar.addWidget(self.count,1)
        self.clear = button('Очистить',self.clear_files,'flat')
        self.add = button(' Добавить',self.choose,'flat','plus')
        bar.addWidget(self.clear)
        bar.addWidget(self.add)
        body.addLayout(bar)
        self.list = QListWidget()
        self.list.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        self.list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.list.itemDoubleClicked.connect(self.reveal)
        body.addWidget(self.list)
        settings_box = QFrame()
        settings_box.setObjectName('card')
        opts = layout(gap=12,parent=settings_box,pad=16)
        main.addWidget(settings_box)
        line = layout(True)
        self.compact = QCheckBox('Сжать пустые строки в тексте')
        self.compact.setChecked(self.settings.value('compact',False,type=bool))
        self.compact.setCursor(Qt.CursorShape.PointingHandCursor)
        line.addWidget(self.compact)
        line.addStretch()
        line.addWidget(label('Таблицы → CSV     Документы → TXT','muted'))
        opts.addLayout(line)
        sep = QFrame()
        sep.setFixedHeight(1)
        sep.setStyleSheet('background:#32333a')
        opts.addWidget(sep)
        line = layout(True,10)
        line.addWidget(symbol('folder',22))
        dest_col = layout(gap=2)
        dest_col.addWidget(label('Папка результатов','muted'))
        self.location = label('','medium')
        self.location.setMinimumWidth(0)
        dest_col.addWidget(self.location)
        line.addLayout(dest_col,1)
        self.browse = button('Изменить',self.change,'flat')
        self.open = button(' Открыть',self.open_dest,'','external')
        line.addWidget(self.browse)
        line.addWidget(self.open)
        opts.addLayout(line)
        self.progress = QProgressBar()
        self.progress.setFixedHeight(5)
        self.progress.setTextVisible(False)
        self.progress.hide()
        main.addWidget(self.progress)
        foot = layout(True,10)
        self.info = label('','muted')
        self.info.setMinimumWidth(0)
        foot.addWidget(self.info,1)
        self.stop = button('Остановить',self.cancel,'flat')
        self.stop.hide()
        foot.addWidget(self.stop)
        self.start = button('Конвертировать',self.run_batch,'gold')
        self.start.setMinimumWidth(190)
        foot.addWidget(self.start)
        main.addLayout(foot)
        self.refresh()
        self.update_location()

    def update_location(self):
        self.location.setText(self.location.fontMetrics().elidedText(
            str(self.dest), Qt.TextElideMode.ElideMiddle,max(230,self.width()-382)))
        self.location.setToolTip(str(self.dest))

    def resizeEvent(self,event):
        super().resizeEvent(event)
        self.update_location()

    def refresh(self):
        self.pages.setCurrentIndex(int(bool(self.rows)))
        self.start.setEnabled(bool(self.rows) and not self.busy)
        self.count.setText(f'Файлы · {len(self.rows)}')
        for row in self.rows:
            if row.result:
                continue
            ext = row.path.suffix.lower()
            target = 'Авто' if ext=='.xml' else 'CSV' if ext in TABLES else 'TXT'
            row.show_status('→  '+target if ext in SUPPORTED else 'Не поддерживается')
        self.info.setText('При совпадении имён создаётся новая копия.')

    def choose(self):
        glob = ' '.join('*'+e for e in sorted(SUPPORTED))
        files, _ = QFileDialog.getOpenFileNames(self,'Добавить файлы','',
            f'Поддерживаемые файлы ({glob});;Все файлы (*)')
        self.add_files(files)

    def add_files(self,files):
        if self.busy:
            return
        seen = {r.path for r in self.rows}
        skipped = 0
        for f in files:
            path = Path(f).absolute()
            if path in seen or not path.is_file():
                skipped += 1
                continue
            seen.add(path)
            item = QListWidgetItem()
            item.setSizeHint(QSize(0,63))
            self.list.addItem(item)
            row = FileRow(path,lambda _,i=item:self.remove_item(i))
            self.list.setItemWidget(item,row)
            self.rows.append(row)
        self.refresh()
        if skipped:
            self.info.setText(f'Пропущено папок, повторов или недоступных файлов: {skipped}.')

    def remove_item(self,item):
        index = self.list.row(item)
        self.list.takeItem(index)
        self.rows.pop(index)
        self.refresh()

    def clear_files(self):
        self.list.clear()
        self.rows.clear()
        self.refresh()

    def set_hover(self,hover):
        self.drop.setProperty('hover',hover)
        self.drop.style().polish(self.drop)

    def dragEnterEvent(self,event):
        if not self.busy and any(u.isLocalFile() for u in event.mimeData().urls()):
            event.acceptProposedAction()
            self.set_hover(True)

    def dragLeaveEvent(self,event):
        self.set_hover(False)

    def dropEvent(self,event):
        self.set_hover(False)
        self.add_files(u.toLocalFile() for u in event.mimeData().urls() if u.isLocalFile())
        event.acceptProposedAction()

    def change(self):
        directory = QFileDialog.getExistingDirectory(self,'Папка результатов',str(self.dest))
        if directory:
            self.dest = Path(directory)
            self.settings.setValue('destination',str(self.dest))
            self.update_location()

    def open_dest(self):
        try:
            self.dest.mkdir(parents=True,exist_ok=True)
            if not QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.dest))):
                raise OSError('Не удалось открыть выбранную папку.')
        except OSError as e:
            QMessageBox.warning(self,'Папка результатов',str(e))

    def reveal(self,item):
        row = self.rows[self.list.row(item)]
        QMessageBox.information(self,row.path.name,str(row.path)+'\n\n'+row.detail)

    def set_busy(self, busy):
        self.busy = busy
        for w in [self.start,self.clear,self.add,self.browse,self.compact,
                  *(r.remove for r in self.rows)]:
            w.setEnabled(not busy)
        self.stop.setVisible(busy)
        self.stop.setEnabled(busy)
        self.progress.setVisible(busy)

    def run_batch(self):
        if not self.rows or self.busy:
            return
        self.set_busy(True)
        self.settings.setValue('compact',self.compact.isChecked())
        self.progress.setRange(0,1000*len(self.rows))
        self.progress.setValue(0)
        self.success = self.errors = self.warn = 0
        for row in self.rows:
            row.result = None
            row.show_status('В очереди')
        self.worker = Worker([r.path for r in self.rows],self.dest,
                             self.compact.isChecked())
        self.worker.started_file.connect(self.processing)
        self.worker.page_progress.connect(self.page_progress)
        self.worker.completed.connect(self.completed)
        self.worker.finished.connect(self.finished)
        self.worker.start()

    def processing(self,i):
        self.list.scrollToItem(self.list.item(i))
        self.rows[i].show_status('Обработка…',color=GOLD)
        self.info.setText(f'Обработка файла {i+1} из {len(self.rows)}')

    def page_progress(self,i,n,total,ocr):
        if not self.stop.isEnabled():
            return
        label = 'Распознавание' if ocr else 'Чтение PDF'
        self.rows[i].show_status('OCR…' if ocr else 'Чтение…',color=GOLD)
        self.info.setText(f'{label} · стр. {n} из {total}')
        self.progress.setValue(i*1000 + (n-1)*1000//total)

    def completed(self,i,result,error):
        row = self.rows[i]
        self.progress.setValue((i+1)*1000)
        if error:
            self.errors += 1
            row.show_status('Ошибка',error,'#ff9991')
            return
        self.success += 1
        row.result = result
        files = ', '.join(p.name for p in result.paths)
        if result.ocr_pages:
            files += f'   ·   OCR: {result.ocr_pages} стр.'
        if result.warnings:
            self.warn += 1
            row.show_status('Проверьте',' '.join(result.warnings)+'  '+files,GOLD)
        else:
            row.show_status('Готово',files,'#87d5b8')
        row.setToolTip('\n'.join([*(str(p) for p in result.paths),*result.warnings]))

    def cancel(self):
        self.worker.requestInterruption()
        self.stop.setEnabled(False)
        self.info.setText('Завершаю текущую операцию…')

    def finished(self):
        n = self.success + self.errors
        for row in self.rows[n:]:
            row.show_status('Отменено')
        self.set_busy(False)
        summary = [f'Готово: {self.success} из {len(self.rows)}']
        if self.warn:
            summary.append(f'Проверить: {self.warn}')
        if self.errors:
            summary.append(f'Ошибок: {self.errors}')
        if n < len(self.rows):
            summary.append(f'Отменено: {len(self.rows)-n}')
        self.info.setText('   ·   '.join(summary))
        self.worker.deleteLater()
        self.worker = None

    def closeEvent(self,event):
        if self.busy:
            self.cancel()
            event.ignore()
        else:
            super().closeEvent(event)


def application():
    if os.name == 'nt':
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID('Carpaccio.Docs')
    app = QApplication(sys.argv[:1])
    app.setApplicationName('Carpaccio Docs')
    app.setStyle('Fusion')
    app.setWindowIcon(QIcon(str(ASSETS/'docs.png')))
    palette = app.palette()
    for role, color in [('Window','#191a20'),('Base','#111216'),('Text','#eeeff1'),
                        ('WindowText','#eeeff1'),('Button','#2b2d35'),('ButtonText','#eeeff1'),
                        ('Highlight','#b5915e')]:
        palette.setColor(getattr(QPalette.ColorRole,role),QColor(color))
    app.setPalette(palette)
    app.setStyleSheet(STYLE if sys.platform != 'darwin' else STYLE.replace("'Segoe UI'", "'Helvetica Neue'"))
    return app


if __name__ == '__main__':
    inputs = [Path(arg).absolute() for arg in sys.argv[1:]]
    # Tesseract on Windows opens model paths through narrow-character APIs.
    # Set the base once, before creating Qt or workers, for non-ASCII installs.
    base = Path(__file__).resolve().parent
    if os.name == 'nt' and not str(base).isascii():
        os.chdir(base)
    app = application()
    if sys.argv[1:] == ['--self-test']:
        from smoke import check
        check(app, Window)
        sys.exit(0)
    window = Window()
    if inputs:
        window.add_files(inputs)
    window.show()
    sys.exit(app.exec())
