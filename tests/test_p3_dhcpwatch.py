"""Passive DHCP-Erkennung: Pakete auswerten (Ethernet/IPv4/UDP/BOOTP), Fingerprint-Schätzung, BPF-Filter, Übernahme in
Profile (bekanntes Gerät aktualisieren, neues Gerät in den Posteingang), Doppelte verwerfen, Regeln mit Feld „dhcp“,
Fingerbank mit DHCP-Werten, Oberfläche/Einstellung."""
import json
import struct

import httpx

from app import dhcpwatch
from app.db import db
from app.scan import dhcpfp, ident
from tests.test_m6 import H, login

WIN_PRL = [1, 3, 6, 15, 31, 33, 43, 44, 46, 47, 119, 121, 249, 252]
IOS_PRL = [1, 121, 3, 6, 15, 108, 114, 119, 252]


def dhcp_frame(mac, msg=3, prl=(), vendor=b"", host=b"", req_ip=None, ciaddr="0.0.0.0", dport=67, fqdn=None):
    mb = bytes(int(x, 16) for x in mac.split(":"))
    bootp = bytearray(240)
    bootp[0:4] = bytes([1, 1, 6, 0])
    bootp[12:16] = bytes(int(x) for x in ciaddr.split("."))
    bootp[28:34] = mb
    bootp[236:240] = dhcpfp.MAGIC
    opts = bytes([53, 1, msg])
    if req_ip:
        opts += bytes([50, 4]) + bytes(int(x) for x in req_ip.split("."))
    if host:
        opts += bytes([12, len(host)]) + host
    if fqdn is not None:
        opts += bytes([81, len(fqdn) + 3, 0x04, 0, 0]) + fqdn
    if vendor:
        opts += bytes([60, len(vendor)]) + vendor
    if prl:
        opts += bytes([55, len(prl)]) + bytes(prl)
    payload = bytes(bootp) + opts + b"\xff"
    udp = struct.pack("!HHHH", 68, dport, 8 + len(payload), 0) + payload
    ip = struct.pack("!BBHHHBBH4s4s", 0x45, 0, 20 + len(udp), 0, 0, 64, 17, 0, b"\0\0\0\0", b"\xff\xff\xff\xff") + udp
    return b"\xff" * 6 + mb + b"\x08\x00" + ip


def test_parse_and_guess():
    f = dhcp_frame("02:00:00:00:00:51", prl=WIN_PRL, vendor=b"MSFT 5.0", host=b"LAPTOP-ANNA", req_ip="192.0.2.51")
    o = dhcpfp.parse_frame(f)
    assert o["mac"] == "02:00:00:00:00:51" and o["msg"] == "request" and o["ip"] == "192.0.2.51" and o["hostname"] == "LAPTOP-ANNA"
    assert o["prl"] == ",".join(map(str, WIN_PRL)) and o["vendor"] == "MSFT 5.0" and o["options"].startswith("53,50,12")
    assert dhcpfp.guess(o["prl"], o["vendor"]) == dict(os="Windows", type="computer", confidence=70, by="vendor")
    assert dhcpfp.guess(",".join(map(str, IOS_PRL)), "")["os"] == "iOS/iPadOS"
    assert dhcpfp.guess("1,3,6", "android-dhcp-9")["os"] == "Android 9"
    assert dhcpfp.guess("1,3,6", "dhcpcd-9.4.1:Linux-6.1.21-v8+:aarch64:BCM2835")["os"].startswith("Linux (ARM")
    assert dhcpfp.guess("1,3,6,99", "") is None
    # Hostname aus Option 81 (DNS-Format), Erneuerung über ciaddr, falscher Port, Antwort des Servers, kaputte Pakete
    o = dhcpfp.parse_frame(dhcp_frame("02:00:00:00:00:52", fqdn=b"\x05pixel\x04home\x00", ciaddr="192.0.2.52"))
    assert o["hostname"] == "pixel" and o["ip"] == "192.0.2.52"
    assert dhcpfp.parse_frame(dhcp_frame("02:00:00:00:00:53", dport=68)) is None
    assert dhcpfp.parse_frame(dhcp_frame("02:00:00:00:00:53", msg=5)) is None  # ACK kommt vom Server
    assert dhcpfp.parse_frame(b"\x00" * 30) is None and dhcpfp.parse_dhcp(b"\x01" * 300) is None
    # BPF-Programm wie „tcpdump -dd 'ip and udp dst port 67'“, je Anweisung 8 Bytes
    assert len(dhcpwatch.BPF) == 11 and all(len(struct.pack("HBBI", *x)) == 8 for x in dhcpwatch.BPF)
    assert dhcpwatch.BPF[8] == (0x15, 0, 1, 67)


