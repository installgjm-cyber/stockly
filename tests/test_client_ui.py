import tkinter as tk
import unittest
from tkinter import ttk

from maz_print.client_app import ClientApp
from maz_print.discovery import DiscoveredServer


class ClientUITests(unittest.TestCase):
    def test_discovered_local_server_fills_the_address_field(self):
        root = tk.Tk()
        root.withdraw()
        try:
            app = ClientApp.__new__(ClientApp)
            app.host_var = tk.StringVar(root)
            app.status_var = tk.StringVar(root)
            app._discovering_servers = True

            app._discovery_finished(
                [DiscoveredServer("192.168.1.20", 8765, "server", "Epson L3210")]
            )

            self.assertEqual(app.host_var.get(), "192.168.1.20")
            self.assertIn("masukkan kode pairing", app.status_var.get())
            self.assertFalse(app._discovering_servers)
        finally:
            root.destroy()

    def test_document_upload_tab_is_the_default_visible_tab(self):
        root = tk.Tk()
        root.withdraw()
        try:
            app = ClientApp.__new__(ClientApp)
            app.root = root
            app.host_var = tk.StringVar(root)
            app.code_var = tk.StringVar(root)
            app.status_var = tk.StringVar(root)
            app.selected_document = tk.StringVar(root)
            app.printer_status = tk.StringVar(root)
            app.autostart_var = tk.BooleanVar(root)
            app.margin_vars = {
                field: tk.StringVar(root)
                for field in ("left", "top", "right", "bottom")
            }
            app._build_ui()
            root.update_idletasks()

            outer = root.winfo_children()[0]
            header = outer.winfo_children()[0]
            self.assertGreater(app.logo_image.width(), 0)
            self.assertTrue(any(
                isinstance(child, tk.Label) and child.cget("image")
                for child in header.winfo_children()
            ))
            self.assertTrue(any(
                isinstance(child, ttk.Button) and child.cget("text") == "Cari server"
                for child in outer.winfo_children()[1].winfo_children()
            ))
            notebook = next(
                child
                for child in outer.winfo_children()
                if isinstance(child, ttk.Notebook)
            )
            tabs = notebook.tabs()
            self.assertEqual(notebook.tab(tabs[0], "text"), "Kirim dokumen")
            upload_tab = notebook.nametowidget(tabs[0])
            self.assertTrue(any(
                isinstance(child, ttk.Button)
                and child.cget("text") == "Pilih dokumen…"
                for child in upload_tab.winfo_children()
            ))
            margin_tab = next(
                tab for tab in tabs
                if notebook.tab(tab, "text") == "Margin cetak"
            )
            self.assertTrue(any(
                isinstance(child, ttk.Button)
                and child.cget("text") == "Gunakan untuk cetakan berikutnya"
                for child in notebook.nametowidget(margin_tab).winfo_children()
            ))
        finally:
            root.destroy()


if __name__ == "__main__":
    unittest.main()
