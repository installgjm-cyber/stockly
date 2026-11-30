import http.client
import json
import socket
import struct
import threading
import unittest
from unittest.mock import patch

import pymupdf as fitz

from maz_print import ipp
from maz_print.server import GatewayHTTPServer, GatewayState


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

    def test_client_list_marks_recent_heartbeat_online_and_stale_client_offline(self):
        state = GatewayState("Test printer", paired_clients={"192.168.1.20": "client"})
        try:
            with patch("maz_print.server.time.monotonic", return_value=100):
                self.assertFalse(state.get_clients()[0]["online"])
                state.record_client_activity("192.168.1.20")
                self.assertTrue(state.get_clients()[0]["online"])
            with patch("maz_print.server.time.monotonic", return_value=121):
                self.assertFalse(state.get_clients()[0]["online"])
        finally:
            state.print_queue._queue.put(None)

    def test_status_request_records_client_heartbeat(self):
        state = GatewayState("Test printer", paired_clients={"127.0.0.1": "test-client"})
        server = GatewayHTTPServer(("127.0.0.1", 0), state)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        connection = http.client.HTTPConnection("127.0.0.1", server.server_port, timeout=5)
        try:
            connection.request("GET", "/api/status")
            response = connection.getresponse()
            response.read()
            self.assertEqual(response.status, 200)
            self.assertTrue(state.get_clients()[0]["online"])
        finally:
            connection.close()
            server.shutdown()
            server.server_close()
            thread.join(timeout=5)
            state.print_queue._queue.put(None)

    def test_custom_margins_apply_once_to_the_next_ipp_job_from_that_client(self):
        state = GatewayState(
            "Test printer", paired_clients={"127.0.0.1": "test-client"}
        )
        with patch("maz_print.printing.print_document") as print_document:
            server = GatewayHTTPServer(("127.0.0.1", 0), state)
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            connection = http.client.HTTPConnection(
                "127.0.0.1", server.server_port, timeout=5
            )
            try:
                margins = json.dumps({
                    "left": 5,
                    "top": 8,
                    "right": 5,
                    "bottom": 8,
                })
                connection.request(
                    "POST",
                    "/api/print-margins",
                    body=margins,
                    headers={"Content-Type": "application/json"},
                )
                response = connection.getresponse()
                self.assertEqual(response.status, 200)
                self.assertTrue(json.loads(response.read())["configured"])

                for request_id in (51, 52):
                    request = ipp_request(
                        ipp.OP_PRINT_JOB,
                        request_id,
                        [
                            (ipp.TAG_MIME, "document-format", b"application/pdf"),
                            (ipp.TAG_NAME, "job-name", f"job-{request_id}".encode()),
                        ],
                        PDF,
                    )
                    connection.request(
                        "POST",
                        "/ipp/print",
                        body=request,
                        headers={"Content-Type": "application/ipp"},
                    )
                    response = connection.getresponse()
                    self.assertEqual(response.status, 200)
                    response.read()
                    state.print_queue._queue.join()

                self.assertEqual(
                    print_document.call_args_list[0].args[-2],
                    (5.0, 8.0, 5.0, 8.0),
                )
                self.assertIsNone(print_document.call_args_list[1].args[-2])
                self.assertEqual(print_document.call_args_list[1].args[-1], "none")
            finally:
                connection.close()
                server.shutdown()
                server.server_close()
                thread.join(timeout=5)
                state.print_queue._queue.put(None)

    def test_margin_api_rejects_values_outside_supported_range(self):
        state = GatewayState(
            "Test printer", paired_clients={"127.0.0.1": "test-client"}
        )
        server = GatewayHTTPServer(("127.0.0.1", 0), state)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        connection = http.client.HTTPConnection(
            "127.0.0.1", server.server_port, timeout=5
        )
        try:
            connection.request(
                "POST",
                "/api/print-margins",
                body=json.dumps({
                    "left": 101,
                    "top": 0,
                    "right": 0,
                    "bottom": 0,
                }),
                headers={"Content-Type": "application/json"},
            )
            response = connection.getresponse()

            self.assertEqual(response.status, 400)
            self.assertIn("antara 0 dan 100 mm", response.read().decode("utf-8"))
            self.assertIsNone(state.consume_next_print_margins("127.0.0.1"))
        finally:
            connection.close()
            server.shutdown()
            server.server_close()
            thread.join(timeout=5)
            state.print_queue._queue.put(None)

    def test_ipp_attributes_and_pdf_and_png_jobs_are_served_to_paired_client(self):
        state = GatewayState("Test printer", paired_clients={"127.0.0.1": "test-client"})
        with patch("maz_print.printing.print_document") as print_document:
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
                self.assertEqual(
                    [value.decode("ascii") for value in attributes.values("document-format-supported")],
                    list(ipp.DOCUMENT_FORMATS),
                )
                self.assertEqual(
                    [struct.unpack(">i", value)[0] for value in attributes.values("orientation-requested-supported")],
                    [3, 4],
                )

                print_request = ipp_request(
                    ipp.OP_PRINT_JOB,
                    11,
                    [
                        (ipp.TAG_CHARSET, "attributes-charset", b"utf-8"),
                        (ipp.TAG_LANGUAGE, "attributes-natural-language", b"en"),
                        (ipp.TAG_MIME, "document-format", b"application/pdf"),
                        (ipp.TAG_NAME, "job-name", b"test.pdf"),
                        (ipp.TAG_ENUM, "orientation-requested", struct.pack(">i", 4)),
                        (ipp.TAG_KEYWORD, "print-color-mode", b"color"),
                        (ipp.TAG_KEYWORD, "print-scaling", b"fit"),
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
                print_document.assert_called_once_with(
                    PDF, "Test printer", "test.pdf", 4, "color", None, "fit"
                )
                self.assertEqual(state.print_queue.get_job(job_id).status, "Selesai")

                image = fitz.Pixmap(fitz.csRGB, fitz.IRect(0, 0, 8, 8), False)
                image.clear_with(255)
                png = image.tobytes("png")
                png_request = ipp_request(
                    ipp.OP_PRINT_JOB,
                    12,
                    [
                        (ipp.TAG_MIME, "document-format", b"image/png"),
                        (ipp.TAG_NAME, "job-name", b"test.png"),
                    ],
                    png,
                )
                connection.request(
                    "POST", "/ipp/print", body=png_request,
                    headers={"Content-Type": "application/ipp"},
                )
                response = connection.getresponse()
                png_result = ipp.parse_request(response.read())
                self.assertEqual(response.status, 200)
                self.assertEqual(png_result.operation, ipp.STATUS_OK)
                state.print_queue._queue.join()
                self.assertEqual(
                    print_document.call_args_list[-1].args,
                    (png, "Test printer", "test.png", None, None, None, "none"),
                )
            finally:
                connection.close()
                server.shutdown()
                server.server_close()
                state.print_queue._queue.put(None)

    def test_pdf_upload_rejects_non_pdf(self):
        state = GatewayState("Test printer", paired_clients={"127.0.0.1": "test-client"})
        with patch("maz_print.printing.print_document"):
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

    def test_ipp_non_pdf_creates_failed_job_with_format_detail(self):
        state = GatewayState("Test printer", paired_clients={"127.0.0.1": "test-client"})
        with patch("maz_print.printing.print_document"):
            server = GatewayHTTPServer(("127.0.0.1", 0), state)
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            connection = http.client.HTTPConnection("127.0.0.1", server.server_port, timeout=5)
            try:
                request = ipp_request(
                    ipp.OP_PRINT_JOB,
                    30,
                    [
                        (ipp.TAG_MIME, "document-format", b"application/vnd.ms-xpsdocument"),
                        (ipp.TAG_NAME, "job-name", b"Windows 10 document"),
                    ],
                    b"not a PDF",
                )
                connection.request(
                    "POST", "/ipp/print", body=request,
                    headers={"Content-Type": "application/ipp"},
                )
                response = connection.getresponse()
                result = ipp.parse_request(response.read())

                self.assertEqual(result.operation, ipp.STATUS_DOCUMENT_FORMAT_NOT_SUPPORTED)
                job = state.get_jobs()[0]
                self.assertEqual(job["status"], "Gagal")
                self.assertIn("application/vnd.ms-xpsdocument", job["error"])
                self.assertIn("header16=6e6f74206120504446", job["error"])
                self.assertIn("(9 byte)", job["error"])
            finally:
                connection.close()
                server.shutdown()
                server.server_close()
                state.print_queue._queue.put(None)

    def test_unpaired_ipp_client_is_logged_with_its_source_ip(self):
        state = GatewayState("Test printer")
        server = GatewayHTTPServer(("127.0.0.1", 0), state)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        connection = http.client.HTTPConnection("127.0.0.1", server.server_port, timeout=5)
        try:
            request = ipp_request(ipp.OP_GET_PRINTER_ATTRIBUTES, 31, [])
            connection.request(
                "POST", "/ipp/print", body=request,
                headers={"Content-Type": "application/ipp"},
            )
            response = connection.getresponse()

            self.assertEqual(response.status, 403)
            self.assertIn("127.0.0.1", state.logs.get_nowait())
        finally:
            connection.close()
            server.shutdown()
            server.server_close()
            state.print_queue._queue.put(None)

    def test_create_job_then_chunked_send_document_finishes_pdf_job(self):
        state = GatewayState("Test printer", paired_clients={"127.0.0.1": "test-client"})
        state.set_next_print_margins(
            "127.0.0.1", (5.0, 8.0, 5.0, 8.0)
        )
        with patch("maz_print.printing.print_document") as print_document:
            server = GatewayHTTPServer(("127.0.0.1", 0), state)
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            connection = http.client.HTTPConnection("127.0.0.1", server.server_port, timeout=5)
            try:
                create_request = ipp_request(
                    ipp.OP_CREATE_JOB,
                    20,
                    [
                        (ipp.TAG_CHARSET, "attributes-charset", b"utf-8"),
                        (ipp.TAG_LANGUAGE, "attributes-natural-language", b"en"),
                        (ipp.TAG_NAME, "job-name", b"Windows document"),
                        (ipp.TAG_ENUM, "orientation-requested", struct.pack(">i", 3)),
                        (ipp.TAG_KEYWORD, "print-color-mode", b"monochrome"),
                    ],
                )
                connection.request(
                    "POST", "/ipp/print", body=create_request,
                    headers={"Content-Type": "application/ipp"},
                )
                response = connection.getresponse()
                create_response = ipp.parse_request(response.read())
                self.assertEqual(create_response.operation, ipp.STATUS_OK)
                job_id = create_response.integer("job-id")
                self.assertEqual(state.print_queue.get_job(job_id).status, "Menunggu dokumen")

                send_request = ipp_request(
                    ipp.OP_SEND_DOCUMENT,
                    21,
                    [
                        (ipp.TAG_CHARSET, "attributes-charset", b"utf-8"),
                        (ipp.TAG_LANGUAGE, "attributes-natural-language", b"en"),
                        (ipp.TAG_INTEGER, "job-id", struct.pack(">i", job_id)),
                        (ipp.TAG_MIME, "document-format", b"application/octet-stream"),
                        (ipp.TAG_BOOLEAN, "last-document", b"\x01"),
                    ],
                    PDF,
                )
                sock = socket.create_connection(("127.0.0.1", server.server_port), timeout=5)
                try:
                    sock.sendall(
                        b"POST /ipp/print HTTP/1.1\r\n"
                        b"Host: 127.0.0.1\r\n"
                        b"Content-Type: application/ipp\r\n"
                        b"Transfer-Encoding: chunked\r\n"
                        b"Connection: close\r\n\r\n"
                    )
                    for offset in range(0, len(send_request), 11):
                        chunk = send_request[offset:offset + 11]
                        sock.sendall(f"{len(chunk):X}\r\n".encode("ascii") + chunk + b"\r\n")
                    sock.sendall(b"0\r\n\r\n")
                    chunked_response = http.client.HTTPResponse(sock)
                    chunked_response.begin()
                    response_body = chunked_response.read()
                    self.assertEqual(chunked_response.status, 200)
                finally:
                    sock.close()

                send_response = ipp.parse_request(response_body)
                self.assertEqual(send_response.operation, ipp.STATUS_OK)
                state.print_queue._queue.join()
                print_document.assert_called_once_with(
                    PDF,
                    "Test printer",
                    "Windows document",
                    3,
                    "monochrome",
                    (5.0, 8.0, 5.0, 8.0),
                    "none",
                )
                self.assertEqual(state.print_queue.get_job(job_id).status, "Selesai")
            finally:
                connection.close()
                server.shutdown()
                server.server_close()
                state.print_queue._queue.put(None)


if __name__ == "__main__":
    unittest.main()
