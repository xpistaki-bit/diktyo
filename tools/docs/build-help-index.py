#!/usr/bin/env python3
"""Baut den Suchindex für die Hilfe-Suche (Lupe oben rechts): app/static/helpindex.json.

Quellen: docs/ANLEITUNG.de.md (deutsch) und README.md (englisch), je Abschnitt (## und ###) Überschrift, GitHub-Anker,
Text ohne Markdown und – wenn sich der Abschnitt einem Ort in díktyo zuordnen lässt – der Weg dorthin; dazu die
Integrationen (Treiber) mit ihrem Abschnitt in der Anleitung. Der Index liegt in app/static, damit die Suche auch im
Docker-Image (ohne docs/) und ohne Server-Abfrage funktioniert. Aufruf nach Änderungen an der Anleitung:

    .venv/bin/python tools/docs/build-help-index.py

tests/test_helpindex.py prüft, dass der Index zur Anleitung passt.
"""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
OUT = ROOT / "app/static/helpindex.json"
MAX_TEXT = 1800  # Zeichen Fließtext je Abschnitt für die Volltextsuche

# Ort in díktyo je Abschnitt: erster passender Teil der Überschrift (klein geschrieben) -> Ziel
# Ziel: Reiter eines Profils („tab:…“), Seite („page:…“) oder neue Integration („add:<treiber>“)
ROUTES = [
    ("sicherheits-check", "tab:sicherheit"), ("security", "tab:sicherheit"),
    ("weltkarte", "tab:weltkarte"), ("world map", "tab:weltkarte"),
    ("portfreigaben", "tab:portfreigaben"),
    ("vlan-plan", "tab:vlanplan"), ("vlan plan", "tab:vlanplan"),
    ("verkabelung", "tab:verkabelung"), ("cabling", "tab:verkabelung"),
    ("ansicht b", "tab:topologie"), ("topolog", "tab:topologie"),
    ("verlauf", "tab:verlauf"), ("history", "tab:verlauf"),
    ("auffälligkeiten", "tab:verlauf"), ("anomaly", "tab:verlauf"),
    ("übersicht", "tab:uebersicht"), ("overview", "tab:uebersicht"),
    ("schalten", "tab:aktionen"), ("actions", "tab:aktionen"),
    ("ausgabe", "tab:ausgabe"), ("output", "tab:ausgabe"),
    ("netzscan", "tab:netzscan"), ("network scan", "tab:netzscan"), ("dienste prüfen", "tab:netzscan"),
    ("geräte, ipam", "tab:geraete"), ("devices and network", "tab:geraete"), ("grundriss", "tab:standorte"),
    ("konfigurations-backups", "tab:integrationen"), ("device configuration backups", "tab:integrationen"),
    ("geschwindigkeit", "tab:uebersicht"), ("speed tests", "tab:uebersicht"), ("verbindungsqualität", "tab:uebersicht"),
    ("erreichbarkeit", "tab:integrationen"), ("reachability", "tab:integrationen"), ("dienst-prüfungen", "tab:integrationen"),
    ("parallel polling", "tab:integrationen"), ("integrationen", "tab:integrationen"), ("integrations", "tab:integrationen"),
    ("wlan-kanäle", "tab:integrationen"), ("wi-fi channels", "tab:integrationen"),
    ("mein konto", "page:konto"), ("konto absichern", "page:konto"), ("rest-api", "page:konto"), ("ki-assistenten", "page:konto"),
    ("accounts and profiles", "page:konto"), ("password managers", "page:konto"),
    ("oidc", "page:einstellungen"), ("prometheus", "page:einstellungen"), ("benachrichtigungen", "page:einstellungen"),
    ("notifications", "page:einstellungen"), ("update", "page:einstellungen"), ("backup", "page:einstellungen"),
    ("sicherung", "page:einstellungen"), ("appearance", "page:konto"), ("languages", "page:konto"),
    ("catalog", "page:katalog"), ("doppelte ip", "tab:geraete"), ("database", "page:einstellungen"), ("katalog", "page:katalog"),
]

