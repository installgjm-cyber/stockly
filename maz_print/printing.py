from __future__ import annotations

import ctypes
import os
import queue
import threading
import time
import uuid
from ctypes import wintypes
from dataclasses import dataclass, field
from io import BytesIO
from zipfile import BadZipFile, ZipFile

import pymupdf as fitz
import win32print

from .protocol import MAX_DOCUMENT_BYTES

MAX_PAGES = 300
DM_OUT_BUFFER = 0x00000002
DM_ORIENTATION = 0x00000001
DM_COLOR = 0x00000800
DMORIENT_PORTRAIT = 1
DMORIENT_LANDSCAPE = 2
DMCOLOR_MONOCHROME = 1
DMCOLOR_COLOR = 2


def document_filetype(document: bytes) -> str | None:
    if document.startswith(b"%PDF-"):
        return "pdf"
    if document.startswith(b"\xff\xd8\xff"):
        return "jpeg"
    if document.startswith(b"PK"):
        try:
            with ZipFile(BytesIO(document)) as package:
                parts = {name.casefold() for name in package.namelist()}
        except BadZipFile:
            parts = set()
        if "[content_types].xml" in parts and any(
            name.rsplit("/", 1)[-1] == "fixeddocumentsequence.fdseq"
            for name in parts
        ):
            return "xps"
    try:
        with fitz.open(stream=document) as detected:
            if detected.page_count:
                return "mupdf"
    except fitz.FileDataError:
        pass
    return None


def describe_document_payload(document: bytes) -> str:
    filetype = document_filetype(document)
    if filetype == "pdf":
        return "PDF"
    if filetype == "xps":
        return "XPS/OXPS"
    if filetype == "jpeg":
        return "JPEG"
    if document.startswith((b"RaS2", b"RaS3")):
        return f"PWG Raster ({document[:4].decode('ascii')})"
    if document.startswith(b"UNIRAST"):
        return "URF raster"
    if document.startswith(b") HP-PCL XL;"):
        return "PCL XL"
    if document.startswith(b"\x1b%-12345X"):
        return "PJL/PCL"
    if document.startswith(b"\x1bE"):
        return "PCL"
    if document.startswith(b"%!PS"):
        return "PostScript"
    if document.startswith(b"\x89PNG\r\n\x1a\n"):
        return "PNG"
    if document.startswith((b"II*\x00", b"MM\x00*")):
        return "TIFF"
    if filetype == "mupdf":
        return "dokumen yang dapat dibaca MuPDF"
    if document.startswith(b"PK"):
        return "paket ZIP non-XPS"
    return f"format tidak dikenal (header16={document[:16].hex()})"


@dataclass
class PrintJob:
    job_id: int
    name: str
    client: str
    document: bytes = field(repr=False)
    source: str = "PDF"
    status: str = "Menunggu"
    created_at: float = field(default_factory=time.time)
    error: str = ""
    orientation_requested: int | None = None
    color_mode: str | None = None
    custom_margins_mm: tuple[float, float, float, float] | None = None
    print_scaling: str | None = None


