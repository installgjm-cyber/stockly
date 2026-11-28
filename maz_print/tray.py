from __future__ import annotations

from collections.abc import Callable

import pystray
from PIL import Image, ImageDraw


def _icon_image() -> Image.Image:
    image = Image.new("RGBA", (64, 64), (103, 88, 232, 255))
    draw = ImageDraw.Draw(image)
    white = (255, 255, 255, 255)
    draw.rounded_rectangle((12, 21, 52, 45), radius=6, outline=white, width=4)
    draw.rectangle((20, 12, 44, 22), fill=(103, 88, 232, 255), outline=white, width=4)
    draw.rounded_rectangle((21, 37, 43, 55), radius=2, outline=white, width=3)
    draw.ellipse((43, 27, 47, 31), fill=white)
    return image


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
