"""Treiber Netgear-Router und Orbi-Mesh (SOAP-Schnittstelle der Netgear-App, „Genie“): Modell, Firmware mit
Update-Hinweis, verbundene Geräte mit WLAN-Band, Signal und Zugangspunkt, Orbi-Satelliten. Nur lesend.

Ablauf: POST /soap/server_sa/ (Port 5000 oder 80, bei manchen Orbi/Nighthawk 443 mit HTTPS) – Anmeldung
DeviceConfig:1#SOAPLogin (ältere Firmware: ParentalControl:1#Authenticate), danach DeviceInfo:1#GetInfo,
DeviceInfo:1#GetAttachDevice2 (ältere Firmware: GetAttachDevice als „@“/„;“-Liste), DeviceInfo:1#GetCurrentSatellites
(nur Orbi) und DeviceConfig:1#CheckNewFirmware. Die Sitzung hängt am Cookie; Schreibbefehle schickt díktyo keine.
Smart-Switches der Plus-Reihe haben keine solche Schnittstelle (und kein SNMP) – managed Switches über SNMP einbinden.
Antworten werden mit regulären Ausdrücken gelesen (kein XML-Parser mit Entitäten).
"""
import html
import re

import httpx

from .controller import DriverError

NAME = "Netgear-Router / Orbi"
DEFAULT_INTERVAL = 300
FIELDS = [
    dict(key="host", label="Adresse", type="text", default="", required=True, placeholder="z. B. 192.168.1.1 oder routerlogin.net"),
    dict(key="port", label="Port (leer = automatisch 5000, 80, 443)", type="number", default=""),
    dict(key="username", label="Benutzer", type="text", default="admin"),
    dict(key="password", label="Passwort (Router-Admin)", type="password", default="", secret=True),
]
CAN_BACKUP = False
PREFIX = "urn:NETGEAR-ROUTER:service:"
SESSION = "A7D88AE69687E58D9A00"  # feste Sitzungskennung wie in der Netgear-App; die Anmeldung gilt über das Cookie
OK_CODES = ("0", "000", "001")


def _envelope(service, method, params=""):
    return ('<?xml version="1.0" encoding="utf-8" ?>'
            '<SOAP-ENV:Envelope xmlns:SOAP-ENV="http://schemas.xmlsoap.org/soap/envelope/">'
            f'<SOAP-ENV:Header><SessionID>{SESSION}</SessionID></SOAP-ENV:Header>'
            f'<SOAP-ENV:Body><M1:{method} xmlns:M1="{PREFIX}{service}">{params}</M1:{method}></SOAP-ENV:Body></SOAP-ENV:Envelope>')


def _fields(text):
    """Blatt-Elemente einer Antwort -> {Name: Text} (letzter Wert gewinnt)."""
    return {m.group(1): html.unescape(m.group(2)).strip() for m in re.finditer(r"<(?:\w+:)?(\w+)>([^<]*)</(?:\w+:)?\1>", text or "")}


def _blocks(text, tag):
    return [_fields(m.group(1)) for m in re.finditer(rf"<{tag}>(.*?)</{tag}>", text or "", re.S)]


def _code(text):
    m = re.search(r"<ResponseCode>\s*(-?\d+)\s*</ResponseCode>", text or "")
    return m.group(1) if m else None


class Session:
    def __init__(self, conf):
        self.conf, self.cl, self.url = conf, None, None

    def __enter__(self):
        return self

    def __exit__(self, *a):
        if self.cl:
            self.cl.close()

    def _post(self, service, method, params=""):
        try:
            r = self.cl.post(self.url, content=_envelope(service, method, params).encode(),
                             headers={"SOAPAction": f"{PREFIX}{service}#{method}", "Content-Type": "text/xml; charset=utf-8"})
        except httpx.HTTPError as ex:
            raise DriverError(f"Netgear nicht erreichbar: {ex}")
        return r

    def connect(self):
        host = self.conf["host"].strip()
        ports = [int(self.conf["port"])] if self.conf.get("port") else [5000, 80, 443]
        last = None
        for p in ports:
            scheme = "https" if p == 443 else "http"
            self.cl = httpx.Client(verify=False, timeout=12, follow_redirects=False)
            self.url = f"{scheme}://{host}:{p}/soap/server_sa/"
            try:
                r = self.cl.post(self.url, content=_envelope("DeviceInfo:1", "GetInfo").encode(),
                                 headers={"SOAPAction": f"{PREFIX}DeviceInfo:1#GetInfo", "Content-Type": "text/xml; charset=utf-8"})
                if "ResponseCode" in r.text or "Envelope" in r.text:
                    return self
                last = f"Port {p}: keine SOAP-Antwort (HTTP {r.status_code})"
            except httpx.HTTPError as ex:
                last = f"Port {p}: {ex}"
            self.cl.close()
            self.cl = None
        raise DriverError(f"Keine Netgear-SOAP-Schnittstelle gefunden ({last})")

    def login(self):
        user = html.escape(self.conf.get("username") or "admin")
        pw = html.escape(self.conf.get("password") or "")
        r = self._post("DeviceConfig:1", "SOAPLogin", f"<Username>{user}</Username><Password>{pw}</Password>")
        code = _code(r.text)
        if code in OK_CODES:
            return
        r2 = self._post("ParentalControl:1", "Authenticate", f"<NewUsername>{user}</NewUsername><NewPassword>{pw}</NewPassword>")
        if _code(r2.text) in OK_CODES:
            return
        if "401" in (code, _code(r2.text)) or r.status_code == 401:
            raise DriverError("Netgear: Benutzer oder Passwort falsch")
        raise DriverError(f"Netgear: Anmeldung abgelehnt (Code {code or r.status_code})")

    def call(self, service, method, params="", optional=False):
        r = self._post(service, method, params)
        code = _code(r.text)
        if code in OK_CODES:
            return r.text
        if optional:
            return None
        if code == "401":
            raise DriverError("Netgear: Sitzung abgelehnt – Benutzer/Passwort prüfen")
        raise DriverError(f"Netgear: {method} nicht möglich (Code {code or r.status_code})")