class PrintQueue:
    def __init__(self, printer_name: str):
        self.printer_name = printer_name
        self.jobs: list[PrintJob] = []
        self._queue: queue.Queue[PrintJob | None] = queue.Queue()
        self._lock = threading.Lock()
        self._next_id = 1001
        self._worker = threading.Thread(target=self._work, daemon=True)
        self._worker.start()

    def enqueue(
        self,
        name: str,
        client: str,
        document: bytes,
        source: str = "PDF",
        orientation_requested: int | None = None,
        color_mode: str | None = None,
        custom_margins_mm: tuple[float, float, float, float] | None = None,
        print_scaling: str | None = None,
    ) -> PrintJob:
        if not 0 < len(document) <= MAX_DOCUMENT_BYTES:
            raise ValueError("Ukuran dokumen harus antara 1 byte dan 50 MB.")
        if not document_filetype(document):
            raise ValueError("Dokumen tidak dapat dibaca oleh renderer Maz-Print.")
        job = self.reserve(
            name, client, source, orientation_requested, color_mode,
            custom_margins_mm, print_scaling,
        )
        self.submit_reserved(job, document)
        return job

    def reserve(
        self,
        name: str,
        client: str,
        source: str = "Windows IPP",
        orientation_requested: int | None = None,
        color_mode: str | None = None,
        custom_margins_mm: tuple[float, float, float, float] | None = None,
        print_scaling: str | None = None,
    ) -> PrintJob:
        with self._lock:
            if sum(job.status in ("Menunggu", "Mencetak", "Menunggu dokumen") for job in self.jobs) >= 20:
                raise RuntimeError("Antrean penuh. Tunggu hingga ada pekerjaan selesai.")
            job = PrintJob(
                self._next_id,
                name[:200] or "Cetak dari Windows",
                client[:64],
                b"",
                source,
                "Menunggu dokumen",
                orientation_requested=orientation_requested,
                color_mode=color_mode,
                custom_margins_mm=custom_margins_mm,
                print_scaling=print_scaling,
            )
            self._next_id += 1
            self.jobs.insert(0, job)
            del self.jobs[100:]
        return job

    def submit_reserved(self, job: PrintJob, document: bytes) -> None:
        if not 0 < len(document) <= MAX_DOCUMENT_BYTES:
            raise ValueError("Ukuran dokumen harus antara 1 byte dan 50 MB.")
        if not document_filetype(document):
            raise ValueError("Dokumen tidak dapat dibaca oleh renderer Maz-Print.")
        with self._lock:
            if job not in self.jobs or job.status != "Menunggu dokumen":
                raise ValueError("Pekerjaan sudah dibatalkan atau tidak tersedia.")
            job.document = document
            job.status = "Menunggu"
        self._queue.put(job)

    def fail_reserved(self, job: PrintJob, message: str) -> None:
        with self._lock:
            if job not in self.jobs or job.status != "Menunggu dokumen":
                return
            job.status = "Gagal"
            job.error = message[:250]

    def get_job(self, job_id: int) -> PrintJob | None:
        with self._lock:
            return next((job for job in self.jobs if job.job_id == job_id), None)

    def cancel(self, job_id: int) -> bool:
        with self._lock:
            job = next((item for item in self.jobs if item.job_id == job_id), None)
            if not job or job.status not in ("Menunggu", "Menunggu dokumen"):
                return False
            job.status = "Dibatalkan"
            job.document = b""
            return True

    def snapshot(self) -> list[dict[str, str]]:
        with self._lock:
            return [
                {
                    "id": str(job.job_id),
                    "name": job.name,
                    "client": job.client,
                    "status": job.status,
                    "source": job.source,
                    "error": job.error,
                }
                for job in self.jobs[:30]
            ]

    def _work(self) -> None:
        while True:
            job = self._queue.get()
            if job is None:
                self._queue.task_done()
                return
            with self._lock:
                if job.status == "Dibatalkan":
                    self._queue.task_done()
                    continue
                job.status = "Mencetak"
            try:
                print_document(
                    job.document,
                    self.printer_name,
                    job.name,
                    job.orientation_requested,
                    job.color_mode,
                    job.custom_margins_mm,
                    job.print_scaling,
                )
                with self._lock:
                    job.status = "Selesai"
                    job.document = b""
            except Exception as error:
                with self._lock:
                    job.status = "Gagal"
                    job.error = str(error)[:250]
                    job.document = b""
            finally:
                self._queue.task_done()


def installed_printers() -> list[str]:
    flags = win32print.PRINTER_ENUM_LOCAL | win32print.PRINTER_ENUM_CONNECTIONS
    return sorted({item["pPrinterName"] for item in win32print.EnumPrinters(flags, None, 2)})


class DOCINFOW(ctypes.Structure):
    _fields_ = [
        ("cbSize", ctypes.c_int),
        ("lpszDocName", ctypes.c_wchar_p),
        ("lpszOutput", ctypes.c_wchar_p),
        ("lpszDatatype", ctypes.c_wchar_p),
        ("fwType", ctypes.c_uint),
    ]


