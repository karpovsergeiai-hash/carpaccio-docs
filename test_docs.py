import csv
import tempfile
import unittest
from pathlib import Path
from zipfile import ZipFile
from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import CancelledError
from unittest.mock import patch
from smoke import scan_image

import openpyxl
import pymupdf
from docx import Document
from convert import convert, SUPPORTED

import xlwt


def read(path):
    return path.read_text(encoding='utf-8-sig')


def rows(path):
    with path.open(encoding='utf-8-sig', newline='') as stream:
        return list(csv.reader(stream))


def examples(folder):
    folder.mkdir(exist_ok=True)
    for name,value in {
        'Выгрузка.xml':'<root><item code="01">Тест</item><item code="02">Два</item></root>',
        'Реестр.csv':'Код;Имя;Сумма\r\n0012;NA;123,45\r\n',
        'Список.txt':'Список задач', 'Данные.json':'{"a": 123456789012345678.01}',
        'Статья.html':'<p>Привет</p><script>hidden</script><p>Мир</p>',
        'Сайт.htm':'<p>Тест</p>', 'Код.py':'def data():\n    return 3',
        'Код2.js':'let num = 3;', 'Текст.md':'# Тест\n\n\n  Пример',
    }.items():
        (folder/name).write_bytes(value.encode('cp1251' if name.endswith('.csv') else 'utf8'))
    with pymupdf.open() as pdf:
        pdf.new_page().insert_text((72,72),'Example PDF')
        pdf.save(folder/'Документ.pdf')
    doc = Document()
    doc.add_paragraph('Начало')
    doc.add_table(rows=1,cols=1).cell(0,0).text='Середина'
    doc.add_paragraph('Конец')
    doc.save(folder/'Отчёт.docx')
    book = openpyxl.Workbook()
    s = book.active
    s.title = 'Январь'
    s.append(['Код', 'Имя'])
    s.append([12, 'NA'])
    s['A2'].number_format='0000'
    s['A2'].comment = openpyxl.comments.Comment('Проверить','Анна')
    book.save(folder/'Книга.xlsx')
    old = xlwt.Workbook()
    sh = old.add_sheet('Архив')
    sh.write(0,0,'Артикул')
    sh.write(1,0,'005')
    old.save(str(folder/'Архив.xls'))


