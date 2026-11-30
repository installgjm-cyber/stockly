from __future__ import annotations

import argparse
import json
import os
import queue
import threading
import tkinter as tk
from datetime import datetime
from pathlib import Path
from tkinter import messagebox, ttk

from .discovery import LocalPrinterAdvertiser
from .printing import installed_printers
from .protocol import PORT
from .server import GatewayHTTPServer, GatewayState, local_ipv4_addresses
from .startup import (
    disable_autostart,
    enable_autostart,
    is_autostart_enabled,
    migrate_legacy_autostart,
)
from .tray import app_asset_path, app_logo_photo, create_tray
from zeroconf import Error as ZeroconfError

APP_TITLE = "Maz-Print Server"
APP_ID = "MazPrintServer"
LEGACY_APP_ID = "CetakKuServer"
EXECUTABLE_NAME = "Maz-Print-Server.exe"
CONFIG_DIR = Path(os.environ.get("APPDATA", Path.home())) / "Maz-Print"
CONFIG_FILE = CONFIG_DIR / "host.json"
LEGACY_CONFIG_FILE = Path(os.environ.get("APPDATA", Path.home())) / "CetakKu" / "host.json"


def load_config() -> dict:
    config_file = CONFIG_FILE if CONFIG_FILE.exists() else LEGACY_CONFIG_FILE
    if not config_file.exists():
        return {}
    try:
        value = json.loads(config_file.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise RuntimeError(f"Konfigurasi server tidak dapat dibaca: {error}") from error
    if not isinstance(value, dict):
        raise RuntimeError("Format konfigurasi server tidak valid.")
    if config_file == LEGACY_CONFIG_FILE:
        save_config(value)
    return value


def save_config(value: dict) -> None:
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    temporary = CONFIG_FILE.with_suffix(".tmp")
    temporary.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8")
    temporary.replace(CONFIG_FILE)


class HostApp:
    def __init__(self, root: tk.Tk, background: bool = False):
        self.root = root
        self.root.title(APP_TITLE)
        self.root.iconbitmap(str(app_asset_path("Logo.ico")))
        self.root.geometry("760x610")
        self.root.minsize(650, 520)
        self.root.configure(bg="#f4f6fb")
        self.config = load_config()
        self.background = background
        self.gateway: GatewayState | None = None
        self.http_server: GatewayHTTPServer | None = None
        self.server_thread: threading.Thread | None = None
        self.printer_advertiser: LocalPrinterAdvertiser | None = None
        self.is_running = False
        self.client_last_seen: dict[str, float] = {}
        self.printers = installed_printers()
        configured_printer = self.config.get("printer", "")
        self.printer_var = tk.StringVar(value=configured_printer if configured_printer in self.printers else "")
        self.pairing_code = str(self.config.get("pairing_code", ""))
        if len(self.pairing_code) != 8 or not self.pairing_code.isdigit():
            import secrets
            self.pairing_code = f"{secrets.randbelow(100_000_000):08d}"
        clients = self.config.get("paired_clients", {})
        self.paired_clients = clients if isinstance(clients, dict) else {}
        self.legacy_autostart_enabled = is_autostart_enabled(LEGACY_APP_ID)
        self.autostart_var = tk.BooleanVar(
            value=is_autostart_enabled(APP_ID) or self.legacy_autostart_enabled
        )
        self.status_var = tk.StringVar(value="Server belum dijalankan")
        self.network_var = tk.StringVar(value=self._address_text())
        self.code_var = tk.StringVar(value=self.pairing_code)
        self._build_ui()
        self.tray_icon = create_tray(
            APP_TITLE,
            show=lambda: self.root.after(0, self.show_window),
            quit_app=lambda: self.root.after(0, self.quit_app),
            start=lambda: self.root.after(0, self.start_server),
            stop=lambda: self.root.after(0, self.stop_server),
        )
        self.tray_icon.run_detached()
        self.root.protocol("WM_DELETE_WINDOW", self.close)
        self.root.after(500, self._refresh_ui)
        if self.legacy_autostart_enabled:
            self.root.after(200, self.migrate_legacy_startup)
        if self.background:
            self.root.after(700, self.start_in_background)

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
        ttk.Label(heading, text="Maz-Print Server", style="Title.TLabel").pack(anchor="w")
        ttk.Label(
            heading,
            text="Hubungkan printer USB Epson L3210 dan terima pekerjaan dari laptop client.",
            style="Muted.TLabel",
        ).pack(anchor="w", pady=(5, 0))

        config_card = ttk.Frame(outer, style="Card.TFrame", padding=16)
        config_card.pack(fill="x", pady=(0, 12))
        ttk.Label(config_card, text="Printer fisik", style="CardTitle.TLabel").grid(row=0, column=0, sticky="w")
        ttk.Label(config_card, text="Pilih antrean printer Epson yang terpasang secara lokal.", style="Muted.TLabel").grid(row=1, column=0, sticky="w", pady=(4, 9))
        self.printer_combo = ttk.Combobox(config_card, textvariable=self.printer_var, values=self.printers, state="readonly", width=54)
        self.printer_combo.grid(row=2, column=0, sticky="ew")
        ttk.Button(config_card, text="Muat ulang", command=self._reload_printers).grid(row=2, column=1, padx=(8, 0))
        config_card.columnconfigure(0, weight=1)

        connection_card = ttk.Frame(outer, style="Card.TFrame", padding=16)
        connection_card.pack(fill="x", pady=(0, 12))
        ttk.Label(connection_card, text="Koneksi client", style="CardTitle.TLabel").grid(row=0, column=0, columnspan=2, sticky="w")
        ttk.Label(connection_card, textvariable=self.network_var, style="Card.TLabel").grid(row=1, column=0, columnspan=2, sticky="w", pady=(9, 4))
        ttk.Label(connection_card, text="Kode pairing:", style="Card.TLabel").grid(row=2, column=0, sticky="w")
        ttk.Label(connection_card, textvariable=self.code_var, style="Card.TLabel", font=("Consolas", 17, "bold")).grid(row=2, column=1, sticky="w", padx=(8, 0))
        ttk.Button(connection_card, text="Ganti kode", command=self.rotate_code).grid(row=2, column=2, sticky="e")
        ttk.Label(
            connection_card,
            text="Berikan alamat lokal dan kode ini hanya kepada client tepercaya. Jangan teruskan port server ke internet.",
            style="Muted.TLabel",
        ).grid(row=3, column=0, columnspan=3, sticky="w", pady=(8, 0))
        connection_card.columnconfigure(0, weight=1)

        action_row = ttk.Frame(outer)
        action_row.pack(fill="x", pady=(0, 12))
        self.start_button = ttk.Button(action_row, text="Jalankan server", style="Primary.TButton", command=self.start_server)
        self.start_button.pack(side="left")
        self.stop_button = ttk.Button(action_row, text="Hentikan server", command=self.stop_server, state="disabled")
        self.stop_button.pack(side="left", padx=(8, 0))
        ttk.Label(action_row, textvariable=self.status_var, style="Muted.TLabel").pack(side="right")
        ttk.Checkbutton(
            action_row,
            text="Mulai otomatis saat login Windows",
            variable=self.autostart_var,
            command=self.toggle_autostart,
        ).pack(side="left", padx=(14, 8))

        jobs_card = ttk.Frame(outer, style="Card.TFrame", padding=14)
        jobs_card.pack(fill="both", expand=True)
        self.activity_tabs = ttk.Notebook(jobs_card)
        self.activity_tabs.pack(fill="both", expand=True)
        jobs_tab = ttk.Frame(self.activity_tabs)
        self.clients_tab = ttk.Frame(self.activity_tabs)
        self.activity_tabs.add(jobs_tab, text="Pekerjaan")
        self.activity_tabs.add(self.clients_tab, text="Client (0)")
        columns = ("id", "name", "client", "status", "details")
        self.jobs_view = ttk.Treeview(jobs_tab, columns=columns, show="headings", height=10)
        for column, heading, width in (
            ("id", "ID", 60), ("name", "Dokumen", 260), ("client", "Client", 130),
            ("status", "Status", 115), ("details", "Detail", 170)
        ):
            self.jobs_view.heading(column, text=heading)
            self.jobs_view.column(column, width=width, anchor="w")
        self.jobs_view.pack(fill="both", expand=True)
        client_columns = ("name", "ip", "status", "last_seen")
        self.clients_view = ttk.Treeview(
            self.clients_tab, columns=client_columns, show="headings", height=10
        )
        for column, heading, width in (
            ("name", "Nama laptop", 230),
            ("ip", "Alamat IP", 150),
            ("status", "Status", 100),
            ("last_seen", "Terakhir aktif", 180),
        ):
            self.clients_view.heading(column, text=heading)
            self.clients_view.column(column, width=width, anchor="w")
        self.clients_view.pack(fill="both", expand=True)
        footer = ttk.Label(
            outer,
            text="Client bisa mengirim PDF, DOCX, XLSX, CSV, JPG, atau JPEG. Office diperlukan untuk DOCX/XLSX/CSV.",
            style="Muted.TLabel",
        )
        footer.pack(anchor="w", pady=(11, 0))
        ttk.Label(
            outer,
            text="Tutup jendela untuk menyembunyikan ke system tray; pilih Keluar dari menu tray untuk menghentikan server.",
            style="Muted.TLabel",
        ).pack(anchor="w", pady=(5, 0))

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
        except (OSError, RuntimeError) as error:
            self.autostart_var.set(not self.autostart_var.get())
            messagebox.showerror("Maz-Print Server", str(error))
            return

    def migrate_legacy_startup(self) -> None:
        try:
            migrate_legacy_autostart(
                LEGACY_APP_ID, APP_ID, EXECUTABLE_NAME, "--background"
            )
        except (OSError, RuntimeError) as error:
            messagebox.showerror("Maz-Print Server", f"Mulai otomatis versi lama belum dapat diperbarui:\n{error}")
            return
        self.legacy_autostart_enabled = False
        self.autostart_var.set(True)
        self.status_var.set("Nama aplikasi lama diperbarui · mulai otomatis aktif")

    def start_in_background(self) -> None:
        self.root.withdraw()
        self.start_server()

    def _address_text(self) -> str:
        addresses = local_ipv4_addresses()
        if not addresses:
            return f"Alamat server: tidak ditemukan · port {PORT}"
        return f"Alamat server: {', '.join(addresses)} · port {PORT}"

    def _reload_printers(self) -> None:
        try:
            self.printers = installed_printers()
        except Exception as error:
            messagebox.showerror("Maz-Print Server", f"Gagal membaca antrean printer Windows:\n{error}")
            return
        self.printer_combo.configure(values=self.printers)
        if self.printer_var.get() not in self.printers:
            self.printer_var.set("")
        if not self.printers:
            messagebox.showwarning(
                "Printer belum tersedia",
                "Pasang driver Epson L3210 dan pastikan printer terhubung via USB, lalu muat ulang.",
            )

    def start_server(self) -> None:
        if self.is_running:
            return
        printer_name = self.printer_var.get().strip()
        if not printer_name:
            messagebox.showerror("Printer belum dipilih", "Pilih printer lokal terlebih dahulu.")
            return
        try:
            current_printers = installed_printers()
        except Exception as error:
            messagebox.showerror("Gagal membaca printer", str(error))
            return
        if printer_name not in current_printers:
            messagebox.showerror("Printer tidak tersedia", "Printer harus terpasang di laptop server sebelum server dimulai.")
            return
        try:
            self.gateway = GatewayState(
                printer_name,
                pairing_code=self.pairing_code,
                paired_clients={str(ip): str(name) for ip, name in self.paired_clients.items()},
            )
            self.http_server = GatewayHTTPServer(("0.0.0.0", PORT), self.gateway)
            self.server_thread = threading.Thread(target=self.http_server.serve_forever, daemon=True)
            self.server_thread.start()
        except OSError as error:
            self.gateway = None
            messagebox.showerror(
                "Tidak dapat memulai server",
                f"Port {PORT} tidak dapat digunakan. Tutup aplikasi lain yang memakai port ini atau jalankan kembali.\n\n{error}",
            )
            return
        self.is_running = True
        discovery_status = "· pencarian otomatis aktif"
        try:
            self.printer_advertiser = LocalPrinterAdvertiser(
                local_ipv4_addresses(), printer_name, PORT
            )
            self.printer_advertiser.start()
        except (OSError, RuntimeError, ValueError, ZeroconfError) as error:
            self.printer_advertiser = None
            self.gateway.log(f"Penemuan printer lokal tidak tersedia: {error}")
            discovery_status = "· pencarian otomatis tidak aktif"
            messagebox.showwarning(
                "Pencarian otomatis tidak tersedia",
                f"Server tetap berjalan, tetapi client perlu memasukkan IP secara manual.\n\n{error}",
            )
        self.status_var.set(f"Berjalan · port {PORT} {discovery_status}")
        self.start_button.configure(state="disabled")
        self.stop_button.configure(state="normal")
        self._persist()

    def stop_server(self) -> None:
        if self.printer_advertiser:
            try:
                self.printer_advertiser.close()
            except (OSError, ZeroconfError) as error:
                messagebox.showwarning(
                    "Penemuan lokal belum berhenti",
                    f"Layanan cetak dihentikan, tetapi mDNS belum berhasil ditutup.\n\n{error}",
                )
            self.printer_advertiser = None
        if self.http_server:
            self.http_server.shutdown()
            self.http_server.server_close()
        if self.gateway:
            self.paired_clients = dict(self.gateway.paired_clients)
        self.http_server = None
        self.gateway = None
        self.is_running = False
        self.status_var.set("Server dihentikan")
        self.start_button.configure(state="normal")
        self.stop_button.configure(state="disabled")
        self._persist()

    def rotate_code(self) -> None:
        import secrets
        if self.gateway:
            self.pairing_code = self.gateway.rotate_code()
        else:
            self.pairing_code = f"{secrets.randbelow(100_000_000):08d}"
        self.code_var.set(self.pairing_code)
        self._persist()
        messagebox.showinfo("Kode pairing diganti", "Client baru harus menggunakan kode terbaru.")

    def _persist(self) -> None:
        self.config["printer"] = self.printer_var.get()
        self.config["pairing_code"] = self.pairing_code
        if self.gateway:
            self.config["paired_clients"] = self.gateway.paired_clients
        else:
            self.config["paired_clients"] = self.paired_clients
        try:
            CONFIG_DIR.mkdir(parents=True, exist_ok=True)
            temporary = CONFIG_FILE.with_suffix(".tmp")
            temporary.write_text(json.dumps(self.config, indent=2, ensure_ascii=False), encoding="utf-8")
            temporary.replace(CONFIG_FILE)
        except OSError as error:
            messagebox.showerror("Gagal menyimpan konfigurasi", str(error))

    def _refresh_ui(self) -> None:
        self.network_var.set(self._address_text())
        if self.gateway:
            current_clients = dict(self.gateway.paired_clients)
            if current_clients != self.paired_clients:
                self.paired_clients = current_clients
                self._persist()
            for item in self.jobs_view.get_children():
                self.jobs_view.delete(item)
            for job in self.gateway.get_jobs():
                self.jobs_view.insert(
                    "", "end",
                    values=(
                        job["id"],
                        job["name"],
                        job["client"],
                        job["status"],
                        job["error"] or ("PDF belum diterima dari client" if job["status"] == "Menunggu dokumen" else ""),
                    ),
                )
            while True:
                try:
                    log_line = self.gateway.logs.get_nowait()
                except queue.Empty:
                    break
                self.status_var.set(log_line)
        if self.gateway:
            clients = self.gateway.get_clients()
            for client in clients:
                if client["last_seen"] is not None:
                    self.client_last_seen[client["ip"]] = client["last_seen"]
        else:
            clients = [
                {
                    "name": name,
                    "ip": ip,
                    "online": False,
                    "last_seen": self.client_last_seen.get(ip),
                }
                for ip, name in sorted(
                    self.paired_clients.items(), key=lambda client: str(client[1]).casefold()
                )
            ]
        self.activity_tabs.tab(self.clients_tab, text=f"Client ({len(clients)})")
        for item in self.clients_view.get_children():
            self.clients_view.delete(item)
        for client in clients:
            last_seen = client["last_seen"]
            last_seen_text = (
                datetime.fromtimestamp(last_seen).strftime("%Y-%m-%d %H:%M:%S")
                if last_seen is not None
                else "Belum ada heartbeat"
            )
            self.clients_view.insert(
                "", "end",
                values=(
                    client["name"],
                    client["ip"],
                    "Online" if client["online"] else "Offline",
                    last_seen_text,
                ),
            )
        self.root.after(1200, self._refresh_ui)

    def close(self) -> None:
        self.root.withdraw()
        self.status_var.set("Maz-Print Server berjalan di system tray")

    def show_window(self) -> None:
        self.root.deiconify()
        self.root.lift()

    def quit_app(self) -> None:
        self.stop_server()
        self.tray_icon.stop()
        self.root.destroy()


def main() -> None:
    parser = argparse.ArgumentParser(description=APP_TITLE)
    parser.add_argument("--self-test", action="store_true")
    parser.add_argument("--background", action="store_true")
    args = parser.parse_args()
    if args.self_test:
        if os.name != "nt":
            raise SystemExit("Maz-Print Server hanya mendukung Windows.")
        installed_printers()
        local_ipv4_addresses()
        return
    if os.name != "nt":
        raise SystemExit("Maz-Print Server hanya mendukung Windows.")
    root = tk.Tk()
    try:
        HostApp(root, background=args.background)
    except Exception as error:
        messagebox.showerror(APP_TITLE, str(error))
        root.destroy()
        raise
    root.mainloop()


if __name__ == "__main__":
    main()
