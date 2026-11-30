from __future__ import annotations

import ipaddress
import json
import math
import queue
import secrets
import socket
import struct
import threading
import time
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Callable

from . import ipp
from .printing import (
    PrintJob,
    PrintQueue,
    describe_document_payload,
    document_filetype,
)
from .protocol import MAX_DOCUMENT_BYTES

PAIR_LIMIT = 5
PAIR_WINDOW_SECONDS = 60
CLIENT_ONLINE_SECONDS = 20
PENDING_MARGIN_TTL_SECONDS = 300
MAX_CUSTOM_MARGIN_MM = 100
CUSTOM_MARGIN_FIELDS = ("left", "top", "right", "bottom")


def _unsupported_ipp_document_message(
    document_format: str, document: bytes
) -> str:
    return (
        f"Format {document_format} berisi {describe_document_payload(document)} "
        f"({len(document)} byte), belum didukung. Maz-Print menerima PDF, "
        "XPS/OXPS, JPEG, PNG, serta format yang dapat dibaca MuPDF melalui IPP."
    )


class GatewayState:
    def __init__(
        self,
        printer_name: str,
        pairing_code: str | None = None,
        paired_clients: dict[str, str] | None = None,
        port: int = 8765,
    ):
        self.printer_name = printer_name
        self.port = port
        self.pairing_code = pairing_code or f"{secrets.randbelow(100_000_000):08d}"
        self.paired_clients = paired_clients or {}
        self.print_queue = PrintQueue(printer_name)
        self.logs: queue.Queue[str] = queue.Queue()
        self._lock = threading.RLock()
        self._pair_attempts: dict[str, list[float]] = {}
        self._pending_jobs: dict[int, PrintJob] = {}
        self._pending_print_margins: dict[
            str, tuple[tuple[float, float, float, float], float]
        ] = {}
        self._client_last_seen: dict[str, tuple[float, float]] = {}

    def log(self, message: str) -> None:
        self.logs.put(message[:300])

    def rotate_code(self) -> str:
        with self._lock:
            self.pairing_code = f"{secrets.randbelow(100_000_000):08d}"
        return self.pairing_code

    def is_paired(self, ip: str) -> bool:
        with self._lock:
            return ip in self.paired_clients

    def record_client_activity(self, ip: str) -> None:
        with self._lock:
            if ip in self.paired_clients:
                self._client_last_seen[ip] = (time.monotonic(), time.time())

    def set_next_print_margins(
        self,
        ip: str,
        margins_mm: tuple[float, float, float, float],
    ) -> None:
        with self._lock:
            if ip not in self.paired_clients:
                raise ValueError("Client belum dipasangkan dengan server.")
            self._pending_print_margins[ip] = (
                margins_mm,
                time.monotonic() + PENDING_MARGIN_TTL_SECONDS,
            )
        self.log(
            f"Margin cetak satu kali disiapkan untuk "
            f"{self.paired_clients.get(ip, ip)}."
        )

    def consume_next_print_margins(
        self, ip: str
    ) -> tuple[float, float, float, float] | None:
        with self._lock:
            pending = self._pending_print_margins.pop(ip, None)
            if not pending or pending[1] <= time.monotonic():
                return None
            return pending[0]

    def get_clients(self) -> list[dict[str, str | bool | float | None]]:
        now = time.monotonic()
        with self._lock:
            clients = []
            for ip, name in sorted(
                self.paired_clients.items(), key=lambda client: str(client[1]).casefold()
            ):
                last_seen = self._client_last_seen.get(ip)
                clients.append({
                    "name": str(name),
                    "ip": ip,
                    "online": bool(
                        last_seen and now - last_seen[0] < CLIENT_ONLINE_SECONDS
                    ),
                    "last_seen": last_seen[1] if last_seen else None,
                })
            return clients

    def pair(self, ip: str, code: str, client_name: str) -> tuple[bool, str]:
        try:
            address = ipaddress.ip_address(ip)
        except ValueError:
            return False, "Alamat client tidak valid."
        if not address.is_private or address.is_loopback or address.is_link_local:
            return False, "Pairing hanya diizinkan dari jaringan lokal privat."
        now = time.monotonic()
        with self._lock:
            attempts = [stamp for stamp in self._pair_attempts.get(ip, []) if now - stamp < PAIR_WINDOW_SECONDS]
            if len(attempts) >= PAIR_LIMIT:
                self._pair_attempts[ip] = attempts
                return False, "Terlalu banyak percobaan. Coba lagi satu menit."
            attempts.append(now)
            self._pair_attempts[ip] = attempts
            if not secrets.compare_digest(code, self.pairing_code):
                return False, "Kode pairing tidak benar."
            self.paired_clients[ip] = client_name[:64] or ip
            self._client_last_seen[ip] = (time.monotonic(), time.time())
        self.log(f"Client {client_name[:64]} ({ip}) berhasil dipasangkan.")
        return True, "Perangkat berhasil dipasangkan."

    def enqueue(
        self,
        name: str,
        ip: str,
        pdf: bytes,
        source: str,
        orientation_requested: int | None = None,
        color_mode: str | None = None,
        custom_margins_mm: tuple[float, float, float, float] | None = None,
        print_scaling: str | None = None,
    ) -> PrintJob:
        job = self.print_queue.enqueue(
            name,
            self.paired_clients.get(ip, ip),
            pdf,
            source,
            orientation_requested,
            color_mode,
            custom_margins_mm,
            print_scaling,
        )
        self.log(f"Pekerjaan #{job.job_id} diterima dari {job.client}: {job.name}.")
        return job

    def create_ipp_job(
        self,
        name: str,
        ip: str,
        orientation_requested: int | None = None,
        color_mode: str | None = None,
        custom_margins_mm: tuple[float, float, float, float] | None = None,
        print_scaling: str | None = None,
    ) -> PrintJob:
        with self._lock:
            job = self.print_queue.reserve(
                name,
                self.paired_clients.get(ip, ip),
                orientation_requested=orientation_requested,
                color_mode=color_mode,
                custom_margins_mm=custom_margins_mm,
                print_scaling=print_scaling,
            )
            self._pending_jobs[job.job_id] = job
        self.log(f"Pekerjaan IPP #{job.job_id} dibuat oleh {job.client}: {job.name}.")
        return job

    def submit_ipp_document(self, job_id: int, ip: str, pdf: bytes) -> PrintJob | None:
        with self._lock:
            self._expire_pending_jobs()
            job = self._pending_jobs.pop(job_id, None)
            if not job or job.client != self.paired_clients.get(ip, ip):
                return None
            self.print_queue.submit_reserved(job, pdf)
        self.log(f"Dokumen IPP diterima untuk pekerjaan #{job_id}.")
        return job

    def fail_ipp_document(self, job_id: int, ip: str, message: str) -> None:
        with self._lock:
            self._expire_pending_jobs()
            job = self._pending_jobs.pop(job_id, None)
            if not job or job.client != self.paired_clients.get(ip, ip):
                return
            self.print_queue.fail_reserved(job, message)
        self.log(f"Pekerjaan IPP #{job_id} gagal: {message}")

    def cancel_job(self, job_id: int) -> bool:
        with self._lock:
            job = self._pending_jobs.pop(job_id, None)
            if job and self.print_queue.cancel(job_id):
                return True
            return self.print_queue.cancel(job_id)

    def _expire_pending_jobs(self) -> None:
        cutoff = time.time() - 120
        expired = [
            job_id for job_id, job in self._pending_jobs.items()
            if job.created_at < cutoff
        ]
        for job_id in expired:
            self.print_queue.cancel(job_id)
            self._pending_jobs.pop(job_id, None)

    def get_jobs(self) -> list[dict[str, str]]:
        with self._lock:
            self._expire_pending_jobs()
        return self.print_queue.snapshot()


