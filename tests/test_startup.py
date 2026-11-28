import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from cetakku import startup


class FakeRegistryKey:
    def __init__(self):
        self.values = {}

    def __enter__(self):
        return self

    def __exit__(self, _exc_type, _exc, _traceback):
        return False

    def SetValueEx(self, name, _reserved, _kind, value):
        self.values[name] = value

    def DeleteValue(self, name):
        if name not in self.values:
            raise FileNotFoundError(name)
        del self.values[name]


class StartupTests(unittest.TestCase):
    def test_enable_autostart_copies_exe_and_registers_background_launch(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = root / "download" / "CetakKu-Server.exe"
            source.parent.mkdir()
            source.write_bytes(b"test exe")
            registry_key = FakeRegistryKey()
            with (
                patch.object(startup, "APP_DIR", root / "programs"),
                patch.object(startup.sys, "frozen", True, create=True),
                patch.object(startup.sys, "executable", str(source)),
                patch.object(startup.winreg, "CreateKeyEx", return_value=registry_key),
                patch.object(startup.winreg, "SetValueEx", side_effect=_set_value),
            ):
                target = startup.enable_autostart("CetakKuServer", "CetakKu-Server.exe", "--background")

            self.assertEqual(target.read_bytes(), b"test exe")
            registered_command = registry_key.values["CetakKuServer"]
            self.assertEqual(registered_command, f'"{target}" --background')

    def test_disable_autostart_removes_only_current_users_run_value(self):
        registry_key = FakeRegistryKey()
        registry_key.values["CetakKuClient"] = '"C:\\CetakKu\\CetakKu-Client.exe" --background'
        with (
            patch.object(startup.winreg, "CreateKeyEx", return_value=registry_key),
            patch.object(startup.winreg, "DeleteValue", side_effect=_delete_value),
        ):
            startup.disable_autostart("CetakKuClient")

        self.assertNotIn("CetakKuClient", registry_key.values)


def _set_value(key, name, _reserved, _kind, value):
    key.values[name] = value


def _delete_value(key, name):
    if name not in key.values:
        raise FileNotFoundError(name)
    del key.values[name]


if __name__ == "__main__":
    unittest.main()
