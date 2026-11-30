from __future__ import annotations

import ipaddress
import json
import re
import urllib.parse
import urllib.error
import urllib.request
from dataclasses import dataclass

PORT = 8765
MAX_DOCUMENT_BYTES = 50 * 1024 * 1024
PRINTER_QUEUE_NAME = "Maz-Print - Epson L3210"
LEGACY_PRINTER_QUEUE_NAME = "CetakKu - Epson L3210"


class GatewayError(Exception):
    pass


@dataclass(frozen=True)
class HostAddress:
    host: str
    port: int = PORT

    @property
    def base_url(self) -> str:
        return f"http://{self.host}:{self.port}"

    @property
    def ipp_url(self) -> str:
        return f"{self.base_url}/ipp/print"


def parse_host(value: str) -> HostAddress:
    host = value.strip()
    if not host:
        raise ValueError("Masukkan alamat IP laptop server.")
    if "://" in host or "/" in host or ":" in host:
        raise ValueError("Masukkan alamat IP atau nama laptop saja, tanpa http:// atau port.")
    if len(host) > 253 or not re.fullmatch(r"[A-Za-z0-9.-]+", host):
        raise ValueError("Format alamat server tidak valid.")
    try:
        ipaddress.ip_address(host)
    except ValueError:
        if not re.fullmatch(r"(?=.{1,253}$)(?:[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?)(?:\.(?:[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?))*", host):
            raise ValueError("Nama host tidak valid.")
    return HostAddress(host)


def pair_with_host(address: HostAddress, code: str, client_name: str) -> None:
    if not re.fullmatch(r"\d{8}", code.strip()):
        raise ValueError("Kode pairing harus terdiri dari 8 angka.")
    payload = json.dumps({
        "code": code.strip(),
        "client_name": client_name[:64],
    }).encode("utf-8")
    request = urllib.request.Request(
        f"{address.base_url}/api/pair",
        data=payload,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=8) as response:
            result = json.loads(response.read(4096).decode("utf-8"))
    except urllib.error.HTTPError as error:
        message = error.read(2048).decode("utf-8", errors="replace")
        raise GatewayError(message or f"Server menolak pairing ({error.code}).") from error
    except (urllib.error.URLError, TimeoutError) as error:
        raise GatewayError(f"Tidak dapat menghubungi server: {error}") from error
    if not result.get("paired"):
        raise GatewayError("Server tidak mengonfirmasi pairing.")


def set_next_print_margins(
    address: HostAddress,
    margins_mm: tuple[float, float, float, float],
) -> None:
    payload = dict(zip(("left", "top", "right", "bottom"), margins_mm))
    request = urllib.request.Request(
        f"{address.base_url}/api/print-margins",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=8) as response:
            result = json.loads(response.read(4096).decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise GatewayError("Server mengembalikan respons margin yang tidak valid.") from error
    except urllib.error.HTTPError as error:
        message = error.read(2048).decode("utf-8", errors="replace")
        raise GatewayError(message or f"Server menolak margin ({error.code}).") from error
    except (urllib.error.URLError, TimeoutError) as error:
        raise GatewayError(f"Tidak dapat mengatur margin cetak: {error}") from error
    if not isinstance(result, dict) or not result.get("configured"):
        raise GatewayError("Server tidak mengonfirmasi pengaturan margin.")


def submit_pdf(address: HostAddress, name: str, document: bytes) -> str:
    if not 0 < len(document) <= MAX_DOCUMENT_BYTES:
        raise ValueError("Ukuran PDF harus antara 1 byte dan 50 MB.")
    if not document.startswith(b"%PDF-"):
        raise ValueError("Dokumen yang dikirim bukan PDF yang valid.")
    request = urllib.request.Request(
        f"{address.base_url}/api/print",
        data=document,
        headers={
            "Content-Type": "application/pdf",
            "X-Cetakku-Name": urllib.parse.quote(name, safe=""),
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=20) as response:
            result = json.loads(response.read(4096).decode("utf-8"))
    except urllib.error.HTTPError as error:
        message = error.read(2048).decode("utf-8", errors="replace")
        raise GatewayError(message or f"Server menolak pekerjaan ({error.code}).") from error
    except (urllib.error.URLError, TimeoutError) as error:
        raise GatewayError(f"Tidak dapat mengirim pekerjaan: {error}") from error
    job_id = result.get("job_id")
    if not job_id:
        raise GatewayError("Server tidak mengembalikan nomor pekerjaan.")
    return str(job_id)
