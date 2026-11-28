from __future__ import annotations

import os
import shutil
import sys
from pathlib import Path

import winreg

RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
APP_DIR = Path(os.environ.get("LOCALAPPDATA", Path.home())) / "Programs" / "Maz-Print"


def is_autostart_enabled(app_id: str) -> bool:
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_QUERY_VALUE) as key:
            winreg.QueryValueEx(key, app_id)
        return True
    except FileNotFoundError:
        return False
    except OSError as error:
        raise RuntimeError(f"Tidak dapat membaca pengaturan startup Windows: {error}") from error


def enable_autostart(app_id: str, executable_name: str, arguments: str) -> Path:
    if os.name != "nt":
        raise RuntimeError("Mulai otomatis hanya didukung pada Windows.")
    if not getattr(sys, "frozen", False):
        raise RuntimeError("Mulai otomatis tersedia setelah executable dipasang.")
    source = Path(sys.executable).resolve()
    target_dir = APP_DIR / app_id
    target = target_dir / executable_name
    target_dir.mkdir(parents=True, exist_ok=True)
    if source != target.resolve():
        shutil.copy2(source, target)
    command = f'"{target}" {arguments}'.strip()
    try:
        with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as key:
            winreg.SetValueEx(key, app_id, 0, winreg.REG_SZ, command)
    except OSError as error:
        raise RuntimeError(f"Tidak dapat mengaktifkan mulai otomatis: {error}") from error
    return target


def disable_autostart(app_id: str) -> None:
    if os.name != "nt":
        raise RuntimeError("Mulai otomatis hanya didukung pada Windows.")
    try:
        with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as key:
            try:
                winreg.DeleteValue(key, app_id)
            except FileNotFoundError:
                pass
    except OSError as error:
        raise RuntimeError(f"Tidak dapat menonaktifkan mulai otomatis: {error}") from error


def migrate_legacy_autostart(
    legacy_app_id: str,
    app_id: str,
    executable_name: str,
    arguments: str,
) -> bool:
    if not is_autostart_enabled(legacy_app_id):
        return False
    enable_autostart(app_id, executable_name, arguments)
    disable_autostart(legacy_app_id)
    return True
