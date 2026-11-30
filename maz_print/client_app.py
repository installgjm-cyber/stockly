from __future__ import annotations

import ctypes
import argparse
import json
import math
import os
import socket
import subprocess
import threading
import tkinter as tk
import urllib.error
import urllib.request
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from zeroconf import Error as ZeroconfError

from .documents import SUPPORTED_EXTENSIONS, convert_to_pdf
from .discovery import DiscoveredServer, discover_servers
from .protocol import (
    GatewayError,
    HostAddress,
    LEGACY_PRINTER_QUEUE_NAME,
    PRINTER_QUEUE_NAME,
    pair_with_host,
    parse_host,
    set_next_print_margins,
    submit_pdf,
)
from .startup import (
    disable_autostart,
    enable_autostart,
    is_autostart_enabled,
    migrate_legacy_autostart,
)
from .tray import app_asset_path, app_logo_photo, create_tray

APP_TITLE = "Maz-Print Client"
APP_ID = "MazPrintClient"
LEGACY_APP_ID = "CetakKuClient"
EXECUTABLE_NAME = "Maz-Print-Client.exe"
CONFIG_DIR = Path(os.environ.get("APPDATA", Path.home())) / "Maz-Print"
CONFIG_FILE = CONFIG_DIR / "client.json"
LEGACY_CONFIG_FILE = Path(os.environ.get("APPDATA", Path.home())) / "CetakKu" / "client.json"


