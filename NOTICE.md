# Carpaccio Docs

Source and build instructions are available at https://github.com/karpovsergeiai-hash/carpaccio-docs.
The application code is distributed under the GNU Affero General Public License, version 3. See LICENSE. The application comes without warranty.

Third-party components retain their own licenses. The distribution includes Python, Qt, PyQt6, PyQt6-sip, PyMuPDF and MuPDF, openpyxl, et_xmlfile, python-docx, typing_extensions, defusedxml, lxml, xlrd and the PyInstaller bootloader. Available package notices are included in the licenses directory of release archives.

- [Qt sources](https://download.qt.io/archive/qt/) and [PyQt6](https://www.riverbankcomputing.com/software/pyqt/download)
- [PyMuPDF](https://github.com/pymupdf/PyMuPDF) and [MuPDF](https://github.com/ArtifexSoftware/mupdf)
- [Python sources](https://www.python.org/downloads/source/)
- [Python package index](https://pypi.org/) for the versions listed in requirements.txt

OCR uses [Tesseract](https://github.com/tesseract-ocr/tesseract) via MuPDF. Unmodified Russian and English language models are from [tessdata_fast, revision 8741641](https://github.com/tesseract-ocr/tessdata_fast/tree/87416418657359cb625c412a48b6e1d6d41c29bd), distributed under the [Apache License 2.0](https://github.com/tesseract-ocr/tessdata_fast/blob/87416418657359cb625c412a48b6e1d6d41c29bd/LICENSE). A copy is also included in the release archives under licenses/tessdata_fast.txt.
