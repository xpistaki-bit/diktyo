"""DHCP-Anfragen auswerten und das Betriebssystem bzw. die Geräteart schätzen (Fingerprinting).

Ein DHCP-Client verrät sich durch die Liste der erfragten Optionen (Option 55, „Parameter Request List“, Reihenfolge
zählt), seine Herstellerkennung (Option 60, „Vendor Class“) und den Hostnamen (Option 12). Die Tabelle SIGS enthält
bekannte, gut belegte Muster; alles andere bleibt „unbekannt“, die Rohwerte stehen trotzdem am Gerät. Wer mehr will,
trägt in der Geräteerkennung eigene Regeln mit dem Feld „dhcp“ ein oder nutzt Fingerbank (dort werden die Rohwerte
mitgeschickt).
"""
import ipaddress
import re
import struct

MAGIC = b"\x63\x82\x53\x63"
MSG = {1: "discover", 3: "request", 4: "decline", 7: "release", 8: "inform"}

# (Feld, Muster, Betriebssystem, Geräteart oder None, Sicherheit 0–100)
SIGS = [
    ("vendor", r"^MSFT 5\.0", "Windows", "computer", 70),
    ("vendor", r"^android-dhcp-(\d+)", "Android {0}", "phone", 70),
    ("vendor", r"^dhcpcd-[\d.]+:Linux-[^:]*:(aarch64|armv\dl)", "Linux (ARM, z. B. Raspberry Pi)", None, 45),
    ("vendor", r"^dhcpcd-[\d.]+:Linux", "Linux (dhcpcd)", None, 40),
    ("vendor", r"^dhcpcd-[\d.]+:NetBSD|^dhcpcd-[\d.]+:FreeBSD", "BSD (dhcpcd)", None, 40),
    ("vendor", r"^udhcp\b", "Linux/BusyBox (eingebettet)", None, 40),
    ("prl", r"^1,3,6,15,31,33,43,44,46,47,119,121,249,252$", "Windows", "computer", 60),
    ("prl", r"^1,3,6,15,31,33,43,44,46,47,121,249,252$", "Windows", "computer", 55),
    ("prl", r"^1,121,3,6,15,108,114,119,252,95,44,46$", "macOS", "computer", 60),
    ("prl", r"^1,121,3,6,15,119,252,95,44,46$", "macOS", "computer", 55),
    ("prl", r"^1,121,3,6,15,108,114,119,252$", "iOS/iPadOS", "phone", 55),
    ("prl", r"^1,121,3,6,15,119,252$", "iOS/iPadOS", "phone", 50),
    ("prl", r"^1,3,6,15,26,28,51,58,59(,43)?(,114)?(,108)?$", "Android", "phone", 50),
    ("prl", r"^1,28,2,3,15,6,119,12,44,47,26,121,42$", "Linux (dhclient)", None, 45),
    ("prl", r"^1,3,28,6(,42)?$", "eingebettet (lwIP, z. B. ESP32/ESP8266)", "iot", 45),
]
_SIGS = [(f, re.compile(p), os_, typ, conf) for f, p, os_, typ, conf in SIGS]


def guess(prl, vendor):
    """-> dict(os, type, confidence, by) oder None"""
    for field, rx, os_, typ, conf in _SIGS:
        m = rx.search(vendor if field == "vendor" else prl)
        if m:
            return dict(os=os_.format(*m.groups()), type=typ, confidence=conf, by=field)
    return None


def _text(b):
    return b.decode("utf-8", "replace").strip("\x00 ").strip()[:120]


def parse_dhcp(payload):
    """BOOTP/DHCP-Nutzdaten (UDP) einer Client-Anfrage. -> dict oder None"""
    if len(payload) < 240 or payload[0] != 1 or payload[236:240] != MAGIC:
        return None
    hlen = payload[2]
    if payload[1] != 1 or hlen != 6:  # nur Ethernet
        return None
    mac = ":".join(f"{x:02X}" for x in payload[28:34])
    ciaddr = str(ipaddress.IPv4Address(payload[12:16]))
    opts, order, i = {}, [], 240
    while i < len(payload):
        code = payload[i]
        if code == 255:
            break
        if code == 0:
            i += 1
            continue
        if i + 1 >= len(payload):
            break
        n = payload[i + 1]
        opts[code] = payload[i + 2:i + 2 + n]
        order.append(code)
        i += 2 + n
    mt = opts.get(53, b"\x00")[0] if opts.get(53) else 0
    if mt not in MSG:
        return None
    prl = ",".join(str(x) for x in opts.get(55, b""))
    vendor = _text(opts.get(60, b""))
    host = _text(opts.get(12, b""))
    if not host and len(opts.get(81, b"")) > 3:  # Option 81 (FQDN): Flags, 2 Bytes, dann Name (Bit E: als DNS-Labels)
        raw = opts[81][3:]
        host = _text(b".".join(_labels(raw))) if opts[81][0] & 0x04 else _text(raw)
    req = str(ipaddress.IPv4Address(opts[50])) if len(opts.get(50, b"")) == 4 else ""
    return dict(mac=mac, msg=MSG[mt], prl=prl, vendor=vendor, hostname=host.split(".")[0] if host else "",
                ip=req or (ciaddr if ciaddr != "0.0.0.0" else ""), options=",".join(str(x) for x in order))


def _labels(raw):
    j = 0
    while j < len(raw) and raw[j]:
        yield raw[j + 1:j + 1 + raw[j]]
        j += 1 + raw[j]


def parse_frame(frame):
    """Ethernet-Rahmen (IPv4/UDP an Port 67). -> dict oder None"""
    if len(frame) < 42 or frame[12:14] != b"\x08\x00":
        return None
    ihl = (frame[14] & 0x0F) * 4
    if frame[23] != 17:
        return None
    u = 14 + ihl
    dport = struct.unpack("!H", frame[u + 2:u + 4])[0]
    if dport != 67:
        return None
    return parse_dhcp(frame[u + 8:])
