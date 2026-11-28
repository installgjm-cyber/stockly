from __future__ import annotations

import csv
import tempfile
from pathlib import Path

import pymupdf as fitz

from .protocol import MAX_DOCUMENT_BYTES

SUPPORTED_EXTENSIONS = {".pdf", ".docx", ".xlsx", ".csv", ".jpg", ".jpeg"}
MAX_PAGES = 300


def convert_to_pdf(path: str | Path) -> bytes:
    source = Path(path)
    extension = source.suffix.casefold()
    if extension not in SUPPORTED_EXTENSIONS:
        raise ValueError(f"Format {extension or 'tanpa ekstensi'} belum didukung.")
    if not source.is_file():
        raise ValueError("File yang dipilih tidak ditemukan.")
    if source.stat().st_size > MAX_DOCUMENT_BYTES:
        raise ValueError("Ukuran file maksimal 50 MB.")

    if extension == ".pdf":
        document = source.read_bytes()
    elif extension in (".jpg", ".jpeg"):
        document = _image_to_pdf(source)
    else:
        document = _office_to_pdf(source, extension)

    if not 0 < len(document) <= MAX_DOCUMENT_BYTES:
        raise ValueError("PDF hasil konversi harus berukuran maksimal 50 MB.")
    if not document.startswith(b"%PDF-"):
        raise ValueError("Konversi dokumen tidak menghasilkan PDF yang valid.")
    try:
        with fitz.open(stream=document, filetype="pdf") as pdf:
            if not 0 < pdf.page_count <= MAX_PAGES:
                raise ValueError(f"Dokumen harus berisi 1 hingga {MAX_PAGES} halaman.")
    except Exception as error:
        if isinstance(error, ValueError):
            raise
        raise ValueError(f"PDF hasil konversi tidak dapat dibuka: {error}") from error
    return document


def _image_to_pdf(source: Path) -> bytes:
    try:
        with fitz.open(source) as image:
            return image.convert_to_pdf()
    except Exception as error:
        raise ValueError(f"Gambar JPEG tidak dapat dibaca: {error}") from error


def _office_to_pdf(source: Path, extension: str) -> bytes:
    try:
        import pythoncom
        import win32com.client
    except ImportError as error:
        raise RuntimeError(
            "Komponen Microsoft Office tidak tersedia pada laptop client."
        ) from error

    with tempfile.TemporaryDirectory(prefix="maz-print-") as directory:
        output = Path(directory) / "converted.pdf"
        application = None
        document = None
        pythoncom.CoInitialize()
        try:
            if extension == ".docx":
                application = win32com.client.DispatchEx("Word.Application")
                application.Visible = False
                application.DisplayAlerts = 0
                application.AutomationSecurity = 3
                application.Options.UpdateLinksAtOpen = False
                document = application.Documents.Open(
                    str(source.resolve()),
                    ConfirmConversions=False,
                    ReadOnly=True,
                    AddToRecentFiles=False,
                    Visible=False,
                )
                document.ExportAsFixedFormat(str(output), 17)
            else:
                application = win32com.client.DispatchEx("Excel.Application")
                application.Visible = False
                application.DisplayAlerts = False
                application.AutomationSecurity = 3
                if extension == ".csv":
                    _open_csv_in_excel(application, source)
                    document = application.ActiveWorkbook
                else:
                    document = application.Workbooks.Open(
                        str(source.resolve()),
                        UpdateLinks=0,
                        ReadOnly=True,
                        AddToMru=False,
                    )
                document.ExportAsFixedFormat(0, str(output))
            if not output.is_file():
                raise RuntimeError("Microsoft Office tidak menghasilkan file PDF.")
            return output.read_bytes()
        except Exception as error:
            office_name = "Microsoft Word" if extension == ".docx" else "Microsoft Excel"
            raise RuntimeError(
                f"{office_name} gagal mengonversi {source.name}: {error}"
            ) from error
        finally:
            try:
                if document is not None:
                    document.Close(SaveChanges=False)
            finally:
                try:
                    if application is not None:
                        application.Quit()
                finally:
                    pythoncom.CoUninitialize()


def _open_csv_in_excel(application, source: Path) -> None:
    with source.open("r", encoding="utf-8-sig", newline="") as file:
        sample = file.read(8192)
    try:
        delimiter = csv.Sniffer().sniff(sample, delimiters=",;\t|").delimiter
    except csv.Error:
        delimiter = ","

    with source.open("r", encoding="utf-8-sig", newline="") as file:
        column_count = max(
            (len(row) for row in csv.reader(file, delimiter=delimiter)),
            default=1,
        )
    field_info = tuple((index, 2) for index in range(1, column_count + 1))
    application.Workbooks.OpenText(
        Filename=str(source.resolve()),
        Origin=65001,
        StartRow=1,
        DataType=1,
        TextQualifier=1,
        ConsecutiveDelimiter=False,
        Tab=delimiter == "\t",
        Semicolon=delimiter == ";",
        Comma=delimiter == ",",
        Space=False,
        Other=delimiter == "|",
        OtherChar=delimiter if delimiter == "|" else "",
        FieldInfo=field_info,
        Local=True,
    )