class GatewayHTTPServer(ThreadingHTTPServer):
    allow_reuse_address = True
    daemon_threads = True
    request_queue_size = 30

    def __init__(self, address: tuple[str, int], state: GatewayState):
        self.state = state
        super().__init__(address, GatewayHandler)


class GatewayHandler(BaseHTTPRequestHandler):
    server: GatewayHTTPServer
    protocol_version = "HTTP/1.1"
    server_version = "Maz-Print/0.1"
    sys_version = ""

    @property
    def state(self) -> GatewayState:
        return self.server.state

    @property
    def client_ip(self) -> str:
        return self.client_address[0]

    def log_message(self, fmt: str, *args: object) -> None:
        self.state.log(f"{self.client_ip}: {fmt % args}")

    def _content_length(self, maximum: int) -> int | None:
        raw_length = self.headers.get("Content-Length")
        if raw_length is None:
            self._send_text(411, "Content-Length diperlukan.")
            return None
        try:
            length = int(raw_length)
        except ValueError:
            self._send_text(400, "Content-Length tidak valid.")
            return None
        if length < 0 or length > maximum:
            self._send_text(413, "Ukuran permintaan melewati batas.")
            return None
        return length

    def _read_body(self, maximum: int) -> bytes | None:
        transfer_encoding = self.headers.get("Transfer-Encoding", "").strip().lower()
        if transfer_encoding:
            if transfer_encoding != "chunked" or self.headers.get("Content-Length") is not None:
                self._send_text(400, "Transfer-Encoding tidak didukung.")
                return None
            chunks = bytearray()
            while True:
                line = self.rfile.readline(4096)
                if not line.endswith(b"\r\n"):
                    self._send_text(400, "Chunked body tidak valid.")
                    return None
                size_text = line[:-2].split(b";", 1)[0].strip()
                try:
                    size = int(size_text, 16)
                except ValueError:
                    self._send_text(400, "Ukuran chunk tidak valid.")
                    return None
                if size < 0 or len(chunks) + size > maximum:
                    self._send_text(413, "Ukuran permintaan melewati batas.")
                    return None
                if size == 0:
                    trailer_size = 0
                    while True:
                        trailer = self.rfile.readline(4096)
                        trailer_size += len(trailer)
                        if not trailer.endswith(b"\r\n") or trailer_size > 65536:
                            self._send_text(400, "Trailer chunked tidak valid.")
                            return None
                        if trailer == b"\r\n":
                            return bytes(chunks)
                chunk = self.rfile.read(size)
                if len(chunk) != size or self.rfile.read(2) != b"\r\n":
                    self._send_text(400, "Data chunk tidak lengkap.")
                    return None
                chunks.extend(chunk)
        length = self._content_length(maximum)
        if length is None:
            return None
        body = self.rfile.read(length)
        if len(body) != length:
            self._send_text(400, "Body permintaan tidak lengkap.")
            return None
        return body

    def _send_json(self, status: int, value: dict[str, object]) -> None:
        body = json.dumps(value, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _send_text(self, status: int, value: str) -> None:
        body = value.encode("utf-8")
        self.close_connection = True
        self.send_response(status)
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _send_ipp(self, body: bytes) -> None:
        self.send_response(200)
        self.send_header("Content-Type", "application/ipp")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:
        if self.path == "/health":
            return self._send_json(200, {"ok": True, "service": "Maz-Print"})
        if self.path == "/api/status":
            if not self.state.is_paired(self.client_ip):
                return self._send_json(403, {"error": "Perangkat belum dipasangkan."})
            self.state.record_client_activity(self.client_ip)
            return self._send_json(200, {
                "printer": self.state.printer_name,
                "jobs": self.state.get_jobs(),
                "clients": len(self.state.paired_clients),
            })
        self._send_text(404, "Rute tidak ditemukan.")

    def do_POST(self) -> None:
        if self.path == "/api/pair":
            return self._pair()
        if self.path == "/api/print-margins":
            return self._set_print_margins()
        if self.path == "/api/print":
            return self._upload_pdf()
        if self.path == "/ipp/print":
            return self._ipp_request()
        self._send_text(404, "Rute tidak ditemukan.")

    def _pair(self) -> None:
        try:
            address = ipaddress.ip_address(self.client_ip)
        except ValueError:
            return self._send_json(403, {"error": "Alamat client tidak valid."})
        if not address.is_private or address.is_loopback or address.is_link_local:
            return self._send_json(403, {"error": "Pairing hanya diizinkan dari jaringan lokal privat."})
        body = self._read_body(4096)
        if body is None:
            return
        try:
            payload = json.loads(body.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            return self._send_json(400, {"error": "Permintaan pairing tidak valid."})
        if not isinstance(payload, dict):
            return self._send_json(400, {"error": "Permintaan pairing tidak valid."})
        code = str(payload.get("code", ""))
        client_name = str(payload.get("client_name", "Client"))[:64]
        paired, message = self.state.pair(self.client_ip, code, client_name)
        if not paired:
            return self._send_json(403, {"paired": False, "error": message})
        self._send_json(200, {"paired": True, "message": message})

    def _upload_pdf(self) -> None:
        if not self.state.is_paired(self.client_ip):
            return self._send_json(403, {"error": "Client belum dipasangkan dengan server."})
        self.state.record_client_activity(self.client_ip)
        if self.headers.get_content_type() != "application/pdf":
            return self._send_json(415, {"error": "Server hanya menerima dokumen PDF."})
        document = self._read_body(MAX_DOCUMENT_BYTES)
        if document is None:
            return
        name = urllib.parse.unquote(
            self.headers.get("X-Cetakku-Name", "Dokumen.pdf")
        )
        if not document.startswith(b"%PDF-"):
            return self._send_json(400, {"error": "File yang dikirim bukan PDF yang valid."})
        try:
            job = self.state.enqueue(name, self.client_ip, document, "Aplikasi Maz-Print")
        except (ValueError, RuntimeError) as error:
            return self._send_json(400, {"error": str(error)})
        self._send_json(202, {"job_id": job.job_id, "status": job.status})

    def _set_print_margins(self) -> None:
        if not self.state.is_paired(self.client_ip):
            return self._send_json(403, {"error": "Client belum dipasangkan dengan server."})
        body = self._read_body(4096)
        if body is None:
            return
        try:
            payload = json.loads(body.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            return self._send_json(400, {"error": "Pengaturan margin tidak valid."})
        if not isinstance(payload, dict):
            return self._send_json(400, {"error": "Pengaturan margin tidak valid."})
        margins = []
        for field in CUSTOM_MARGIN_FIELDS:
            value = payload.get(field)
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                return self._send_json(400, {"error": f"Margin {field} harus berupa angka dalam mm."})
            margin = float(value)
            if not math.isfinite(margin) or not 0 <= margin <= MAX_CUSTOM_MARGIN_MM:
                return self._send_json(
                    400,
                    {"error": f"Margin {field} harus antara 0 dan {MAX_CUSTOM_MARGIN_MM} mm."},
                )
            margins.append(margin)
        self.state.record_client_activity(self.client_ip)
        self.state.set_next_print_margins(
            self.client_ip,
            (margins[0], margins[1], margins[2], margins[3]),
        )
        self._send_json(
            200,
            {"configured": True, "expires_in_seconds": PENDING_MARGIN_TTL_SECONDS},
        )

    def _ipp_request(self) -> None:
        if not self.state.is_paired(self.client_ip):
            self.state.log(
                f"IPP ditolak: alamat client {self.client_ip} belum dipasangkan."
            )
            return self._send_text(403, "Client belum dipasangkan.")
        self.state.record_client_activity(self.client_ip)
        if self.headers.get_content_type() != "application/ipp":
            return self._send_text(415, "IPP content-type is required.")
        body = self._read_body(MAX_DOCUMENT_BYTES + 65536)
        if body is None:
            return
        try:
            request = ipp.parse_request(body)
        except (ValueError, UnicodeDecodeError, struct.error) as error:
            return self._send_text(400, f"IPP request tidak valid: {error}")
        self.state.log(
            f"IPP operation=0x{request.operation:04x} request={request.request_id} "
            f"document-format={request.text('document-format', 'not-set')} "
            f"document-bytes={len(request.document)}"
        )
        try:
            response = self._dispatch_ipp(request)
        except (ValueError, RuntimeError) as error:
            response = ipp.error_response(request, ipp.STATUS_BAD_REQUEST, str(error))
        self._send_ipp(response)

    def _dispatch_ipp(self, request: ipp.IPPRequest) -> bytes:
        printer_uri = f"ipp://{self.headers.get('Host', 'localhost')}/ipp/print"
        if request.operation == ipp.OP_GET_PRINTER_ATTRIBUTES:
            active = any(job["status"] in ("Menunggu", "Mencetak") for job in self.state.get_jobs())
            return ipp.printer_attributes(
                request, printer_uri, len(self.state.get_jobs()), 4 if active else 3,
                "Mencetak" if active else "Siap menerima pekerjaan."
            )
        if request.operation == ipp.OP_VALIDATE_JOB:
            return self._validate_job(request)
        if request.operation == ipp.OP_PRINT_JOB:
            document_format = request.text("document-format", "application/octet-stream").lower()
            job_name = request.text("job-name", "Cetak dari Windows")
            if not document_filetype(request.document):
                message = _unsupported_ipp_document_message(
                    document_format, request.document
                )
                job = self.state.create_ipp_job(job_name, self.client_ip)
                self.state.fail_ipp_document(job.job_id, self.client_ip, message)
                return ipp.error_response(
                    request,
                    ipp.STATUS_DOCUMENT_FORMAT_NOT_SUPPORTED,
                    message,
                )
            job = self.state.enqueue(
                job_name,
                self.client_ip,
                request.document,
                "Windows IPP",
                _orientation_requested(request),
                _print_color_mode(request),
                self.state.consume_next_print_margins(self.client_ip),
                _print_scaling_requested(request),
            )
            response = ipp.IPPResponse(request)
            response.group(ipp.GROUP_JOB)
            response.integer("job-id", job.job_id)
            response.text("job-uri", ipp.TAG_URI, f"{printer_uri}/jobs/{job.job_id}")
            response.integer("job-state", 3, ipp.TAG_ENUM)
            response.text("job-name", ipp.TAG_NAME, job.name)
            return response.finish()
        if request.operation == ipp.OP_CREATE_JOB:
            document_format = request.text("document-format", "application/pdf").lower()
            if document_format not in (*ipp.DOCUMENT_FORMATS, "application/octet-stream"):
                message = (
                    f"Format {document_format} tidak didukung. "
                    "Gunakan Kirim PDF di Maz-Print Client."
                )
                job = self.state.create_ipp_job(
                    request.text("job-name", "Cetak dari Windows"),
                    self.client_ip,
                )
                self.state.fail_ipp_document(job.job_id, self.client_ip, message)
                return ipp.error_response(
                    request,
                    ipp.STATUS_DOCUMENT_FORMAT_NOT_SUPPORTED,
                    message,
                )
            job_name = request.text("job-name", "Cetak dari Windows")
            job = self.state.create_ipp_job(
                job_name,
                self.client_ip,
                _orientation_requested(request),
                _print_color_mode(request),
                self.state.consume_next_print_margins(self.client_ip),
                _print_scaling_requested(request),
            )
            response = ipp.IPPResponse(request)
            response.group(ipp.GROUP_JOB)
            response.integer("job-id", job.job_id)
            response.text("job-uri", ipp.TAG_URI, f"{printer_uri}/jobs/{job.job_id}")
            response.integer("job-state", 3, ipp.TAG_ENUM)
            response.text("job-name", ipp.TAG_NAME, job.name)
            return response.finish()
        if request.operation == ipp.OP_SEND_DOCUMENT:
            job_id = request.integer("job-id")
            document_format = request.text("document-format", "application/octet-stream").lower()
            if not document_filetype(request.document):
                message = _unsupported_ipp_document_message(
                    document_format, request.document
                )
                self.state.fail_ipp_document(job_id, self.client_ip, message)
                return ipp.error_response(
                    request, ipp.STATUS_DOCUMENT_FORMAT_NOT_SUPPORTED,
                    message
                )
            if not request.boolean("last-document", True):
                message = "Pekerjaan IPP multi-dokumen belum didukung; kirim satu dokumen per pekerjaan."
                self.state.fail_ipp_document(job_id, self.client_ip, message)
                return ipp.error_response(request, ipp.STATUS_BAD_REQUEST, message)
            job = self.state.submit_ipp_document(job_id, self.client_ip, request.document)
            if not job:
                self.state.log(f"IPP Send-Document tidak menemukan job #{job_id} untuk {self.client_ip}.")
                return ipp.error_response(request, ipp.STATUS_NOT_FOUND, "Pekerjaan tidak ditemukan.")
            response = ipp.IPPResponse(request)
            response.group(ipp.GROUP_JOB)
            response.integer("job-id", job.job_id)
            response.integer("job-state", 3, ipp.TAG_ENUM)
            response.text("job-name", ipp.TAG_NAME, job.name)
            return response.finish()
        if request.operation == ipp.OP_GET_JOBS:
            response = ipp.IPPResponse(request)
            for item in self.state.get_jobs():
                response.group(ipp.GROUP_JOB)
                response.integer("job-id", int(item["id"]))
                response.text("job-name", ipp.TAG_NAME, item["name"])
                response.integer("job-state", _ipp_state(item["status"]), ipp.TAG_ENUM)
                response.text("job-originating-user-name", ipp.TAG_NAME, item["client"])
            return response.finish()
        if request.operation == ipp.OP_GET_JOB_ATTRIBUTES:
            job = self.state.print_queue.get_job(request.integer("job-id"))
            if not job:
                return ipp.error_response(request, ipp.STATUS_NOT_FOUND, "Pekerjaan tidak ditemukan.")
            return ipp.job_attributes(request, job.job_id, _ipp_state(job.status), job.name, job.error)
        if request.operation == ipp.OP_CANCEL_JOB:
            if not self.state.cancel_job(request.integer("job-id")):
                return ipp.error_response(request, ipp.STATUS_NOT_FOUND, "Pekerjaan tidak dapat dibatalkan.")
            return ipp.IPPResponse(request).finish()
        return ipp.error_response(
            request, ipp.STATUS_OPERATION_NOT_SUPPORTED, "Operasi IPP belum didukung."
        )

    @staticmethod
    def _validate_job(request: ipp.IPPRequest) -> bytes:
        document_format = request.text("document-format", "application/octet-stream").lower()
        if document_format not in (*ipp.DOCUMENT_FORMATS, "application/octet-stream"):
            return ipp.error_response(
                request, ipp.STATUS_DOCUMENT_FORMAT_NOT_SUPPORTED,
                f"Format {document_format} tidak didukung; kirim PDF, XPS, JPEG, atau PNG."
            )
        return ipp.IPPResponse(request).finish()


def _is_pdf(document: bytes) -> bool:
    return document.startswith(b"%PDF-")


def _orientation_requested(request: ipp.IPPRequest) -> int | None:
    if not request.values("orientation-requested"):
        return None
    orientation = request.integer("orientation-requested", -1)
    if orientation not in (3, 4, 5, 6):
        raise ValueError("Orientasi cetak IPP tidak valid.")
    return orientation


def _print_color_mode(request: ipp.IPPRequest) -> str | None:
    if not request.values("print-color-mode"):
        return None
    color_mode = request.text("print-color-mode").lower()
    if color_mode not in ipp.PRINT_COLOR_MODES:
        raise ValueError("Mode warna IPP tidak didukung.")
    return color_mode


def _print_scaling_requested(request: ipp.IPPRequest) -> str:
    if not request.values("print-scaling"):
        return "none"
    scaling_mode = request.text("print-scaling").lower()
    if scaling_mode not in ipp.PRINT_SCALING_MODES:
        raise ValueError("Mode skala cetak IPP tidak didukung.")
    return "none" if scaling_mode == "auto" else scaling_mode


def _ipp_state(status: str) -> int:
    return {
        "Menunggu": 3,
        "Menunggu dokumen": 3,
        "Mencetak": 5,
        "Selesai": 9,
        "Gagal": 8,
        "Dibatalkan": 7,
    }.get(status, 8)


def local_ipv4_addresses() -> list[str]:
    addresses = set()
    try:
        for result in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            ip = result[4][0]
            if not ip.startswith(("127.", "169.254.")):
                addresses.add(ip)
    except OSError:
        pass
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
            probe.connect(("192.0.2.1", 1))
            address = probe.getsockname()[0]
            if not address.startswith(("127.", "169.254.")):
                addresses.add(address)
    except OSError:
        pass
    return sorted(addresses)


def serve(state: GatewayState, port: int, stop_event: threading.Event) -> GatewayHTTPServer:
    server = GatewayHTTPServer(("0.0.0.0", port), state)
    thread = threading.Thread(target=server.serve_forever, name="Maz-PrintGateway", daemon=True)
    thread.start()
    stop_event.wait()
    server.shutdown()
    server.server_close()
    return server
