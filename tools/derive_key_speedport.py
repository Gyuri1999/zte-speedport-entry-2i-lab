#!/usr/bin/env python3
"""Derive a Speedport Entry 2i ZTE config-backup key from label values.

Prompts for the values instead of storing router-specific secrets in this file.
"""

from getpass import getpass
from hashlib import md5


def rec(tag: int, idx: int, data: bytes) -> bytes:
    return bytes([tag]) + idx.to_bytes(2, "little") + len(data).to_bytes(3, "little") + data


mac_text = getpass("Base MAC address (12 hex digits, separators optional): ").strip()
mac_hex = mac_text.replace("-", "").replace(":", "").upper()
if len(mac_hex) != 12:
    raise SystemExit("Expected a 12-digit MAC address.")
try:
    mac = int(mac_hex, 16)
except ValueError as exc:
    raise SystemExit("MAC address must contain only hexadecimal digits.") from exc

serial = getpass("D-SN / serial from router label: ").strip().encode("ascii")
ssid = getpass("Wi-Fi SSID from router label: ").strip().encode("ascii")
wifi_password = getpass("Wi-Fi password from label (hidden): ").encode("ascii")
username = getpass("Router username from label (usually admin): ").strip().encode("ascii")
router_password = getpass("Router password from label (hidden): ").encode("ascii")
hardware_version = getpass("Hardware version (e.g. V1.0.0): ").strip().encode("ascii")

fields = [rec(1, i, (mac + i).to_bytes(6, "big")) for i in range(10)]
fields += [
    rec(2, 0, serial),
    rec(4, 0, ssid),
    rec(5, 16, wifi_password),
    rec(6, 1, username),
    rec(7, 1, router_password),
    rec(3, 0, mac_hex[:6].encode("ascii")),
    rec(8, 6, hardware_version),
    rec(8, 7, b"0"),
]

print(md5(b"".join(fields)).hexdigest()[:16])
