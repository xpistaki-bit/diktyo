"""Treiber Kameras und Rekorder über ONVIF (Reolink, Hikvision, Dahua, Axis, Amcrest, Annke, TP-Link Tapo/VIGI …).

ONVIF ist SOAP über HTTP (Port 80, bei Reolink 8000, bei manchen 8080/2020). Je Adresse:
- GetSystemDateAndTime (ohne Anmeldung): Erreichbarkeit und Uhrzeit der Kamera – die Anmeldung (WS-UsernameToken,
  Passwort als SHA-1-Digest aus Nonce + Zeitstempel + Passwort) muss in der Zeit der Kamera erfolgen, sonst lehnt sie ab;
  eine falsch gehende Kamera-Uhr wird gemeldet.
- GetDeviceInformation: Hersteller, Modell, Firmware, Seriennummer.
- GetNetworkInterfaces: MAC-Adresse (für die Zuordnung zum Gerät in díktyo).
- GetCapabilities + GetVideoSources: Zahl der Videokanäle (Rekorder/NVR: mehrere).
Nur lesend. Die Antworten werden ohne XML-Parser gelesen (nur Textwerte einzelner Elemente, keine Entitäten).
"""
import base64
import datetime as dt
import hashlib
import os
import re

import httpx

from .controller import DriverError

NAME = "Kameras / Rekorder (ONVIF)"
DEFAULT_INTERVAL = 900
FIELDS = [
    dict(key="host", label="Adressen", type="text", default="", required=True, placeholder="z. B. 192.168.1.60, 192.168.1.61:8000 (Reolink: Port 8000)"),
    dict(key="username", label="Benutzer", type="text", default="admin"),
    dict(key="password", label="Passwort", type="password", default="", secret=True),
]
CAN_BACKUP = False
TIMEOUT = 6
DRIFT_S = 120  # ab dieser Abweichung der Kamera-Uhr ein Hinweis

NS = ('xmlns:s="http://www.w3.org/2003/05/soap-envelope" xmlns:tds="http://www.onvif.org/ver10/device/wsdl" '
      'xmlns:trt="http://www.onvif.org/ver10/media/wsdl" xmlns:tt="http://www.onvif.org/ver10/schema"')
WSSE = "http://docs.oasis-open.org/wss/2004/01/oasis-200401-wss-wssecurity-secext-1.0.xsd"
WSU = "http://docs.oasis-open.org/wss/2004/01/oasis-200401-wss-wssecurity-utility-1.0.xsd"
DIGEST = "http://docs.oasis-open.org/wss/2004/01/oasis-200401-wss-username-token-profile-1.0#PasswordDigest"
B64 = "http://docs.oasis-open.org/wss/2004/01/oasis-200401-soap-message-security-1.0#Base64Binary"
VENDORS = {"hikvision": "Hikvision", "reolink": "Reolink", "dahua": "Dahua", "axis": "Axis", "amcrest": "Amcrest", "annke": "Annke",
           "tp-link": "TP-Link", "uniview": "Uniview", "hanwha": "Hanwha", "foscam": "Foscam", "imou": "Imou", "ezviz": "EZVIZ"}


def targets(text):
    """'192.0.2.5, 192.0.2.6:8000' -> [(host, port)]"""
    out = []
    for part in re.split(r"[\s,;]+", text or ""):
        part = part.strip().removeprefix("http://").rstrip("/")
        if not part:
            continue
        m = re.fullmatch(r"\[?([^\]]+?)\]?(?::(\d+))?", part)
        if m and (m.group(1), int(m.group(2) or 80)) not in out:
            out.append((m.group(1), int(m.group(2) or 80)))
    return out


def vals(text, tag):
    """Textwerte aller Elemente <ns:tag>…</ns:tag> (Namensraum egal)."""
    return [x.strip() for x in re.findall(rf"<(?:[\w-]+:)?{tag}(?:\s[^>]*)?>([^<]*)</(?:[\w-]+:)?{tag}>", text or "")]


def val(text, tag):
    v = vals(text, tag)
    return v[0] if v else ""


def security(user, pw, created):
    nonce = os.urandom(16)
    stamp = created.strftime("%Y-%m-%dT%H:%M:%S.000Z")
    digest = base64.b64encode(hashlib.sha1(nonce + stamp.encode() + pw.encode()).digest()).decode()
    return (f'<s:Header><wsse:Security xmlns:wsse="{WSSE}" xmlns:wsu="{WSU}" s:mustUnderstand="1"><wsse:UsernameToken>'
            f"<wsse:Username>{_esc(user)}</wsse:Username><wsse:Password Type=\"{DIGEST}\">{digest}</wsse:Password>"
            f'<wsse:Nonce EncodingType="{B64}">{base64.b64encode(nonce).decode()}</wsse:Nonce><wsu:Created>{stamp}</wsu:Created>'
            "</wsse:UsernameToken></wsse:Security></s:Header>")


def _esc(s):
    return (s or "").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