class DEVMODEWPrintSettings(ctypes.Structure):
    _fields_ = [
        ("device_name", wintypes.WCHAR * 32),
        ("spec_version", wintypes.WORD),
        ("driver_version", wintypes.WORD),
        ("size", wintypes.WORD),
        ("driver_extra", wintypes.WORD),
        ("fields", wintypes.DWORD),
        ("orientation", ctypes.c_short),
        ("paper_size", ctypes.c_short),
        ("paper_length", ctypes.c_short),
        ("paper_width", ctypes.c_short),
        ("scale", ctypes.c_short),
        ("copies", ctypes.c_short),
        ("default_source", ctypes.c_short),
        ("print_quality", ctypes.c_short),
        ("color", ctypes.c_short),
    ]


class BITMAPINFOHEADER(ctypes.Structure):
    _fields_ = [
        ("biSize", ctypes.c_uint32),
        ("biWidth", ctypes.c_int32),
        ("biHeight", ctypes.c_int32),
        ("biPlanes", ctypes.c_uint16),
        ("biBitCount", ctypes.c_uint16),
        ("biCompression", ctypes.c_uint32),
        ("biSizeImage", ctypes.c_uint32),
        ("biXPelsPerMeter", ctypes.c_int32),
        ("biYPelsPerMeter", ctypes.c_int32),
        ("biClrUsed", ctypes.c_uint32),
        ("biClrImportant", ctypes.c_uint32),
    ]


class BITMAPINFO(ctypes.Structure):
    _fields_ = [("bmiHeader", BITMAPINFOHEADER), ("bmiColors", ctypes.c_uint32 * 3)]


def _gdi_error(action: str) -> OSError:
    error = ctypes.get_last_error()
    return OSError(error, f"{action} gagal (kode Windows {error}).")


def _printer_devmode(
    printer_name: str, landscape: bool, color_mode: str | None
) -> ctypes.Array:
    winspool = ctypes.WinDLL("winspool.drv", use_last_error=True)
    winspool.OpenPrinterW.argtypes = [
        wintypes.LPCWSTR,
        ctypes.POINTER(wintypes.HANDLE),
        ctypes.c_void_p,
    ]
    winspool.OpenPrinterW.restype = wintypes.BOOL
    winspool.ClosePrinter.argtypes = [wintypes.HANDLE]
    winspool.ClosePrinter.restype = wintypes.BOOL
    winspool.DocumentPropertiesW.argtypes = [
        wintypes.HWND,
        wintypes.HANDLE,
        wintypes.LPWSTR,
        ctypes.c_void_p,
        ctypes.c_void_p,
        wintypes.DWORD,
    ]
    winspool.DocumentPropertiesW.restype = wintypes.LONG

    printer_handle = wintypes.HANDLE()
    if not winspool.OpenPrinterW(printer_name, ctypes.byref(printer_handle), None):
        raise _gdi_error("Membuka konfigurasi printer")
    try:
        buffer_size = winspool.DocumentPropertiesW(
            None, printer_handle, printer_name, None, None, 0
        )
        if buffer_size < ctypes.sizeof(DEVMODEWPrintSettings):
            raise RuntimeError(
                f"Driver printer tidak memberikan konfigurasi DEVMODE yang valid ({buffer_size} byte)."
            )
        devmode_buffer = ctypes.create_string_buffer(buffer_size)
        result = winspool.DocumentPropertiesW(
            None,
            printer_handle,
            printer_name,
            ctypes.cast(devmode_buffer, ctypes.c_void_p),
            None,
            DM_OUT_BUFFER,
        )
        if result != 1:
            raise RuntimeError(
                f"Driver printer gagal membaca konfigurasi cetak (DocumentProperties: {result})."
            )
        _apply_devmode_orientation(devmode_buffer, landscape)
        _apply_devmode_color(devmode_buffer, color_mode)
        return devmode_buffer
    finally:
        winspool.ClosePrinter(printer_handle)


def _apply_devmode_orientation(devmode_buffer: ctypes.Array, landscape: bool) -> None:
    if ctypes.sizeof(devmode_buffer) < ctypes.sizeof(DEVMODEWPrintSettings):
        raise ValueError("Buffer DEVMODE terlalu kecil untuk mengatur orientasi.")
    devmode = ctypes.cast(
        devmode_buffer, ctypes.POINTER(DEVMODEWPrintSettings)
    ).contents
    devmode.fields |= DM_ORIENTATION
    devmode.orientation = DMORIENT_LANDSCAPE if landscape else DMORIENT_PORTRAIT