def _mac(s):
    s = re.sub(r"[^0-9A-Fa-f]", "", str(s or ""))
    return ":".join(s[i:i + 2] for i in range(0, 12, 2)).upper() if len(s) == 12 else ""


def _band(conn):
    c = str(conn or "").lower()
    if "wired" in c or c in ("lan", "ethernet", "eth"):
        return "lan", ""
    for b in ("6", "5", "2.4"):
        if c.startswith(b) or f"{b}g" in c:
            return "wlan", f"{b} GHz"
    return ("wlan", "") if c else ("lan", "")


def parse_attached2(text):
    out = []
    for d in _blocks(text, "Device"):
        mac = _mac(d.get("MAC"))
        if not mac:
            continue
        medium, band = _band(d.get("ConnectionType"))
        out.append(dict(mac=mac, ip=d.get("IP", "") if d.get("IP") not in ("0.0.0.0", "--") else "", name=d.get("Name", "") if d.get("Name") != "--" else "",
                        online=True, medium=medium, band=band, ssid=d.get("SSID", ""), parent_ap=_mac(d.get("ConnAPMAC")),
                        signal=d.get("SignalStrength", "") if medium == "wlan" else "", link=d.get("Linkspeed", ""),
                        vendor=d.get("DeviceBrand", ""), model=d.get("DeviceModel", ""), blocked=d.get("AllowOrBlock", "").lower() == "block",
                        guest=any(w in d.get("SSID", "").lower() for w in ("guest", "gast"))))
    return out


def parse_attached_old(raw):
    """„3@1;192.168.1.2;nas;AA:BB:..;wired;;;Allow@2;…“ -> Clients"""
    out = []
    parts = str(raw or "").split("@")
    for p in parts[1:]:
        f = p.split(";")
        if len(f) < 5:
            continue
        mac = _mac(f[3])
        if not mac:
            continue
        medium, band = _band("wired" if f[4].lower() == "wired" else (f[4] if f[4].lower() != "wireless" else "wlan"))
        if f[4].lower() == "wireless":
            medium = "wlan"
        out.append(dict(mac=mac, ip=f[1] if f[1] not in ("0.0.0.0", "--") else "", name=f[2] if f[2] != "--" else "", online=True, medium=medium, band=band,
                        ssid="", parent_ap="", signal=f[6] if len(f) > 6 and medium == "wlan" else "", link=f[5] if len(f) > 5 else "",
                        vendor="", model="", blocked=len(f) > 7 and f[7].lower() == "block", guest=False))
    return out


def parse_satellites(text):
    nodes = []
    for s in _blocks(text, "Satellite"):
        mac = _mac(s.get("MAC") or s.get("MACAddress"))
        if not mac:
            continue
        conn = (s.get("BackhaulConnectionType") or s.get("ConnectionType") or s.get("BHConnType") or "").lower()
        nodes.append(dict(mac=mac, ip=s.get("IP") or s.get("IPAddress") or "", name=s.get("DeviceName") or s.get("ModelName") or "Orbi-Satellit",
                          model=s.get("ModelName", ""), firmware=s.get("FirmwareVersion") or s.get("Firmware") or "", serial=s.get("SerialNumber", ""),
                          online=True, level=1, parent_ap=_mac(s.get("ParentMAC") or s.get("ConnectedOrbiMAC") or s.get("UplinkMAC")),
                          aps=[], wired_backhaul="wired" in conn or "ethernet" in conn, signal=s.get("SignalStrength", "")))
    return nodes


def poll(conf, state):
    with Session(conf).connect() as s:
        s.login()
        info = _fields(s.call("DeviceInfo:1", "GetInfo"))
        att = s.call("DeviceInfo:1", "GetAttachDevice2", optional=True)
        if att:
            clients = parse_attached2(att)
        else:
            raw = s.call("DeviceInfo:1", "GetAttachDevice", optional=True)
            clients = parse_attached_old(_fields(raw or "").get("NewAttachDevice", ""))
        sat = s.call("DeviceInfo:1", "GetCurrentSatellites", optional=True)
        nodes = parse_satellites(sat) if sat else []
        fw = _fields(s.call("DeviceConfig:1", "CheckNewFirmware", optional=True) or "")
    model = info.get("ModelName") or info.get("Description") or "Netgear"
    installed = (info.get("Firmwareversion") or fw.get("CurrentVersion") or "").lstrip("Vv")
    latest = (fw.get("NewVersion") or "").lstrip("Vv")
    res = dict(info=dict(model=model, name=info.get("DeviceName") or model, serial=info.get("SerialNumber", ""), firmware=installed,
                         hardware=info.get("Hardwareversion", ""), mode={"0": "Router", "1": "Access Point"}.get(info.get("DeviceMode", ""), info.get("DeviceMode", "")), mac="", vendor="NETGEAR"),
               nodes=nodes, clients=clients)
    res["firmware"] = dict(installed=installed, latest=latest if latest and latest != installed else "",
                           update=bool(latest and latest != installed) if fw else None)
    return res, dict(clients=sum(1 for c in clients if c["online"])), state


def test(conf):
    res, _, _ = poll(conf, {})
    i = res["info"]
    return dict(model=i["model"], firmware=i["firmware"], clients=len(res["clients"]), nodes=len(res["nodes"]))


def action(conf, state, kind, params):
    raise DriverError("Diese Integration kann nur lesen")
