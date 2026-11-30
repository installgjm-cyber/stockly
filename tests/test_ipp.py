import struct
import unittest

from maz_print import ipp


def build_request(operation, request_id, attributes, document=b""):
    result = bytearray(struct.pack(">BBHI", 2, 0, operation, request_id))
    result.append(ipp.GROUP_OPERATION)
    for tag, name, value in attributes:
        encoded_name = name.encode("utf-8")
        result.append(tag)
        result.extend(struct.pack(">H", len(encoded_name)))
        result.extend(encoded_name)
        result.extend(struct.pack(">H", len(value)))
        result.extend(value)
    result.append(ipp.END_OF_ATTRIBUTES)
    result.extend(document)
    return bytes(result)


class IPPProtocolTests(unittest.TestCase):
    def test_parse_request_attributes_and_pdf_document(self):
        body = build_request(
            ipp.OP_PRINT_JOB,
            42,
            [
                (ipp.TAG_CHARSET, "attributes-charset", b"utf-8"),
                (ipp.TAG_LANGUAGE, "attributes-natural-language", b"en"),
                (ipp.TAG_MIME, "document-format", b"application/pdf"),
                (ipp.TAG_NAME, "job-name", "Sales report.pdf".encode()),
            ],
            b"%PDF-1.7\nsample",
        )
        request = ipp.parse_request(body)

        self.assertEqual(request.version, (2, 0))
        self.assertEqual(request.operation, ipp.OP_PRINT_JOB)
        self.assertEqual(request.request_id, 42)
        self.assertEqual(request.text("document-format"), "application/pdf")
        self.assertEqual(request.text("job-name"), "Sales report.pdf")
        self.assertEqual(request.document, b"%PDF-1.7\nsample")

    def test_parse_request_rejects_truncated_attribute(self):
        body = struct.pack(">BBHI", 1, 1, ipp.OP_PRINT_JOB, 5) + bytes((ipp.GROUP_OPERATION, 0x42, 0, 4, 65))
        with self.assertRaises(ValueError):
            ipp.parse_request(body)

    def test_response_contains_matching_request_id(self):
        request = ipp.parse_request(
            build_request(ipp.OP_GET_PRINTER_ATTRIBUTES, 99, [])
        )
        response = ipp.IPPResponse(request).finish()

        self.assertEqual(struct.unpack(">BBHI", response[:8]), (2, 0, ipp.STATUS_OK, 99))
        self.assertEqual(response[-1], ipp.END_OF_ATTRIBUTES)

    def test_printer_attributes_advertise_supported_print_formats(self):
        request = ipp.parse_request(
            build_request(ipp.OP_GET_PRINTER_ATTRIBUTES, 7, [])
        )
        response = ipp.printer_attributes(request, "ipp://server:8765/ipp/print", 0, 3, "Ready")

        attributes = ipp.parse_request(response)
        self.assertIn(b"application/pdf", response)
        self.assertIn(b"application/vnd.ms-xpsdocument", response)
        self.assertIn(b"application/oxps", response)
        self.assertIn(b"image/jpeg", response)
        self.assertNotIn(b"application/octet-stream", response)
        self.assertEqual(
            attributes.text("print-color-mode-default"), "color"
        )
        self.assertEqual(
            [value.decode("ascii") for value in attributes.values("print-color-mode-supported")],
            list(ipp.PRINT_COLOR_MODES),
        )
        self.assertEqual(
            attributes.text("print-scaling-default"),
            "none",
        )
        self.assertEqual(
            [value.decode("ascii") for value in attributes.values("print-scaling-supported")],
            list(ipp.PRINT_SCALING_MODES),
        )


if __name__ == "__main__":
    unittest.main()