def _apply_devmode_color(
    devmode_buffer: ctypes.Array, color_mode: str | None
) -> None:
    if color_mode not in ("color", "monochrome"):
        return
    if ctypes.sizeof(devmode_buffer) < ctypes.sizeof(DEVMODEWPrintSettings):
        raise ValueError("Buffer DEVMODE terlalu kecil untuk mengatur warna.")
    devmode = ctypes.cast(
        devmode_buffer, ctypes.POINTER(DEVMODEWPrintSettings)
    ).contents
    devmode.fields |= DM_COLOR
    devmode.color = (
        DMCOLOR_COLOR if color_mode == "color" else DMCOLOR_MONOCHROME
    )


def _landscape_for_page(
    page_width: float,
    page_height: float,
    orientation_requested: int | None,
) -> bool:
    if orientation_requested in (3, 6):
        return False
    if orientation_requested in (4, 5):
        return True
    return page_width > page_height


def _render_page_to_dc(
    hdc: int,
    page: fitz.Page,
    custom_margins_mm: tuple[float, float, float, float] | None = None,
    print_scaling: str = "fit",
) -> None:
    gdi32 = ctypes.WinDLL("gdi32", use_last_error=True)
    gdi32.GetDeviceCaps.argtypes = [ctypes.c_void_p, ctypes.c_int]
    gdi32.GetDeviceCaps.restype = ctypes.c_int
    printable_width = gdi32.GetDeviceCaps(hdc, 8)
    printable_height = gdi32.GetDeviceCaps(hdc, 10)
    offset_x = gdi32.GetDeviceCaps(hdc, 112)
    offset_y = gdi32.GetDeviceCaps(hdc, 113)
    dpi_x = gdi32.GetDeviceCaps(hdc, 88)
    dpi_y = gdi32.GetDeviceCaps(hdc, 90)
    physical_width = gdi32.GetDeviceCaps(hdc, 110)
    physical_height = gdi32.GetDeviceCaps(hdc, 111)
    if min(printable_width, printable_height, dpi_x, dpi_y) <= 0:
        raise _gdi_error("Membaca area cetak")

    scale = min(dpi_x, dpi_y, 300) / 72
    pixmap = page.get_pixmap(matrix=fitz.Matrix(scale, scale), colorspace=fitz.csRGB, alpha=False)
    source_width, source_height = pixmap.width, pixmap.height
    if source_width * source_height > 20_000_000:
        raise ValueError("Ukuran halaman PDF terlalu besar untuk dicetak.")
    row_bytes = (source_width * 3 + 3) & ~3
    rgb = pixmap.samples
    pixels = bytearray(row_bytes * source_height)
    for source_y in range(source_height):
        source_row = source_y * source_width * 3
        target_row = source_y * row_bytes
        for source_x in range(source_width):
            src = source_row + source_x * 3
            dst = target_row + source_x * 3
            pixels[dst] = rgb[src + 2]
            pixels[dst + 1] = rgb[src + 1]
            pixels[dst + 2] = rgb[src]

    page_width = page.rect.width
    page_height = page.rect.height
    (
        destination_x,
        destination_y,
        destination_width,
        destination_height,
    ) = _destination_rect(
        page_width,
        page_height,
        printable_width,
        printable_height,
        offset_x,
        offset_y,
        physical_width,
        physical_height,
        dpi_x,
        dpi_y,
        custom_margins_mm,
        print_scaling,
    )
    bmi = BITMAPINFO()
    bmi.bmiHeader = BITMAPINFOHEADER(
        ctypes.sizeof(BITMAPINFOHEADER), source_width, -source_height, 1, 24, 0,
        len(pixels), 0, 0, 0, 0
    )
    gdi32.StretchDIBits.argtypes = [
        ctypes.c_void_p, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
        ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_void_p,
        ctypes.POINTER(BITMAPINFO), ctypes.c_uint, ctypes.c_uint,
    ]
    gdi32.StretchDIBits.restype = ctypes.c_int
    saved_dc = 0
    if custom_margins_mm is not None and print_scaling == "none":
        bounds = _target_rect(
            printable_width,
            printable_height,
            offset_x,
            offset_y,
            physical_width,
            physical_height,
            dpi_x,
            dpi_y,
            custom_margins_mm,
        )
        gdi32.SaveDC.argtypes = [ctypes.c_void_p]
        gdi32.SaveDC.restype = ctypes.c_int
        gdi32.IntersectClipRect.argtypes = [
            ctypes.c_void_p, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int
        ]
        gdi32.IntersectClipRect.restype = ctypes.c_int
        gdi32.RestoreDC.argtypes = [ctypes.c_void_p, ctypes.c_int]
        gdi32.RestoreDC.restype = ctypes.c_bool
        saved_dc = gdi32.SaveDC(hdc)
        if not saved_dc:
            raise _gdi_error("Menyimpan area cetak")
        if gdi32.IntersectClipRect(hdc, *bounds) == 0:
            gdi32.RestoreDC(hdc, saved_dc)
            raise _gdi_error("Mengatur margin cetak")
    try:
        result = gdi32.StretchDIBits(
            hdc, destination_x, destination_y, destination_width, destination_height,
            0, 0, source_width, source_height,
            ctypes.cast((ctypes.c_ubyte * len(pixels)).from_buffer(pixels), ctypes.c_void_p),
            ctypes.byref(bmi), 0, 0x00CC0020
        )
    finally:
        if saved_dc and not gdi32.RestoreDC(hdc, saved_dc):
            raise _gdi_error("Memulihkan area cetak")
    if result == 0 or result == -1:
        raise _gdi_error("Mengirim halaman ke driver printer")