def load_config() -> dict:
    config_file = CONFIG_FILE if CONFIG_FILE.exists() else LEGACY_CONFIG_FILE
    if not config_file.exists():
        return {}
    try:
        value = json.loads(config_file.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise RuntimeError(f"Konfigurasi client tidak dapat dibaca: {error}") from error
    if not isinstance(value, dict):
        raise RuntimeError("Format konfigurasi client tidak valid.")
    if config_file == LEGACY_CONFIG_FILE:
        save_config(value)
    return value


def save_config(value: dict) -> None:
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    temporary = CONFIG_FILE.with_suffix(".tmp")
    temporary.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8")
    temporary.replace(CONFIG_FILE)


def is_admin() -> bool:
    try:
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except (AttributeError, OSError):
        return False


def powershell_quote(value: str) -> str:
    return "'" + value.replace("'", "''") + "'"


def install_ipp_printer(address: HostAddress) -> tuple[bool, str]:
    if os.name != "nt":
        return False, "Pemasangan printer jaringan hanya didukung pada Windows."
    if not is_admin():
        return False, "Jalankan Maz-Print Client dengan klik kanan → Run as administrator untuk memasang printer."
    name = powershell_quote(PRINTER_QUEUE_NAME)
    legacy_name = powershell_quote(LEGACY_PRINTER_QUEUE_NAME)
    url = powershell_quote(address.ipp_url)
    script = (
        "$ErrorActionPreference='Stop'; "
        "$cmd=Get-Command Add-Printer -ErrorAction SilentlyContinue; "
        "if (-not $cmd -or -not $cmd.Parameters.ContainsKey('IppURL')) { "
        "Write-Output 'IPPURL_UNAVAILABLE'; exit 0 }; "
        f"$existing=Get-Printer -Name {name} -ErrorAction SilentlyContinue; "
        "if (-not $existing) { "
        f"Add-Printer -Name {name} -IppURL {url}; "
        "}; "
        f"$legacy=Get-Printer -Name {legacy_name} -ErrorAction SilentlyContinue; "
        "if ($legacy) { Remove-Printer -Name $legacy.Name }; "
        "if ($existing) { Write-Output 'PRINTER_EXISTS'; exit 0 }; "
        "Write-Output 'PRINTER_ADDED'"
    )
    result = subprocess.run(
        ["powershell.exe", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-Command", script],
        capture_output=True,
        text=True,
        timeout=90,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        check=False,
    )
    if result.returncode:
        details = (result.stderr or result.stdout).strip()
        return False, details or f"PowerShell gagal (kode {result.returncode})."
    if "IPPURL_UNAVAILABLE" in result.stdout:
        return False, (
            "Windows ini tidak menyediakan pemasangan IPP otomatis. Maz-Print Client membuka "
            "pengaturan printer agar Anda dapat mencoba menambah printer melalui URL IPP.\n\n"
            f"URL: {address.ipp_url}\n\n"
            "Pada dialog Add Printer, gunakan opsi printer melalui URL/Internet, bukan alamat "
            "printer bersama SMB. Jika Windows tidak menerima URL ini, gunakan Kirim PDF dari "
            "aplikasi Maz-Print pada perangkat ini."
        )
    if "PRINTER_EXISTS" in result.stdout:
        return True, "Printer Maz-Print sudah terpasang di Windows."
    return True, "Printer Maz-Print berhasil dipasang. Pilih printer ini dari dialog Print aplikasi Windows."


def remove_ipp_printer() -> tuple[bool, str]:
    if not is_admin():
        return False, "Jalankan Maz-Print Client sebagai administrator untuk menghapus printer."
    name = powershell_quote(PRINTER_QUEUE_NAME)
    legacy_name = powershell_quote(LEGACY_PRINTER_QUEUE_NAME)
    script = (
        "$ErrorActionPreference='Stop'; "
        f"$existing=Get-Printer -Name {name} -ErrorAction SilentlyContinue; "
        "if ($existing) { Remove-Printer -Name $existing.Name }; "
        f"$legacy=Get-Printer -Name {legacy_name} -ErrorAction SilentlyContinue; "
        "if ($legacy) { Remove-Printer -Name $legacy.Name }; "
        "Write-Output 'PRINTER_REMOVED'"
    )
    result = subprocess.run(
        ["powershell.exe", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-Command", script],
        capture_output=True,
        text=True,
        timeout=60,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        check=False,
    )
    if result.returncode:
        details = (result.stderr or result.stdout).strip()
        return False, details or f"PowerShell gagal (kode {result.returncode})."
    return True, "Printer Maz-Print dihapus dari Windows."


def fetch_status(address: HostAddress) -> dict:
    request = urllib.request.Request(f"{address.base_url}/api/status", method="GET")
    try:
        with urllib.request.urlopen(request, timeout=5) as response:
            return json.loads(response.read(64 * 1024).decode("utf-8"))
    except urllib.error.HTTPError as error:
        details = error.read(2048).decode("utf-8", errors="replace")
        raise GatewayError(details or f"Server menolak permintaan ({error.code}).") from error
    except (urllib.error.URLError, TimeoutError) as error:
        raise GatewayError(f"Tidak dapat membaca status server: {error}") from error


class ClientApp:
    def __init__(self, root: tk.Tk, background: bool = False):
        self.root = root
        self.root.title(APP_TITLE)
        self.root.iconbitmap(str(app_asset_path("Logo.ico")))
        self.root.geometry("680x535")
        self.root.minsize(580, 475)
        self.root.configure(bg="#f4f6fb")
        self.config = load_config()
        self.background = background
        self._discovering_servers = False
        self.host_var = tk.StringVar(value=self.config.get("host", ""))
        self.code_var = tk.StringVar()
        self.status_var = tk.StringVar(value="Belum terhubung")
        selected_document = self.config.get(
            "selected_document", self.config.get("selected_pdf", "")
        )
        self.selected_document = tk.StringVar(
            value=selected_document or "Belum ada dokumen dipilih"
        )
        self.printer_status = tk.StringVar(value="Printer Windows belum diperiksa")
        saved_margins = self.config.get("print_margins_mm", {})
        if not isinstance(saved_margins, dict):
            saved_margins = {}
        self.margin_vars = {
            field: tk.StringVar(value=str(saved_margins.get(field, "0")))
            for field in ("left", "top", "right", "bottom")
        }
        self.legacy_autostart_enabled = is_autostart_enabled(LEGACY_APP_ID)
        self.autostart_var = tk.BooleanVar(
            value=is_autostart_enabled(APP_ID) or self.legacy_autostart_enabled
        )
        self._build_ui()
        self.tray_icon = create_tray(
            APP_TITLE,
            show=lambda: self.root.after(0, self.show_window),
            quit_app=lambda: self.root.after(0, self.quit_app),
        )
        self.tray_icon.run_detached()
        self.root.protocol("WM_DELETE_WINDOW", self.close)
        if self.legacy_autostart_enabled:
            self.root.after(200, self.migrate_legacy_startup)
        if self.background:
            self.root.withdraw()
        self.root.after(5000, self._refresh_status)

    def _build_ui(self) -> None:
        style = ttk.Style()
        style.theme_use("clam")
        style.configure("TFrame", background="#f4f6fb")
        style.configure("Card.TFrame", background="#ffffff")
        style.configure("TLabel", background="#f4f6fb", foreground="#243247", font=("Segoe UI", 10))
        style.configure("Title.TLabel", font=("Segoe UI", 19, "bold"))
        style.configure("Muted.TLabel", foreground="#778397", font=("Segoe UI", 9))
        style.configure("Card.TLabel", background="#ffffff", foreground="#243247", font=("Segoe UI", 10))
        style.configure("CardTitle.TLabel", background="#ffffff", foreground="#243247", font=("Segoe UI", 12, "bold"))
        style.configure("Primary.TButton", font=("Segoe UI", 10, "bold"), padding=(12, 8))
        style.configure("TButton", padding=(9, 6))

        outer = ttk.Frame(self.root, padding=22)
        outer.pack(fill="both", expand=True)
        header = ttk.Frame(outer)
        header.pack(fill="x", pady=(0, 15))
        self.logo_image = app_logo_photo(self.root, 52)
        tk.Label(header, image=self.logo_image, bg="#f4f6fb").pack(side="left", padx=(0, 12))
        heading = ttk.Frame(header)
        heading.pack(side="left", fill="x", expand=True)
        ttk.Label(heading, text="Maz-Print Client", style="Title.TLabel").pack(anchor="w")
        ttk.Label(
            heading,
            text="Hubungkan laptop ini ke printer USB yang dibagikan oleh laptop server.",
            style="Muted.TLabel",
        ).pack(anchor="w", pady=(5, 0))

        pairing = ttk.Frame(outer, style="Card.TFrame", padding=16)
        pairing.pack(fill="x", pady=(0, 12))
        ttk.Label(pairing, text="Sambungkan ke server", style="CardTitle.TLabel").grid(row=0, column=0, columnspan=3, sticky="w")
        ttk.Label(pairing, text="Alamat IP / nama laptop server", style="Card.TLabel").grid(row=1, column=0, sticky="w", pady=(12, 5))
        ttk.Entry(pairing, textvariable=self.host_var, width=28).grid(row=2, column=0, sticky="ew")
        ttk.Label(pairing, text="Kode 8 angka", style="Card.TLabel").grid(row=1, column=1, sticky="w", padx=(10, 0), pady=(12, 5))
        ttk.Entry(pairing, textvariable=self.code_var, width=13, show="•").grid(row=2, column=1, sticky="ew", padx=(10, 0))
        ttk.Button(pairing, text="Cari server", command=self.discover_server).grid(row=1, column=2, sticky="w", padx=(10, 0), pady=(12, 5))
        ttk.Button(pairing, text="Hubungkan", style="Primary.TButton", command=self.pair).grid(row=2, column=2, padx=(10, 0))
        ttk.Label(pairing, textvariable=self.status_var, style="Muted.TLabel").grid(row=3, column=0, columnspan=3, sticky="w", pady=(10, 0))
        pairing.columnconfigure(0, weight=1)

        sections = ttk.Notebook(outer)
        sections.pack(fill="both", expand=True)

        upload = ttk.Frame(sections, style="Card.TFrame", padding=16)
        sections.add(upload, text="Kirim dokumen")
        ttk.Label(upload, text="Kirim dokumen untuk dicetak", style="CardTitle.TLabel").grid(row=0, column=0, columnspan=2, sticky="w")
        ttk.Label(
            upload,
            text="PDF, DOCX, XLSX, CSV, JPG, JPEG · maksimal 50 MB. Microsoft Office diperlukan untuk DOCX/XLSX/CSV.",
            style="Muted.TLabel",
            wraplength=530,
        ).grid(row=1, column=0, columnspan=2, sticky="w", pady=(5, 11))
        ttk.Button(upload, text="Pilih dokumen…", command=self.choose_document).grid(row=2, column=0, sticky="w")
        ttk.Button(upload, text="Kirim untuk dicetak", style="Primary.TButton", command=self.send_document).grid(row=2, column=1, sticky="e")
        ttk.Label(upload, textvariable=self.selected_document, style="Muted.TLabel", wraplength=530).grid(row=3, column=0, columnspan=2, sticky="w", pady=(10, 0))
        upload.columnconfigure(0, weight=1)
        upload.columnconfigure(1, weight=1)

        startup = ttk.Frame(sections, style="Card.TFrame", padding=(16, 11))
        sections.add(startup, text="Otomatis")
        ttk.Checkbutton(
            startup,
            text="Jalankan otomatis saat login Windows dan tetap di system tray",
            variable=self.autostart_var,
            command=self.toggle_autostart,
        ).pack(anchor="w")
        ttk.Label(
            startup,
            text="Tutup jendela untuk menyembunyikan aplikasi. Klik ikon Maz-Print di system tray untuk membukanya kembali.",
            style="Muted.TLabel",
            wraplength=560,
        ).pack(anchor="w", pady=(5, 0))

        printer = ttk.Frame(sections, style="Card.TFrame", padding=16)
        sections.add(printer, text="Printer Windows")
        ttk.Label(printer, text="Cetak dari aplikasi Windows", style="CardTitle.TLabel").grid(row=0, column=0, columnspan=2, sticky="w")
        ttk.Label(
            printer,
            text="Pasang antrean IPP Maz-Print agar printer muncul pada dialog Print. Instalasi memerlukan administrator.",
            style="Muted.TLabel",
            wraplength=560,
        ).grid(row=1, column=0, columnspan=2, sticky="w", pady=(5, 10))
        ttk.Button(printer, text="Pasang printer IPP", command=self.install_printer).grid(row=2, column=0, sticky="w")
        ttk.Button(printer, text="Hapus printer", command=self.remove_printer).grid(row=2, column=1, sticky="w", padx=(8, 0))
        ttk.Label(printer, textvariable=self.printer_status, style="Muted.TLabel").grid(row=3, column=0, columnspan=2, sticky="w", pady=(9, 0))

        margins = ttk.Frame(sections, style="Card.TFrame", padding=16)
        sections.add(margins, text="Margin cetak")
        ttk.Label(
            margins,
            text="Atur margin untuk satu pekerjaan cetak Windows berikutnya",
            style="CardTitle.TLabel",
        ).grid(row=0, column=0, columnspan=4, sticky="w")
        ttk.Label(
            margins,
            text="Nilai 0–100 mm diukur dari tepi kertas. Berlaku untuk job IPP berikutnya dari laptop ini (5 menit) dan mengikuti ukuran kertas aktif di Server. Ukuran dokumen dicetak 100%; margin atau batas printer dapat memotong tepi halaman.",
            style="Muted.TLabel",
            wraplength=560,
        ).grid(row=1, column=0, columnspan=4, sticky="w", pady=(5, 12))
        for column, field in enumerate(("left", "top", "right", "bottom")):
            ttk.Label(
                margins,
                text={"left": "Kiri", "top": "Atas", "right": "Kanan", "bottom": "Bawah"}[field],
                style="Card.TLabel",
            ).grid(row=2, column=column, sticky="w", padx=(0, 8))
            ttk.Entry(
                margins, textvariable=self.margin_vars[field], width=10
            ).grid(row=3, column=column, sticky="ew", padx=(0, 8))
            margins.columnconfigure(column, weight=1)
        ttk.Button(
            margins,
            text="Gunakan untuk cetakan berikutnya",
            style="Primary.TButton",
            command=self.apply_margins_to_next_job,
        ).grid(row=4, column=0, columnspan=4, sticky="w", pady=(14, 0))

    def _address(self) -> HostAddress:
        return parse_host(self.host_var.get())

    def discover_server(self) -> None:
        if self._discovering_servers:
            return
        self._discovering_servers = True
        self.status_var.set("Mencari server Maz-Print di jaringan lokal…")
        threading.Thread(target=self._discover_servers, daemon=True).start()

    def _discover_servers(self) -> None:
        try:
            servers = discover_servers()
        except (OSError, RuntimeError, ValueError, ZeroconfError) as error:
            self.root.after(0, self._discovery_failed, str(error))
            return
        self.root.after(0, self._discovery_finished, servers)

    def _discovery_failed(self, message: str) -> None:
        self._discovering_servers = False
        self.status_var.set("Pencarian server gagal.")
        messagebox.showerror("Pencarian server gagal", message)

    def _discovery_finished(self, servers: list[DiscoveredServer]) -> None:
        self._discovering_servers = False
        if not servers:
            self.status_var.set("Server tidak ditemukan; pastikan server dan jaringan lokal aktif.")
            return
        if len(servers) > 1:
            choices = "\n".join(
                f"{server.server_name} · {server.printer_name} · {server.host}"
                for server in servers
            )
            self.status_var.set("Beberapa server ditemukan; masukkan IP server yang diinginkan.")
            messagebox.showinfo("Beberapa server ditemukan", choices)
            return
        server = servers[0]
        self.host_var.set(server.host)
        self.status_var.set(
            f"Server {server.server_name} ditemukan · masukkan kode pairing."
        )

    def toggle_autostart(self) -> None:
        try:
            if self.autostart_var.get():
                enable_autostart(APP_ID, EXECUTABLE_NAME, "--background")
                disable_autostart(LEGACY_APP_ID)
                self.status_var.set("Mulai otomatis aktif · berjalan di system tray")
            else:
                disable_autostart(APP_ID)
                disable_autostart(LEGACY_APP_ID)
                self.status_var.set("Mulai otomatis dinonaktifkan")
            self.config["autostart"] = self.autostart_var.get()
            save_config(self.config)
        except (OSError, RuntimeError) as error:
            self.autostart_var.set(not self.autostart_var.get())
            messagebox.showerror("Maz-Print Client", str(error))

    def migrate_legacy_startup(self) -> None:
        try:
            migrate_legacy_autostart(
                LEGACY_APP_ID, APP_ID, EXECUTABLE_NAME, "--background"
            )
        except (OSError, RuntimeError) as error:
            messagebox.showerror("Maz-Print Client", f"Mulai otomatis versi lama belum dapat diperbarui:\n{error}")
            return
        self.legacy_autostart_enabled = False
        self.autostart_var.set(True)
        self.config["autostart"] = True
        save_config(self.config)
        self.status_var.set("Nama aplikasi lama diperbarui · mulai otomatis aktif")

    def pair(self) -> None:
        try:
            address = self._address()
            pair_with_host(address, self.code_var.get(), socket.gethostname())
            self.config["host"] = address.host
            self.config["paired"] = True
            save_config(self.config)
        except (ValueError, GatewayError, OSError) as error:
            self.status_var.set("Gagal terhubung.")
            messagebox.showerror("Maz-Print Client", str(error))
            return
        self.status_var.set(f"Terhubung ke {address.host}. Server menyimpan IP client ini untuk akses cetak.")
        self.code_var.set("")
        messagebox.showinfo("Pairing berhasil", "Client terdaftar. Anda dapat memasang antrean IPP atau mengirim dokumen.")

    def apply_margins_to_next_job(self) -> None:
        try:
            address = self._address()
            if not self.config.get("paired"):
                raise GatewayError("Hubungkan client dengan server terlebih dahulu.")
            values = []
            for field in ("left", "top", "right", "bottom"):
                raw_value = self.margin_vars[field].get().strip().replace(",", ".")
                try:
                    value = float(raw_value)
                except ValueError as error:
                    raise ValueError(f"Margin {field} harus berupa angka dalam mm.") from error
                if not math.isfinite(value) or not 0 <= value <= 100:
                    raise ValueError(f"Margin {field} harus antara 0 dan 100 mm.")
                values.append(value)
            margins_mm = (values[0], values[1], values[2], values[3])
            set_next_print_margins(address, margins_mm)
        except (ValueError, GatewayError, OSError) as error:
            messagebox.showerror("Margin cetak", str(error))
            return
        self.config["print_margins_mm"] = dict(
            zip(("left", "top", "right", "bottom"), margins_mm)
        )
        try:
            save_config(self.config)
        except OSError as error:
            messagebox.showwarning(
                "Margin cetak",
                f"Margin siap untuk job berikutnya, tetapi nilai belum tersimpan di Client:\n{error}",
            )
        self.status_var.set("Margin disiapkan untuk job cetak berikutnya dari laptop ini.")
        messagebox.showinfo(
            "Margin cetak disiapkan",
            "Margin akan digunakan satu kali pada job IPP berikutnya dari laptop ini. Cetak dalam 5 menit.",
        )

    def install_printer(self) -> None:
        try:
            address = self._address()
            result = fetch_status(address)
            if not self.config.get("paired"):
                messagebox.showerror("Client belum dipasangkan", "Hubungkan client dengan kode pairing di server terlebih dahulu.")
                return
            if not result.get("printer"):
                raise GatewayError("Server tidak melaporkan printer aktif.")
        except (ValueError, GatewayError) as error:
            messagebox.showerror("Tidak dapat memasang printer", str(error))
            return
        success, message = install_ipp_printer(address)
        self.printer_status.set(message)
        if success:
            messagebox.showinfo("Maz-Print Client", message)
        else:
            if "tidak menyediakan pemasangan IPP otomatis" in message:
                try:
                    subprocess.Popen(["control.exe", "printers"])
                except OSError as error:
                    message = f"{message}\n\nPengaturan printer gagal dibuka otomatis: {error}"
                messagebox.showwarning("Pemasangan IPP manual", message)
            else:
                messagebox.showerror("Maz-Print Client", message)

    def remove_printer(self) -> None:
        success, message = remove_ipp_printer()
        self.printer_status.set(message)
        if success:
            messagebox.showinfo("Maz-Print Client", message)
        else:
            messagebox.showerror("Maz-Print Client", message)

    def choose_document(self) -> str | None:
        path = filedialog.askopenfilename(
            title="Pilih dokumen untuk dicetak",
            filetypes=[
                ("Dokumen didukung", " ".join(f"*{extension}" for extension in sorted(SUPPORTED_EXTENSIONS))),
                ("Semua file", "*.*"),
            ],
        )
        if path:
            self.config["selected_document"] = path
            self.selected_document.set(path)
            return path
        return None

    def send_document(self) -> None:
        path = self.config.get(
            "selected_document", self.config.get("selected_pdf", "")
        )
        if not path or not Path(path).is_file():
            path = self.choose_document()
            if not path:
                return
        try:
            address = self._address()
            if not self.config.get("paired"):
                raise GatewayError("Hubungkan client menggunakan kode pairing sebelum mengirim pekerjaan.")
            pdf = convert_to_pdf(path)
            job_id = submit_pdf(address, Path(path).name, pdf)
        except (ValueError, OSError, RuntimeError, GatewayError) as error:
            messagebox.showerror("Gagal mengirim dokumen", str(error))
            return
        messagebox.showinfo("Pekerjaan dikirim", f"Pekerjaan #{job_id} telah diterima oleh laptop server.")
        self._refresh_status()

    def _refresh_status(self) -> None:
        if self.config.get("paired") and self.host_var.get().strip():
            try:
                address = self._address()
                status = fetch_status(address)
                self.status_var.set(
                    f"Terhubung ke {address.host} · {len(status.get('jobs', []))} pekerjaan terbaru · "
                    f"{status.get('clients', 0)} client terdaftar"
                )
            except (ValueError, GatewayError):
                self.status_var.set("Server belum dapat dijangkau. Periksa jaringan dan pastikan server berjalan.")
        self.root.after(5000, self._refresh_status)

    def close(self) -> None:
        self.root.withdraw()
        self.status_var.set("Maz-Print Client berjalan di system tray")

    def show_window(self) -> None:
        self.root.deiconify()
        self.root.lift()

    def quit_app(self) -> None:
        self.tray_icon.stop()
        self.root.destroy()


def main() -> None:
    if os.name != "nt":
        raise SystemExit("Maz-Print Client hanya mendukung Windows.")
    parser = argparse.ArgumentParser(description=APP_TITLE)
    parser.add_argument("--self-test", action="store_true")
    parser.add_argument("--background", action="store_true")
    args = parser.parse_args()
    if args.self_test:
        parse_host("127.0.0.1")
        return
    root = tk.Tk()
    try:
        ClientApp(root, background=args.background)
    except Exception as error:
        messagebox.showerror(APP_TITLE, str(error))
        root.destroy()
        raise
    root.mainloop()


if __name__ == "__main__":
    main()
