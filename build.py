"""Run from a clean Python 3.12 environment on the target OS."""
from pathlib import Path
import os
import platform
import shutil
import subprocess
import sys
import zipfile
import hashlib
from importlib.metadata import distribution

ROOT = Path(__file__).resolve().parent
os.chdir(ROOT)
MAC = sys.platform == 'darwin'
APP = 'Carpaccio Docs'
if not MAC and sys.platform != 'win32':
    raise SystemExit('Build on Windows or macOS.')
arch = platform.machine().lower()
target = ('macOS-AppleSilicon' if arch == 'arm64' else 'macOS-Intel') if MAC else 'Windows-x64'
print(f'Building {target}', flush=True)
args = [sys.executable, '-m', 'PyInstaller', '--noconfirm', '--onedir', '--windowed',
        '--name', APP, '--icon', 'assets/docs.icns' if MAC else 'assets/docs.ico']
for file in ['docs.ico','folder.ico','docs.png']:
    args.extend(['--add-data',f'assets/{file}:assets'])
args.extend(['--add-data', 'tessdata:tessdata'])
for name in 'numpy torch pandas scipy matplotlib IPython tkinter PySide6 pytest sphinx PIL jupyter notebook'.split():
    args.extend(['--exclude-module', name])
if MAC:
    args.extend(['--osx-bundle-identifier','io.github.karpovsergeiai-hash.carpaccio-docs'])
else:
    # Exercise OCR from a non-ASCII installation path during every Windows build.
    args.extend(['--version-file','version.txt', '--distpath', 'dist/Проверка'])
subprocess.run(args+['main.py'],check=True)

dist = ROOT/'dist'
app = dist/(APP+'.app') if MAC else dist/'Проверка'/APP
exe = app/'Contents'/'MacOS'/APP if MAC else app/(APP+'.exe')
env = dict(os.environ, QT_QPA_PLATFORM='offscreen')
subprocess.run([str(exe), '--self-test'], timeout=90, env=env, check=True)
print('Packaged application test passed.',flush=True)

# Keep license notices alongside the app without modifying the macOS bundle.
stage = dist/('package-'+target)
stage.mkdir(exist_ok=True)
(stage/'licenses').mkdir(exist_ok=True)
shutil.copy2(ROOT/'tessdata'/'LICENSE',stage/'licenses'/'tessdata_fast.txt')
(stage/'assets').mkdir(exist_ok=True)
shutil.copy2(ROOT/'assets'/'preview.png',stage/'assets'/'preview.png')
for name in ['LICENSE','README.md','NOTICE.md','requirements.txt']:
    shutil.copy2(ROOT/name,stage/name)
for name in ('PyQt6','PyQt6-Qt6','PyQt6-sip','openpyxl','et_xmlfile','python-docx',
             'typing_extensions','PyMuPDF','xlrd','defusedxml','lxml','PyInstaller'):
    project = distribution(name)
    for entry in project.files or []:
        if entry.name.lower().startswith(('license','licence','copying','notice','copyright')):
            source = Path(project.locate_file(entry))
            if source.is_file():
                dest = stage/'licenses'/name/entry.name
                dest.parent.mkdir(parents=True,exist_ok=True)
                shutil.copy2(source,dest)
python_license = Path(sys.base_prefix)/'LICENSE.txt'
if python_license.is_file():
    shutil.copy2(python_license,stage/'licenses'/'Python.txt')
archive = dist/f'Carpaccio-Docs-{target}.zip'
if MAC:
    subprocess.run(['ditto',str(app),str(stage/app.name)],check=True)
    subprocess.run(['ditto','-c','-k','--sequesterRsrc',str(stage),str(archive)],check=True)
else:
    with zipfile.ZipFile(archive,'w',compression=zipfile.ZIP_DEFLATED) as z:
        for folder in (app,stage):
            for path in folder.rglob('*'):
                if path.is_file():
                    z.write(path,path.relative_to(app.parent if folder==app else stage))
with zipfile.ZipFile(archive) as package:
    for path in ('README.md', 'NOTICE.md', 'assets/preview.png', 'licenses/tessdata_fast.txt'):
        if package.read(path) != (stage/path).read_bytes():
            raise RuntimeError(f'Incorrect documentation in archive: {path}')
with archive.open('rb') as src:
    print(archive.name,hashlib.file_digest(src,'sha256').hexdigest())