def _destination_rect(
    page_width: float,
    page_height: float,
    printable_width: int,
    printable_height: int,
    offset_x: int,
    offset_y: int,
    physical_width: int,
    physical_height: int,
    dpi_x: int,
    dpi_y: int,
    custom_margins_mm: tuple[float, float, float, float] | None,
    print_scaling: str = "fit",
) -> tuple[int, int, int, int]:
    left, top, right, bottom = _target_rect(
        printable_width,
        printable_height,
        offset_x,
        offset_y,
        physical_width,
        physical_height,
        dpi_x,
        dpi_y,
        custom_margins_mm,
    )
    target_width = right - left
    target_height = bottom - top
    if print_scaling == "none":
        destination_width = max(1, round(page_width * dpi_x / 72))
        destination_height = max(1, round(page_height * dpi_y / 72))
        destination_x = left + max(0, (target_width - destination_width) // 2)
        destination_y = top + max(0, (target_height - destination_height) // 2)
        return (
            destination_x,
            destination_y,
            destination_width,
            destination_height,
        )
    fit_scale = min(target_width / page_width, target_height / page_height)
    destination_width = max(1, int(page_width * fit_scale))
    destination_height = max(1, int(page_height * fit_scale))
    destination_x = left + max(0, (target_width - destination_width) // 2)
    destination_y = top + max(0, (target_height - destination_height) // 2)
    return (
        destination_x,
        destination_y,
        destination_width,
        destination_height,
    )


def _target_rect(
    printable_width: int,
    printable_height: int,
    offset_x: int,
    offset_y: int,
    physical_width: int,
    physical_height: int,
    dpi_x: int,
    dpi_y: int,
    custom_margins_mm: tuple[float, float, float, float] | None,
) -> tuple[int, int, int, int]:
    left = offset_x
    top = offset_y
    right = offset_x + printable_width
    bottom = offset_y + printable_height
    if custom_margins_mm is not None:
        if physical_width <= 0 or physical_height <= 0:
            raise RuntimeError("Ukuran fisik kertas tidak tersedia dari driver printer.")
        margin_left, margin_top, margin_right, margin_bottom = custom_margins_mm
        left = max(left, round(margin_left * dpi_x / 25.4))
        top = max(top, round(margin_top * dpi_y / 25.4))
        right = min(
            right, physical_width - round(margin_right * dpi_x / 25.4)
        )
        bottom = min(
            bottom, physical_height - round(margin_bottom * dpi_y / 25.4)
        )
    if right <= left or bottom <= top:
        raise ValueError("Margin yang dipilih lebih besar dari area cetak kertas.")
    return left, top, right, bottom


def print_document(
    document: bytes,
    printer_name: str,
    job_name: str,
    orientation_requested: int | None = None,
    color_mode: str | None = None,
    custom_margins_mm: tuple[float, float, float, float] | None = None,
    print_scaling: str | None = None,
) -> None:
    if os.name != "nt":
        raise RuntimeError("Pencetakan hanya didukung pada Windows.")
    if printer_name not in installed_printers():
        raise RuntimeError(f"Printer '{printer_name}' tidak terpasang atau tidak tersedia di laptop server.")
    try:
        filetype = document_filetype(document)
        if filetype is None:
            raise ValueError("Format dokumen tidak didukung atau tidak valid.")
        if filetype == "mupdf":
            document_file = fitz.open(stream=document)
        else:
            document_file = fitz.open(stream=document, filetype=filetype)
    except Exception as error:
        raise ValueError(f"Dokumen cetak tidak dapat dibuka: {error}") from error
    if document_file.page_count < 1 or document_file.page_count > MAX_PAGES:
        document_file.close()
        raise ValueError(f"Dokumen harus berisi 1 hingga {MAX_PAGES} halaman.")

    first_page = document_file[0].rect
    landscape = _landscape_for_page(
        first_page.width, first_page.height, orientation_requested
    )

    try:
        devmode_buffer = _printer_devmode(printer_name, landscape, color_mode)
    except (OSError, RuntimeError, ValueError):
        document_file.close()
        raise
    gdi32 = ctypes.WinDLL("gdi32", use_last_error=True)
    gdi32.CreateDCW.argtypes = [
        ctypes.c_wchar_p, ctypes.c_wchar_p, ctypes.c_wchar_p, ctypes.c_void_p
    ]
    gdi32.CreateDCW.restype = ctypes.c_void_p
    gdi32.StartDocW.argtypes = [ctypes.c_void_p, ctypes.POINTER(DOCINFOW)]
    gdi32.StartDocW.restype = ctypes.c_int
    gdi32.StartPage.argtypes = [ctypes.c_void_p]
    gdi32.StartPage.restype = ctypes.c_int
    gdi32.EndPage.argtypes = [ctypes.c_void_p]
    gdi32.EndPage.restype = ctypes.c_int
    gdi32.EndDoc.argtypes = [ctypes.c_void_p]
    gdi32.EndDoc.restype = ctypes.c_int
    gdi32.AbortDoc.argtypes = [ctypes.c_void_p]
    gdi32.AbortDoc.restype = ctypes.c_int
    gdi32.DeleteDC.argtypes = [ctypes.c_void_p]
    gdi32.DeleteDC.restype = ctypes.c_bool
    hdc = gdi32.CreateDCW(
        None, printer_name, None, ctypes.cast(devmode_buffer, ctypes.c_void_p)
    )
    if not hdc:
        document_file.close()
        raise _gdi_error("Membuka printer")
    doc_started = False
    try:
        info = DOCINFOW(ctypes.sizeof(DOCINFOW), job_name[:200], None, None, 0)
        if gdi32.StartDocW(hdc, ctypes.byref(info)) <= 0:
            raise _gdi_error("Memulai pekerjaan cetak")
        doc_started = True
        for page in document_file:
            if gdi32.StartPage(hdc) <= 0:
                raise _gdi_error("Memulai halaman cetak")
            _render_page_to_dc(
                hdc,
                page,
                custom_margins_mm,
                print_scaling or "fit",
            )
            if gdi32.EndPage(hdc) <= 0:
                raise _gdi_error("Mengakhiri halaman cetak")
        if gdi32.EndDoc(hdc) <= 0:
            raise _gdi_error("Mengirim pekerjaan cetak")
        doc_started = False
    except Exception:
        if doc_started:
            gdi32.AbortDoc(hdc)
        raise
    finally:
        gdi32.DeleteDC(hdc)
        document_file.close()
