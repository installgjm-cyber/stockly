import io
import unittest
import zipfile

from maz_print.printing import document_filetype


class PrintingFormatTests(unittest.TestCase):
    def test_detects_pdf_and_xps_package_signatures(self):
        xps_buffer = io.BytesIO()
        with zipfile.ZipFile(xps_buffer, "w") as package:
            package.writestr("[Content_Types].xml", b"<Types />")
            package.writestr("FixedDocumentSequence.fdseq", b"<FixedDocumentSequence />")

        self.assertEqual(document_filetype(b"%PDF-1.7\n"), "pdf")
        self.assertEqual(document_filetype(xps_buffer.getvalue()), "xps")

    def test_rejects_unrecognized_octet_stream(self):
        self.assertIsNone(document_filetype(b"\x01\x02\x03not a print document"))


if __name__ == "__main__":
    unittest.main()
