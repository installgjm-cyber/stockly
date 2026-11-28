import http.client
import json
import struct
import threading
import unittest
from unittest.mock import patch

from cetakku import ipp
from cetakku.server import GatewayHTTPServer, GatewayState


PDF = b"%PDF-1.7\nsample document\n%%EOF"


def ipp_request(operation, request_id, attributes, document=b""):
    body = bytearray(struct.pack(">BBHI", 2, 0, operation, request_id))
    body.append(ipp.GROUP_OPERATION)
    for tag, name, value in attributes:
        encoded_name = name.encode("utf-8")
        body.append(tag)
        body.extend(struct.pack(">H", len(encoded_name)))
        body.extend(encoded_name)
        body.extend(struct.pack(">H", len(value)))
        body.extend(value)
    body.append(ipp.END_OF_ATTRIBUTES)
    body.extend(document)
    return bytes(body)


class GatewayTests(unittest.TestCase):
    def test_pairing_only_accepts_correct_code_from_private_network(self):
        state = GatewayState("Test printer", pairing_code="12345678")
        try:
            paired, _ = state.pair("8.8.8.8", "12345678", "external")
            self.assertFalse(paired)
            paired, message = state.pair("192.168.1.20", "00000000", "client")
            self.assertFalse(paired)
            self.assertIn("tidak benar", message)
            paired, _ = state.pair("192.168.1.20", "12345678", "client")
            self.assertTrue(paired)
            self.assertTrue(state.is_paired("192.168.1.20"))
        finally:
            state.print_queue._queue.put(None)

    def test_ipp_attributes_and_pdf_job_are_served_to_paired_client(self):
        state = GatewayState("Test printer", paired_clients={"127.0.0.1": "test-client"})
        with patch("cetakku.printing.print_pdf") as print_pdf:
            server = GatewayHTTPServer(("127.0.0.1", 0), state)
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            connection = http.client.HTTPConnection("127.0.0.1", server.server_port, timeout=5)
            try:
                attributes_request = ipp_request(ipp.OP_GET_PRINTER_ATTRIBUTES, 10, [])
                connection.request(
                    "POST", "/ipp/print", body=attributes_request,
                    headers={"Content-Type": "application/ipp"},
                )
                response = connection.getresponse()
                attributes_body = response.read()
                self.assertEqual(response.status, 200)
                self.assertEqual(response.getheader("Content-Type"), "application/ipp")
                attributes = ipp.parse_request(attributes_body)
                self.assertEqual(attributes.text("document-format-supported"), "application/pdf")

                print_request = ipp_request(
                    ipp.OP_PRINT_JOB,
                    11,
                    [
                        (ipp.TAG_CHARSET, "attributes-charset", b"utf-8"),
                        (ipp.TAG_LANGUAGE, "attributes-natural-language", b"en"),
                        (ipp.TAG_MIME, "document-format", b"application/pdf"),
                        (ipp.TAG_NAME, "job-name", b"test.pdf"),
                    ],
                    PDF,
                )
                connection.request(
                    "POST", "/ipp/print", body=print_request,
                    headers={"Content-Type": "application/ipp"},
                )
                response = connection.getresponse()
                result = ipp.parse_request(response.read())
                self.assertEqual(response.status, 200)
                self.assertEqual(result.operation, ipp.STATUS_OK)
                job_id = result.integer("job-id")
                self.assertGreater(job_id, 0)
                state.print_queue._queue.join()
                print_pdf.assert_called_once()
                self.assertEqual(state.print_queue.get_job(job_id).status, "Selesai")
            finally:
                connection.close()
                server.shutdown()
                server.server_close()
                state.print_queue._queue.put(None)

    def test_pdf_upload_rejects_non_pdf(self):
        state = GatewayState("Test printer", paired_clients={"127.0.0.1": "test-client"})
        with patch("cetakku.printing.print_pdf"):
            server = GatewayHTTPServer(("127.0.0.1", 0), state)
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            connection = http.client.HTTPConnection("127.0.0.1", server.server_port, timeout=5)
            try:
                connection.request(
                    "POST", "/api/print", body=b"not a pdf",
                    headers={"Content-Type": "application/pdf"},
                )
                response = connection.getresponse()
                payload = json.loads(response.read().decode("utf-8"))
                self.assertEqual(response.status, 400)
                self.assertIn("PDF", payload["error"])
            finally:
                connection.close()
                server.shutdown()
                server.server_close()
                state.print_queue._queue.put(None)


if __name__ == "__main__":
    unittest.main()
