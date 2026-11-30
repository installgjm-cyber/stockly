from __future__ import annotations

import ipaddress
import re
import socket
import threading
import time
from dataclasses import dataclass

from zeroconf import (
    Error as ZeroconfError,
    IPVersion,
    ServiceBrowser,
    ServiceInfo,
    Zeroconf,
)

SERVICE_TYPE = "_ipp._tcp.local."
SERVICE_MARKER = b"maz-print"


@dataclass(frozen=True)
class DiscoveredServer:
    host: str
    port: int
    server_name: str
    printer_name: str


def discovered_servers_from_info(info: ServiceInfo) -> list[DiscoveredServer]:
    properties = info.properties
    if properties.get(SERVICE_MARKER) != b"1":
        return []

    printer_name = properties.get(b"ty", b"Printer bersama").decode(
        "utf-8", errors="replace"
    )
    server_name = (info.server or info.name).split(".", 1)[0]
    servers = []
    for address in info.parsed_addresses():
        try:
            parsed = ipaddress.ip_address(address)
        except ValueError:
            continue
        if (
            parsed.version == 4
            and parsed.is_private
            and not parsed.is_loopback
            and not parsed.is_link_local
        ):
            servers.append(
                DiscoveredServer(
                    str(parsed), info.port, server_name, printer_name
                )
            )
    return servers


def discover_servers(timeout_seconds: float = 3.0) -> list[DiscoveredServer]:
    if not 0.5 <= timeout_seconds <= 10:
        raise ValueError("Waktu pencarian server harus antara 0,5 dan 10 detik.")

    found: dict[tuple[str, int], DiscoveredServer] = {}
    found_lock = threading.Lock()

    class Listener:
        def add_service(
            self, zeroconf: Zeroconf, service_type: str, name: str
        ) -> None:
            info = zeroconf.get_service_info(
                service_type, name, timeout=1500
            )
            if info is None:
                return
            with found_lock:
                for server in discovered_servers_from_info(info):
                    found[(server.host, server.port)] = server

        update_service = add_service

        def remove_service(
            self, _zeroconf: Zeroconf, _service_type: str, _name: str
        ) -> None:
            return

    zeroconf = Zeroconf(ip_version=IPVersion.V4Only)
    try:
        browser = ServiceBrowser(zeroconf, SERVICE_TYPE, Listener())
        try:
            time.sleep(timeout_seconds)
        finally:
            browser.cancel()
    finally:
        zeroconf.close()

    with found_lock:
        return sorted(
            found.values(),
            key=lambda server: (
                server.server_name.casefold(),
                server.host,
                server.port,
            ),
        )


class LocalPrinterAdvertiser:
    def __init__(
        self, addresses: list[str], printer_name: str, port: int
    ) -> None:
        self.addresses = addresses
        self.printer_name = printer_name
        self.port = port
        self._zeroconf: Zeroconf | None = None
        self._service: ServiceInfo | None = None

    def start(self) -> None:
        if self._zeroconf:
            raise RuntimeError("Penemuan printer lokal sudah berjalan.")
        addresses = []
        for value in self.addresses:
            try:
                address = ipaddress.IPv4Address(value)
            except ipaddress.AddressValueError:
                continue
            if (
                address.is_private
                and not address.is_loopback
                and not address.is_link_local
            ):
                addresses.append(address.packed)
        if not addresses:
            raise RuntimeError(
                "Tidak ada alamat IPv4 privat untuk penemuan printer lokal."
            )

        hostname = re.sub(r"[^A-Za-z0-9-]", "-", socket.gethostname()).strip("-")
        hostname = hostname or "maz-print"
        service = ServiceInfo(
            SERVICE_TYPE,
            f"Maz-Print {hostname}._ipp._tcp.local.",
            addresses=addresses,
            port=self.port,
            properties={
                SERVICE_MARKER: b"1",
                b"rp": b"ipp/print",
                b"ty": self.printer_name.encode("utf-8")[:255],
            },
            server=f"{hostname}.local.",
        )
        zeroconf = Zeroconf(ip_version=IPVersion.V4Only)
        try:
            zeroconf.register_service(service, allow_name_change=True)
        except (OSError, RuntimeError, ValueError, ZeroconfError):
            zeroconf.close()
            raise
        self._zeroconf = zeroconf
        self._service = service

    def close(self) -> None:
        zeroconf, service = self._zeroconf, self._service
        self._zeroconf = None
        self._service = None
        if zeroconf is None:
            return
        try:
            if service is not None:
                zeroconf.unregister_service(service)
        finally:
            zeroconf.close()
