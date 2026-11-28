import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from maz_print import client_app, host_app


class ConfigMigrationTests(unittest.TestCase):
    def test_host_config_is_copied_from_legacy_directory(self):
        self.assert_migrates_config(host_app, "host.json", {"printer": "Epson"})

    def test_client_config_is_copied_from_legacy_directory(self):
        self.assert_migrates_config(client_app, "client.json", {"host": "192.168.1.5"})

    def assert_migrates_config(self, module, filename, data):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            legacy_file = root / "CetakKu" / filename
            config_file = root / "Maz-Print" / filename
            legacy_file.parent.mkdir()
            legacy_file.write_text(json.dumps(data), encoding="utf-8")
            with (
                patch.object(module, "CONFIG_DIR", config_file.parent),
                patch.object(module, "CONFIG_FILE", config_file),
                patch.object(module, "LEGACY_CONFIG_FILE", legacy_file),
            ):
                self.assertEqual(module.load_config(), data)

            self.assertEqual(json.loads(config_file.read_text(encoding="utf-8")), data)


if __name__ == "__main__":
    unittest.main()