class Camera:
    def __init__(self, host, port, conf, cl):
        self.host, self.port, self.conf, self.cl = host, port, conf, cl
        self.url = f"http://{host}:{port}/onvif/device_service" if ":" not in host else f"http://[{host}]:{port}/onvif/device_service"
        self.offset = dt.timedelta(0)

    def call(self, body, url=None, auth=True):
        head = security(self.conf.get("username") or "admin", self.conf.get("password") or "", dt.datetime.now(dt.timezone.utc) + self.offset) if auth else ""
        env = f'<?xml version="1.0" encoding="UTF-8"?><s:Envelope {NS}>{head}<s:Body>{body}</s:Body></s:Envelope>'
        r = self.cl.post(url or self.url, content=env.encode(), headers={"Content-Type": "application/soap+xml; charset=utf-8"})
        if r.status_code in (400, 401, 500) and re.search(r"NotAuthorized|FailedAuthentication|InvalidSecurity|Sender not Authorized", r.text, re.I):
            raise DriverError("Anmeldung abgelehnt – Benutzer und Passwort prüfen (ONVIF-Benutzer ist bei manchen Kameras ein eigener Benutzer)")
        if r.status_code == 401:
            raise DriverError("Anmeldung abgelehnt – Benutzer und Passwort prüfen (ONVIF-Benutzer ist bei manchen Kameras ein eigener Benutzer)")
        if r.status_code >= 400:
            raise DriverError(f"Kamera antwortet mit HTTP {r.status_code}")
        return r.text

    def clock(self):
        t = self.call("<tds:GetSystemDateAndTime/>", auth=False)
        utc = re.search(r"UTCDateTime>(.*?)</(?:[\w-]+:)?UTCDateTime", t, re.S)
        if not utc:
            return None
        part = utc.group(1)
        try:
            cam = dt.datetime(int(val(part, "Year")), int(val(part, "Month")), int(val(part, "Day")), int(val(part, "Hour")),
                              int(val(part, "Minute")), int(val(part, "Second")), tzinfo=dt.timezone.utc)
        except ValueError:
            return None
        self.offset = cam - dt.datetime.now(dt.timezone.utc)
        return self.offset.total_seconds()

    def read(self):
        drift = self.clock()
        info = self.call("<tds:GetDeviceInformation/>")
        out = dict(ip=self.host, port=self.port, manufacturer=val(info, "Manufacturer"), model=val(info, "Model"), serial=val(info, "SerialNumber"),
                   hardware=val(info, "HardwareId"), drift_s=round(drift) if drift is not None else None)
        fw = val(info, "FirmwareVersion")
        if fw:
            out["firmware"] = dict(installed=fw, latest="", update=None)
        try:
            net = self.call("<tds:GetNetworkInterfaces/>")
            macs = [m for m in (_mac(x) for x in vals(net, "HwAddress")) if m]
            out["mac"] = macs[0] if macs else ""
        except DriverError:
            out["mac"] = ""
        try:
            name = val(self.call("<tds:GetHostname/>"), "Name")
            out["hostname"] = name
        except DriverError:
            out["hostname"] = ""
        try:
            caps = self.call('<tds:GetCapabilities><tds:Category>Media</tds:Category></tds:GetCapabilities>')
            media = re.search(r"<(?:[\w-]+:)?Media>.*?<(?:[\w-]+:)?XAddr>([^<]+)</", caps, re.S)
            if media:
                murl = re.sub(r"^(https?://)[^/]+", rf"\g<1>{self.host if ':' not in self.host else '[' + self.host + ']'}:{self.port}", media.group(1).strip())
                src = self.call("<trt:GetVideoSources/>", murl)
                out["channels"] = len(re.findall(r"<(?:[\w-]+:)?VideoSources[\s>]", src))
        except (DriverError, httpx.HTTPError):
            pass
        out["vendor"] = vendor(out["manufacturer"], out["model"])
        return out


def vendor(manufacturer, model=""):
    m = f"{manufacturer} {model}".lower()
    return next((v for k, v in VENDORS.items() if k in m), manufacturer.strip()[:40])


def _mac(v):
    v = re.sub(r"[^0-9A-Fa-f]", "", v or "")
    return ":".join(v[i:i + 2] for i in range(0, 12, 2)).upper() if len(v) == 12 and v != "0" * 12 else ""


def poll(conf, state):
    tg = targets(conf.get("host"))
    if not tg:
        raise DriverError("Mindestens eine Adresse eintragen")
    devices, errors = [], []
    with httpx.Client(timeout=TIMEOUT, follow_redirects=False) as cl:
        for host, port in tg:
            try:
                devices.append(Camera(host, port, conf, cl).read())
            except DriverError as ex:
                errors.append(dict(ip=host, port=port, error=str(ex)))
            except httpx.HTTPError as ex:
                errors.append(dict(ip=host, port=port, error=f"nicht erreichbar ({ex.__class__.__name__})"))
    if not devices:
        raise DriverError(errors[0]["error"] if len(errors) == 1 else "Keine Kamera hat geantwortet: " + "; ".join(f"{e['ip']}: {e['error']}" for e in errors[:4]))
    return dict(devices=devices, errors=errors), dict(cameras=len(devices), channels=sum(d.get("channels") or 1 for d in devices)), state


def test(conf):
    res, m, _ = poll(conf, {})
    d = res["devices"][0]
    return dict(model=f"{d['vendor']} {d['model']}".strip(), firmware=(d.get("firmware") or {}).get("installed", ""), cameras=m["cameras"],
                channels=m["channels"], errors=len(res["errors"]))


def action(conf, state, kind, params):
    raise DriverError("Diese Integration kann nur lesen")
