import unittest
from unittest.mock import patch

from maz_print.discovery import (
    DiscoveredServer,
    LocalPrinterAdvertiser,
    discovered_servers_from_info,
)


class FakeServiceInfo:
    properties = {
        b"maz-print": b"1",
        b"ty": b"Epson L3210",
    }
    server = "main-laptop.local."
    name = "Maz-Print main-laptop._ipp._tcp.local."
    port = 8765

    def parsed_addresses(self):
        return ["192.168.1.20", "127.0.0.1", "fe80::1"]


class DiscoveryTests(unittest.TestCase):
    def test_only_accepts_private_ipv4_maz_print_services(self):
        self.assertEqual(
            discovered_servers_from_info(FakeServiceInfo()),
            [
                DiscoveredServer(
                    "192.168.1.20", 8765, "main-laptop", "Epson L3210"
                )
            ],
        )

    def test_ignores_services_not_marked_as_maz_print(self):
        info = FakeServiceInfo()
        info.properties = {b"ty": b"Unrelated printer"}

        self.assertEqual(discovered_servers_from_info(info), [])

    def test_refuses_to_advertise_without_a_private_ipv4_address(self):
        advertiser = LocalPrinterAdvertiser(
            ["127.0.0.1", "169.254.1.2", "not-an-ip"], "Epson", 8765
        )

        with self.assertRaisesRegex(RuntimeError, "IPv4 privat"):
            advertiser.start()

    def test_advertiser_publishes_only_local_ipp_metadata(self):
        advertiser = LocalPrinterAdvertiser(
            ["127.0.0.1", "192.168.1.20", "169.254.1.2"],
            "Epson L3210",
            8765,
        )
        with patch("maz_print.discovery.Zeroconf") as zeroconf_class:
            advertiser.start()
            service = zeroconf_class.return_value.register_service.call_args.args[0]

            self.assertEqual(service.port, 8765)
            self.assertEqual(service.addresses, [b"\xc0\xa8\x01\x14"])
            self.assertEqual(service.properties[b"maz-print"], b"1")
            self.assertEqual(service.properties[b"rp"], b"ipp/print")

            advertiser.close()

            zeroconf_class.return_value.unregister_service.assert_called_once_with(
                service
            )
            zeroconf_class.return_value.close.assert_called_once()

    def test_discovered_server_list_is_deterministic(self):
        first = FakeServiceInfo()
        second = FakeServiceInfo()
        second.server = "backup-laptop.local."
        second.properties = {b"maz-print": b"1", b"ty": b"Printer 2"}
        second.parsed_addresses = lambda: ["192.168.1.21"]

        with patch(
            "maz_print.discovery.ServiceBrowser"
        ) as browser_class, patch(
            "maz_print.discovery.Zeroconf"
        ) as zeroconf_class, patch(
            "maz_print.discovery.time.sleep"
        ):
            browser_class.return_value = object()
            zeroconf_class.return_value.get_service_info.side_effect = [
                second,
                first,
            ]
            from maz_print.discovery import discover_servers

            class TriggerBrowser:
                def __init__(self, _zeroconf, _service_type, listener):
                    listener.add_service(_zeroconf, "_ipp._tcp.local.", "second")
                    listener.add_service(_zeroconf, "_ipp._tcp.local.", "first")

                def cancel(self):
                    return None

            browser_class.side_effect = TriggerBrowser
            servers = discover_servers()

        self.assertEqual(servers[0].host, "192.168.1.21")
        self.assertEqual(servers[1].host, "192.168.1.20")


if __name__ == "__main__":
    unittest.main()
