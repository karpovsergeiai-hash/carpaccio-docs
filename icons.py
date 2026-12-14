"""Vector masters for the native application and Explorer folder icons."""
from pathlib import Path
from PyQt6.QtCore import QByteArray, Qt
from PyQt6.QtGui import QImage, QPainter
from PyQt6.QtSvg import QSvgRenderer
from PIL import Image

ROOT = Path(__file__).parent / 'assets'
DEFS = """
<defs>
<linearGradient id="gold" x1="0" x2="0.68" y1="0" y2="1">
 <stop stop-color="#fff0bc"/><stop offset="0.55" stop-color="#eac47f"/><stop offset="1" stop-color="#bd8b49"/>
</linearGradient>
<linearGradient id="ink" x1="0" x2="0.5" y1="0" y2="1">
 <stop stop-color="#303744"/><stop offset="1" stop-color="#11141c"/>
</linearGradient>
</defs>
"""
APP = """
<rect x="4" y="4" width="120" height="120" rx="29" fill="url(#gold)"/>
<rect x="11" y="11" width="106" height="106" rx="23" fill="url(#ink)"/>
<g transform="rotate(-12 56 65)">
<rect x="29" y="30" width="53" height="69" rx="8" fill="#d4ab67"/>
</g>
<path d="M50 24H77L100 47V94Q100 103 91 103H50Q41 103 41 94V33Q41 24 50 24" fill="#fff5df" stroke="#1b2029" stroke-width="4" stroke-linejoin="round"/>
<path d="M76 26V40Q76 48 84 48H98" fill="#d4aa63"/>
<path d="M55 60H85M55 72H85M55 84H73" fill="none" stroke="#222836" stroke-width="5.6" stroke-linecap="round"/>
"""
FOLDER = """
<path d="M6 97V32Q6 21 17 21H47Q52 21 56 25L65 34H110Q121 34 121 45V98Q121 108 110 108H16Q6 108 6 97" fill="url(#gold)"/>
<rect x="15" y="42" width="98" height="42" rx="6" fill="#fff5df"/>
<rect x="4" y="50" width="120" height="61" rx="12" stroke="#d8b274" stroke-width="4" fill="url(#ink)"/>
<path d="M45 69H83M45 81H83M45 93H68" fill="none" stroke="#f4d395" stroke-width="6" stroke-linecap="round"/>
"""

def render(name, shapes):
    svg = f'<svg xmlns="http://www.w3.org/2000/svg" width="128" height="128" viewBox="0 0 128 128">{DEFS}{shapes}</svg>'
    (ROOT / f'{name}.svg').write_text(svg, encoding='utf8')
    img = QImage(1024, 1024, QImage.Format.Format_ARGB32_Premultiplied)
    img.fill(Qt.GlobalColor.transparent)
    painter = QPainter(img)
    QSvgRenderer(QByteArray(svg.encode())).render(painter)
    painter.end()
    if name == 'docs':
        img.save(str(ROOT / 'master.png'))
        Image.open(ROOT / 'master.png').save(ROOT / 'docs.icns', format='ICNS')
        (ROOT / 'master.png').unlink()
    img.save(str(ROOT / f'{name}.png'))
    im = Image.open(ROOT / f'{name}.png').convert('RGBA')
    im = im.resize((256,256), Image.Resampling.LANCZOS)
    im.save(ROOT / f'{name}.png')
    im.save(ROOT / f'{name}.ico', sizes=[(i,i) for i in (16,20,24,32,40,48,64,96,128,256)])

if __name__ == '__main__':
    render('docs', APP)
    render('folder', FOLDER)