# Integration -> Anfang der Überschrift in der Anleitung (de) bzw. README (en)
DRIVER_DOCS = {
    "fritzbox": ("FRITZ!Box", "Integrations and monitoring"), "snmp": ("Switch (SNMP)", "Integrations and monitoring"),
    "asuswrt": ("ASUS-Router", "Integrations and monitoring"), "netgear": ("Netgear-Router", "Integrations and monitoring"),
    "speedport": ("Telekom Speedport", "Integrations and monitoring"), "vodafone": ("Telekom Speedport", "Integrations and monitoring"),
    "tplink": ("Telekom Speedport", "Integrations and monitoring"), "edgeos": ("Ubiquiti EdgeRouter", "Integrations and monitoring"),
    "srm": ("Ubiquiti EdgeRouter", "Integrations and monitoring"), "nut": ("USV (NUT)", "Integrations and monitoring"),
    "printer": ("Drucker (SNMP)", "Integrations and monitoring"), "onvif": ("Kameras und Rekorder", "Integrations and monitoring"),
    "proxmox": ("Proxmox VE", "Integrations and monitoring"), "esxi": ("VMware ESXi", "Integrations and monitoring"),
    "xcpng": ("VMware ESXi", "Integrations and monitoring"), "homeassistant": ("Home Assistant", "Integrations and monitoring"),
    "omada": ("TP-Link Omada", "Integrations and monitoring"), "unifi": ("Ubiquiti UniFi", "Integrations and monitoring"),
    "mikrotik": ("MikroTik", "Integrations and monitoring"), "openwrt": ("OpenWrt", "Integrations and monitoring"),
    "opnsense": ("OPNsense", "Integrations and monitoring"), "pfsense": ("pfSense", "Integrations and monitoring"),
    "dnsfilter": ("Pi-hole", "Pi-hole / AdGuard Home"), "ntopng": ("ntopng", "ntopng"), "overlay": ("VPN-Netze", "VPN networks"),
    "radio": ("Zigbee2MQTT", "Zigbee2MQTT"), "nas": ("NAS (", "NAS ("), "dhcpleases": ("DHCP-Leases", "DHCP leases"),
    "shelly": ("Shelly", "Shelly"), "devolo": ("devolo", "Integrations and monitoring"), "docker": ("Docker", "Integrations and monitoring"),
}


def slug(title, seen):
    """Anker wie GitHub: klein, Satzzeichen weg (Buchstaben inkl. Umlaute bleiben), Leerzeichen -> „-“, Dubletten -n."""
    s = re.sub(r"[^\w\- ]", "", title.strip().lower()).replace(" ", "-")
    n = seen.get(s, 0)
    seen[s] = n + 1
    return s if n == 0 else f"{s}-{n}"


def plain(md):
    md = re.sub(r"```.*?```", " ", md, flags=re.S)
    md = re.sub(r"!\[[^\]]*\]\([^)]*\)", " ", md)                 # Bilder
    md = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", md)              # Links -> Text
    md = re.sub(r"<[^>]+>", " ", md)
    md = re.sub(r"[`*_>#|]", " ", md)
    md = re.sub(r"^\s*[-:]{3,}.*$", " ", md, flags=re.M)          # Tabellenlinien
    return re.sub(r"\s+", " ", md).strip()


def route_for(title, parent):
    low = title.lower()
    for key, r in ROUTES:
        if key in low:
            return r
    plow = (parent or "").lower()
    if "integration" in plow:
        return "tab:integrationen"
    for key, r in ROUTES:
        if key in plow:
            return r
    return ""


def sections(path, doc):
    text = path.read_text(encoding="utf-8")
    text = re.sub(r"```.*?```", lambda m: m.group(0).replace("#", " "), text, flags=re.S)  # „#“ in Code ist keine Überschrift
    out, seen, cur, parent = [], {}, None, ""
    for line in text.splitlines():
        m = re.match(r"^(#{1,3}) (.+?)\s*$", line)
        if m:
            title = m.group(2)
            anchor = slug(title, seen)
            if len(m.group(1)) == 1:
                cur = None
                continue
            if len(m.group(1)) == 2:
                parent = title
            cur = dict(doc=doc, title=re.sub(r"^\d+\.\s*", "", title), anchor=anchor, parent=re.sub(r"^\d+\.\s*", "", parent) if len(m.group(1)) == 3 else "",
                       route=route_for(title, parent if len(m.group(1)) == 3 else ""), body=[])
            out.append(cur)
        elif cur is not None:
            cur["body"].append(line)
    for s in out:
        s["text"] = plain("\n".join(s.pop("body")))[:MAX_TEXT]
    return out


def build():
    from app.drivers import DRIVERS
    de = sections(ROOT / "docs/ANLEITUNG.de.md", "de")
    en = sections(ROOT / "README.md", "en")
    drivers = []
    for key, mod in DRIVERS.items():
        dd, ed = DRIVER_DOCS.get(key, ("", ""))
        # deutsch: nur Abschnitte im Kapitel Integrationen (sonst träfe „Docker“ die Installation)
        a_de = next((s["anchor"] for s in de if dd and s["title"].startswith(dd) and "integration" in s["parent"].lower()), "")
        a_en = next((s["anchor"] for s in en if ed and s["title"].startswith(ed)), "")
        drivers.append(dict(key=key, name=mod.NAME, de=a_de, en=a_en))
        for s in de + en:  # Abschnitt einer Integration: Weg „Integrationen → + Name“
            if s["anchor"] in ((a_de,) if s["doc"] == "de" else (a_en,)) and s["title"] != "Integrations and monitoring" and not s["route"].startswith("add:"):
                s["route"] = "add:" + key
    return dict(files={"de": "docs/ANLEITUNG.de.md", "en": "README.md"}, sections=de + en, drivers=drivers)


def render():
    return json.dumps(build(), ensure_ascii=False, separators=(",", ":"), sort_keys=True) + "\n"


if __name__ == "__main__":
    OUT.write_text(render(), encoding="utf-8")
    d = json.loads(OUT.read_text(encoding="utf-8"))
    print(f"{OUT.relative_to(ROOT)}: {len(d['sections'])} Abschnitte, {len(d['drivers'])} Integrationen, {OUT.stat().st_size // 1024} KB")