def test_handle_known_and_new_devices(monkeypatch):
    dhcpwatch._recent.clear()
    cl = login("dhcp@x.de")
    pid = cl.post("/api/profiles", json={"name": "DHCP"}, headers=H).json()["profile"]["id"]
    P = f"/api/profiles/{pid}"
    cl.post(f"{P}/subnets", json={"cidr": "192.0.2.0/24"}, headers=H)
    known = cl.post(f"{P}/devices", json={"name": "Laptop", "type": "laptop", "status": "confirmed", "mac": "02:00:00:00:00:61",
                                          "ips": [{"address": "192.0.2.61"}]}, headers=H).json()["id"]
    obs = dict(mac="02:00:00:00:00:61", msg="request", prl=",".join(map(str, WIN_PRL)), vendor="MSFT 5.0", hostname="LAPTOP-ANNA",
               ip="192.0.2.61", options="53,50,12,60,55")
    res = dhcpwatch.handle(obs)
    assert res == [(pid, known, False)]
    d = cl.get(f"{P}/devices/{known}").json()
    assert d["dhcp"]["os"] == "Windows" and d["dhcp"]["vendor"] == "MSFT 5.0" and d["hostname"] == "LAPTOP-ANNA" and d["online"] == 1
    assert d["type"] == "laptop"  # bestätigtes Gerät: Art bleibt
    assert dhcpwatch.handle(obs) == []  # doppelt innerhalb einer Minute
    # neues Gerät: sofort im Posteingang, Art aus dem Fingerprint, Ereignis „Neues Gerät“ mit Quelle dhcp
    new = dict(mac="02:00:00:00:00:62", msg="request", prl=",".join(map(str, IOS_PRL)), vendor="", hostname="iPhone-von-Ben",
               ip="192.0.2.62", options="53,55,57,61,50,51,12")
    (p2, did, is_new), = dhcpwatch.handle(new)
    assert p2 == pid and is_new
    d = cl.get(f"{P}/devices/{did}").json()
    assert d["status"] == "discovered" and d["type"] == "phone" and d["dhcp"]["os"] == "iOS/iPadOS"
    assert {"k": "dhcp", "v": "iOS/iPadOS"} in d["ident_full"]["reasons"]
    with db() as c:
        ev = json.loads(c.execute("SELECT data FROM events WHERE profile_id=? AND kind='new_device' ORDER BY id DESC", (pid,)).fetchone()["data"])
    assert ev["source"] == "dhcp" and ev["mac"] == "02:00:00:00:00:62"
    # DISCOVER ohne IP und Adressen außerhalb der Profil-Netze legen nichts an
    assert dhcpwatch.handle(dict(new, mac="02:00:00:00:00:63", msg="discover", ip="")) == []
    assert dhcpwatch.handle(dict(new, mac="02:00:00:00:00:64", ip="203.0.113.9")) == []
    # Liste für die Oberfläche
    r = cl.get(f"{P}/dhcp").json()
    assert {x["mac"] for x in r["seen"]} == {"02:00:00:00:00:61", "02:00:00:00:00:62"} and r["admin"]
    assert next(x for x in r["seen"] if x["mac"] == "02:00:00:00:00:62")["device_status"] == "discovered"
    # Einstellung (Administratoren)
    assert cl.put("/api/dhcp/settings", json={"enabled": False}, headers=H).json()["enabled"] is False
    assert cl.put("/api/dhcp/settings", json={"enabled": True}, headers=H).json()["enabled"] is True


def test_rules_and_fingerbank_with_dhcp(monkeypatch):
    with db() as c:
        rules, index = ident.load_rules(c), ident.catalog_index(c)
    fp = dict(prl="1,3,28,6", vendor="", os="eingebettet (lwIP, z. B. ESP32/ESP8266)", type="iot", confidence=45)
    h = dict(ip="192.0.2.70", mac="02:00:00:00:00:70", vendor="", random=False, hostname="", dhcp=fp)
    i = ident.identify(rules, index, h)
    assert i["type"] == "iot" and {"k": "dhcp", "v": fp["os"]} in i["reasons"]
    assert "prl=1,3,28,6" in ident.facts(h)["dhcp"]
    sent = {}

    class R:
        status_code = 200

        def json(self):
            return {"device_name": "Espressif ESP32", "score": 60}

    def fake_get(url, params=None, timeout=None):
        sent.update(params)
        return R()
    monkeypatch.setattr(httpx, "get", fake_get)
    i = ident.identify(rules, index, dict(h, mac="AA:BB:CC:00:00:70"), fb_key="k")
    assert sent["dhcp_fingerprint"] == "1,3,28,6" and "dhcp_vendor" not in sent and i["fingerbank"]["name"] == "Espressif ESP32"
