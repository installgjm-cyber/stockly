from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
import sys

import pystray
from PIL import Image, ImageTk


def app_asset_path(filename: str) -> Path:
    root = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent))
    return root / filename


def app_logo_photo(master, size: int = 48) -> ImageTk.PhotoImage:
    with Image.open(app_asset_path("Logo.png")) as image:
        logo = image.resize((size, size), Image.Resampling.LANCZOS)
    return ImageTk.PhotoImage(logo, master=master)


def _icon_image() -> Image.Image:
    with Image.open(app_asset_path("Logo.png")) as image:
        return image.convert("RGBA")


def create_tray(
    title: str,
    show: Callable[[], None],
    quit_app: Callable[[], None],
    start: Callable[[], None] | None = None,
    stop: Callable[[], None] | None = None,
) -> pystray.Icon:
    menu_items = [pystray.MenuItem("Buka Maz-Print", lambda _icon, _item: show(), default=True)]
    if start:
        menu_items.append(pystray.MenuItem("Jalankan server", lambda _icon, _item: start()))
    if stop:
        menu_items.append(pystray.MenuItem("Hentikan server", lambda _icon, _item: stop()))
    menu_items.append(pystray.Menu.SEPARATOR)
    menu_items.append(pystray.MenuItem("Keluar", lambda _icon, _item: quit_app()))
    return pystray.Icon("Maz-Print", _icon_image(), title, pystray.Menu(*menu_items))