class Regression(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.out = self.root/'Результаты'

    def file(self,name,txt,encoding='utf8'):
        f = self.root/name
        f.write_bytes(txt.encode(encoding))
        return f

    def test_formats(self):
        examples(self.root)
        inputs = list(self.root.iterdir())
        self.assertEqual({p.suffix for p in inputs},SUPPORTED)
        for f in inputs:
            with self.subTest(f=f):
                self.assertFalse(convert(f,self.out).warnings)
        self.assertEqual(read(self.out/'Отчёт.txt'),'Начало\nСередина\nКонец')
        self.assertEqual(rows(self.out/'Архив.csv'),[['Артикул'],['005']])
        self.assertEqual(rows(self.out/'Книга.csv'),[['Код','Имя'],['0012','NA']])
        self.assertEqual(rows(self.out/'Книга_comments.csv')[1],['Январь','A2','2','A','0012','Анна','Проверить'])
        self.assertIn('Example PDF',read(self.out/'Документ.txt'))
        self.assertNotIn('hidden',read(self.out/'Статья.txt'))
        self.assertIn('123456789012345678.01',read(self.out/'Данные.txt'))

    def test_xml_hierarchy(self):
        f=self.file('А.XML','<?xml version="1.0" encoding="windows-1251"?><data year="2026"><rows><r id="01"><x>А</x><x>Б</x></r><r id="02"><y>В</y></r></rows></data>','cp1251')
        r=convert(f,self.out)
        self.assertEqual(rows(r.paths[0])[1:], [['2026','01','А','Б',''],['2026','02','','','В']])
        self.assertEqual([p.suffix for p in r.paths], ['.csv'])

    def test_xml_prose(self):
        f=self.file('Письмо.xml','<doc><p>Первый</p><p>Второй</p></doc>')
        result=convert(f,self.out)
        self.assertEqual([p.suffix for p in result.paths],['.txt'])
        self.assertEqual(read(result.paths[0]), 'Первый\nВторой')

    def test_xml_records(self):
        f=self.file('Список.xml','<root><product><sku>01</sku></product><product><sku>02</sku></product></root>')
        result=convert(f,self.out)
        self.assertEqual([p.suffix for p in result.paths],['.csv'])
        self.assertEqual(rows(result.paths[0])[1:],[['01'],['02']])

    def test_xml_mixed(self):
        f=self.file('С.xml','<p>до<!-- коммент --> и <b>текст</b> после</p>')
        result=convert(f,self.out)
        self.assertEqual(read(result.paths[0]),'до и текст после')

    def test_invalid(self):
        for text in ['<broken>', '<!DOCTYPE r [<!ENTITY x "ok">]><r>&x;</r>']:
            with self.assertRaises(ValueError):
                convert(self.file('doc.xml',text),self.out)
        self.assertFalse(list(self.out.iterdir()))

    def test_no_overwrite(self):
        src=self.file('Сводка.txt','original')
        f=self.file('Сводка.md','new')
        self.assertEqual(convert(src,self.root).paths[0].name,'Сводка (2).txt')
        self.assertEqual(convert(f,self.root).paths[0].name,'Сводка (3).txt')
        self.assertEqual(read(src),'original')
        with ThreadPoolExecutor(max_workers=4) as pool:
            results=list(pool.map(lambda _:convert(src,self.root).paths[0],range(12)))
        self.assertEqual(len(set(results)),12)

    def test_indents(self):
        f=self.file('Код.py','  def f():\n\n\n    return "тест"\n','cp1251')
        self.assertEqual(read(convert(f,self.out).paths[0]),f.read_text(encoding='cp1251'))
        self.assertEqual(read(convert(f,self.out,True).paths[0]),'  def f():\n\n    return "тест"\n')

    def test_csv(self):
        for enc in ['cp1251','utf-8-sig','utf-16']:
            for sep in ',;\t|':
                data=f'Код{sep}Поле{sep}Цена\r\n0012{sep}NA{sep}"3,45"\r\n0001{sep}"а\r\nб"{sep}7'
                f=self.file('Список.csv',data,enc)
                result=convert(f,self.root)
                self.assertEqual(rows(result.paths[0])[1:],[['0012','NA','3,45'],['0001','а\r\nб','7']])
                self.assertEqual(f.read_bytes(),data.encode(enc))

    def test_excel_multi(self):
        f=self.root/'book.xlsx'
        book=openpyxl.Workbook()
        book.active.append(['001','NA'])
        book.create_sheet('Второй').append(['=1+1'])
        book.save(f)
        result=convert(f,self.out)
        self.assertTrue(result.warnings)
        self.assertEqual(rows(result.paths[0]),[['sheet','A','B'],['Sheet','001','NA'],['Второй','Формула: =1+1','']])

    def test_threads(self):
        raw=self.root/'raw.xlsx'
        f=self.root/'book.xlsx'
        book=openpyxl.Workbook()
        book.active['A1']='Код'
        book.active['A1'].comment=openpyxl.comments.Comment('placeholder','Thread')
        book.save(raw)
        with ZipFile(raw) as original,ZipFile(f,'w') as archive:
            for name in original.namelist():
                data=original.read(name)
                if name.endswith('sheet1.xml.rels'):
                    data=data.replace(b'</Relationships>',b'<Relationship Type="example/threadedComment" Id="thread1" Target="../threadedComments/thread.xml"/></Relationships>')
                archive.writestr(name,data)
            archive.writestr('xl/persons/p.xml','<persons><person id="a" displayName="Иван"/></persons>')
            archive.writestr('xl/threadedComments/thread.xml','<comments><threadedComment personId="a" ref="A1"><text>Вопрос</text></threadedComment><threadedComment personId="a" ref="A1"><text>Ответ</text></threadedComment></comments>')
        result=convert(f,self.out)
        self.assertEqual([r[-2:] for r in rows(result.paths[1])[1:]],[['Иван','Вопрос'],['Иван','Ответ']])

    def test_pdf_scan(self):
        f=self.root/'Скан.pdf'
        with pymupdf.open() as pdf:
            page=pdf.new_page(width=460,height=200)
            page.insert_image(page.rect,pixmap=scan_image())
            self.assertFalse(page.get_text().strip())
            pdf.save(f)
        original=f.read_bytes()
        r=convert(f,self.out)
        self.assertEqual(r.ocr_pages,1)
        self.assertEqual(r.warnings,[])
        self.assertEqual([p.suffix for p in r.paths],['.txt'])
        self.assertEqual(read(r.paths[0]).split(), 'Проверка документов Invoice number 12345'.split())
        self.assertEqual(f.read_bytes(),original)

    def test_pdf_mixed(self):
        f=self.root/'mixed.pdf'
        with pymupdf.open() as pdf:
            pdf.new_page().insert_text((35,35),'First page 0022')
            page=pdf.new_page(width=460,height=270)
            page.insert_text((25,29),'Header A900',fontsize=18)
            page.insert_image(pymupdf.Rect(0,40,460,240),pixmap=scan_image())
            pdf.new_page().insert_text((35,35),'Last page')
            pdf.save(f)
        events=[]
        r=convert(f,self.out,progress=lambda *args:events.append(args))
        self.assertEqual(events,[(1,3,False),(2,3,True),(3,3,False)])
        t=' '.join(read(r.paths[0]).split())
        self.assertEqual(t,'First page 0022 Header A900 Проверка документов Invoice number 12345 Last page')
        self.assertEqual(r.ocr_pages,1)
        self.assertFalse(r.warnings)

    def test_pdf_existing_ocr_layer(self):
        f=self.root/'searchable.pdf'
        with pymupdf.open() as pdf:
            page=pdf.new_page(width=460,height=200)
            page.insert_image(page.rect,pixmap=scan_image())
            page.insert_text((35,100),'Invoice number 12345',render_mode=3)
            pdf.save(f)
        with patch('pdf_extract._recognize') as ocr:
            r=convert(f,self.out)
            ocr.assert_not_called()
        self.assertEqual(read(r.paths[0]).strip(),'Invoice number 12345')
        self.assertEqual(r.ocr_pages,0)

    def test_pdf_ocr_error(self):
        f=self.root/'partial.pdf'
        with pymupdf.open() as pdf:
            pdf.new_page().insert_text((35,35),'Keep me')
            pdf.new_page()
            pdf.save(f)
        with patch('pdf_extract._recognize',side_effect=RuntimeError('test failure')):
            r=convert(f,self.out)
        self.assertIn('Keep me',read(r.paths[0]))
        self.assertIn('2',r.warnings[0])

    def test_pdf_cancel(self):
        f=self.root/'long.pdf'
        with pymupdf.open() as pdf:
            pdf.new_page().insert_text((35,35),'Keep me')
            pdf.new_page()
            pdf.save(f)
        events=[]
        with self.assertRaises(CancelledError):
            convert(f,self.out,progress=lambda *args:events.append(args),cancelled=lambda:bool(events))
        self.assertEqual(len(events),1)
        self.assertFalse(list(self.out.iterdir()))

    def test_pdf_blank(self):
        f=self.root/'scan.pdf'
        with pymupdf.open() as pdf:
            pdf.new_page()
            pdf.save(f)
        with self.assertRaisesRegex(ValueError,'OCR'):
            convert(f,self.out)
        self.assertFalse(list(self.out.iterdir()))

if __name__ == '__main__':
    unittest.main(verbosity=2)
