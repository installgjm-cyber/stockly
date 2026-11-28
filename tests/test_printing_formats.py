import io
from pathlib import Path
import tempfile
import unittest
import zipfile
from unittest.mock import MagicMock, patch

import pymupdf as fitz

from maz_print.documents import _office_to_pdf, convert_to_pdf
from maz_print.printing import describe_document_payload, document_filetype


class PrintingFormatTests(unittest.TestCase):
    def test_detects_pdf_xps_and_jpeg_signatures(self):
        xps_buffer = io.BytesIO()
        with zipfile.ZipFile(xps_buffer, "w") as package:
            package.writestr("[Content_Types].xml", b"<Types />")
            package.writestr("FixedDocumentSequence.fdseq", b"<FixedDocumentSequence />")
        image = fitz.Pixmap(fitz.csRGB, fitz.IRect(0, 0, 8, 8), False)
        image.clear_with(255)

        self.assertEqual(document_filetype(b"%PDF-1.7\n"), "pdf")
        self.assertEqual(document_filetype(xps_buffer.getvalue()), "xps")
        self.assertEqual(document_filetype(image.tobytes("jpg")), "jpeg")

    def test_auto_detects_mupdf_supported_png_documents(self):
        image = fitz.Pixmap(fitz.csRGB, fitz.IRect(0, 0, 8, 8), False)
        image.clear_with(255)
        png = image.tobytes("png")

        self.assertEqual(document_filetype(png), "mupdf")
        self.assertEqual(describe_document_payload(png), "PNG")
        with fitz.open(stream=png) as document:
            self.assertEqual(document.page_count, 1)

    def test_jpeg_file_is_converted_to_a_single_page_pdf(self):
        image = fitz.Pixmap(fitz.csRGB, fitz.IRect(0, 0, 8, 8), False)
        image.clear_with(255)
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "photo.jpg"
            path.write_bytes(image.tobytes("jpg"))

            pdf_bytes = convert_to_pdf(path)

        with fitz.open(stream=pdf_bytes, filetype="pdf") as pdf:
            self.assertEqual(pdf.page_count, 1)

    def test_office_documents_are_converted_on_the_client(self):
        pdf = fitz.open()
        pdf.new_page()
        pdf_bytes = pdf.tobytes()
        pdf.close()
        with tempfile.TemporaryDirectory() as directory:
            for extension in (".docx", ".xlsx", ".csv"):
                with self.subTest(extension=extension):
                    path = Path(directory) / f"document{extension}"
                    path.write_text("test", encoding="utf-8")
                    with patch(
                        "maz_print.documents._office_to_pdf",
                        return_value=pdf_bytes,
                    ) as convert:
                        self.assertEqual(convert_to_pdf(path), pdf_bytes)
                    convert.assert_called_once_with(path, extension)

    def test_excel_conversion_opens_read_only_and_exports_pdf(self):
        pdf = fitz.open()
        pdf.new_page()
        pdf_bytes = pdf.tobytes()
        pdf.close()
        application = MagicMock()
        workbook = MagicMock()
        application.Workbooks.Open.return_value = workbook
        workbook.ExportAsFixedFormat.side_effect = (
            lambda _kind, output: Path(output).write_bytes(pdf_bytes)
        )
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "sheet.xlsx"
            path.write_bytes(b"test")
            with patch("pythoncom.CoInitialize"), patch("pythoncom.CoUninitialize"), patch(
                "win32com.client.DispatchEx", return_value=application
            ):
                result = _office_to_pdf(path, ".xlsx")

        self.assertEqual(result, pdf_bytes)
        application.Workbooks.Open.assert_called_once()
        workbook.ExportAsFixedFormat.assert_called_once()
        workbook.Close.assert_called_once_with(SaveChanges=False)
        application.Quit.assert_called_once()

    def test_word_conversion_disables_link_updates_and_exports_pdf(self):
        pdf = fitz.open()
        pdf.new_page()
        pdf_bytes = pdf.tobytes()
        pdf.close()
        application = MagicMock()
        document = MagicMock()
        application.Documents.Open.return_value = document
        document.ExportAsFixedFormat.side_effect = (
            lambda output, _kind: Path(output).write_bytes(pdf_bytes)
        )
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "document.docx"
            path.write_bytes(b"test")
            with patch("pythoncom.CoInitialize"), patch("pythoncom.CoUninitialize"), patch(
                "win32com.client.DispatchEx", return_value=application
            ):
                result = _office_to_pdf(path, ".docx")

        self.assertEqual(result, pdf_bytes)
        application.Documents.Open.assert_called_once()
        self.assertFalse(application.Options.UpdateLinksAtOpen)
        self.assertNotIn(
            "UpdateLinks", application.Documents.Open.call_args.kwargs
        )
        document.Close.assert_called_once_with(SaveChanges=False)
        application.Quit.assert_called_once()

    def test_csv_import_marks_cells_as_text_before_export(self):
        pdf = fitz.open()
        pdf.new_page()
        pdf_bytes = pdf.tobytes()
        pdf.close()
        application = MagicMock()
        workbook = MagicMock()
        application.ActiveWorkbook = workbook
        workbook.ExportAsFixedFormat.side_effect = (
            lambda _kind, output: Path(output).write_bytes(pdf_bytes)
        )
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "sheet.csv"
            path.write_text("Name,Value\n=1+1,2\n", encoding="utf-8")
            with patch("pythoncom.CoInitialize"), patch("pythoncom.CoUninitialize"), patch(
                "win32com.client.DispatchEx", return_value=application
            ):
                result = _office_to_pdf(path, ".csv")

        self.assertEqual(result, pdf_bytes)
        args = application.Workbooks.OpenText.call_args.kwargs
        self.assertEqual(args["FieldInfo"], ((1, 2), (2, 2)))
        self.assertTrue(args["Comma"])
        self.assertFalse(args["Semicolon"])
        workbook.ExportAsFixedFormat.assert_called_once()
        workbook.Close.assert_called_once_with(SaveChanges=False)
        application.Quit.assert_called_once()

    def test_rejects_unrecognized_octet_stream(self):
        self.assertIsNone(document_filetype(b"\x01\x02\x03not a print document"))

    def test_identifies_common_raster_signatures_without_exposing_document_data(self):
        self.assertEqual(
            describe_document_payload(b"RaS2" + b"\x00" * 24),
            "PWG Raster (RaS2)",
        )
        self.assertEqual(
            describe_document_payload(b"UNIRAST\x00" + b"\x00" * 24),
            "URF raster",
        )
        unknown = b"private printable text"
        self.assertIn(
            f"format tidak dikenal (header16={unknown[:16].hex()})",
            describe_document_payload(unknown),
        )
        self.assertEqual(
            describe_document_payload(b"PK\x03\x04invalid archive"),
            "paket ZIP non-XPS",
        )


if __name__ == "__main__":
    unittest.main()
