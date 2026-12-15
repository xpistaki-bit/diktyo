"""Treiber Telekom Speedport (Smart 3, Smart 4, Smart 4 Plus; ältere Modelle mit unverschlüsselten JSON-Seiten).

Die Weboberfläche lädt ihre Daten aus /data/*.json. Ab dem Speedport Smart sind die Antworten mit AES-CCM verschlüsselt
(fester Schlüssel für die öffentlichen Seiten, Nonce = erste 8 Byte des Schlüssels, 16 Byte Prüfwert am Ende). Status.json
(Modell, Firmware, Seriennummer, DSL, Online-Status, WLAN-Namen) und DeviceList.json (verbundene Geräte mit MAC, IP,
Name, LAN/WLAN, Signal) liefert der Router ohne Anmeldung – das Gerätepasswort braucht díktyo nur für die WAN-Adressen
(IPData.json). Die Anmeldung: Challenge holen (verschlüsselter POST getChallenge=1), sha256(challenge:passwort) senden;
danach entschlüsselt der Challenge-Schlüssel die geschützten Seiten. Schreibbefehle schickt díktyo keine.
Nach mehreren falschen Passwörtern sperrt der Speedport die Anmeldung – díktyo versucht es dann erst nach einer Pause.
"""
import hashlib
import json
import re
import time

import httpx
from cryptography.hazmat.primitives.ciphers.aead import AESCCM

from .controller import DriverError

NAME = "Telekom Speedport"
DEFAULT_INTERVAL = 300
FIELDS = [
    dict(key="host", label="Adresse", type="text", default="speedport.ip", required=True, placeholder="speedport.ip oder 192.168.2.1"),
    dict(key="https", label="Protokoll", type="select", default="no", options=[["no", "HTTP"], ["yes", "HTTPS"]]),
    dict(key="password", label="Gerätepasswort (optional, nur für WAN-Adressen)", type="password", default="", secret=True),
]
CAN_BACKUP = False
DEFAULT_KEY = "cdc0cac1280b516e674f0057e4929bca84447cca8425007e33a88a5cf598a190"
LOGIN_PAUSE = 30 * 60  # nach abgelehnter Anmeldung so lange nicht erneut versuchen (Sperre am Gerät vermeiden)


def decode(text, key=DEFAULT_KEY):
    """Antwort einer /data-Seite -> Liste aus {varid, varvalue}; verschlüsselt (Hex) oder schon JSON."""
    text = (text or "").strip()
    if text.startswith(("[", "{")):
        return json.loads(text)
    try:
        raw = bytes.fromhex(text)
        k = bytes.fromhex(key)
        plain = AESCCM(k, tag_length=16).decrypt(k[:8], raw, None)
    except Exception:
        raise DriverError("Antwort des Speedport nicht lesbar (falscher Schlüssel oder kein Speedport)")
    return json.loads(plain.decode("utf-8", "replace"))


def encode(text, key=DEFAULT_KEY):
    k = bytes.fromhex(key)
    return AESCCM(k, tag_length=16).encrypt(k[:8], text.encode(), None).hex()


def flat(data):
    """[{varid, varvalue}] -> dict; Listen (varvalue ist wieder eine Liste) werden je varid gesammelt."""
    out = {}
    for item in data if isinstance(data, list) else []:
        vid, val = item.get("varid"), item.get("varvalue")
        if isinstance(val, list):
            out.setdefault(vid, []).append({x.get("varid"): x.get("varvalue") for x in val})
        else:
            out[vid] = val
    return out


def _mac(v):
    v = re.sub(r"[^0-9A-Fa-f]", "", v or "")
    return ":".join(v[i:i + 2] for i in range(0, 12, 2)).upper() if len(v) == 12 else ""


def parse_devices(d):
    """DeviceList.json (flach) -> Clients im Format der Router-Treiber."""
    out = []
    for key, medium, band in (("addmlandevice", "lan", ""), ("addmwlandevice", "wlan", "2.4 GHz"), ("addmwlan5device", "wlan", "5 GHz"), ("addmdevice", None, "")):
        for x in d.get(key, []):
            mac = _mac(x.get("mdevice_mac"))
            if not mac:
                continue
            typ = str(x.get("mdevice_type") or "0")
            m = medium or ("lan" if typ == "0" else "wlan")
            b = band or ({"1": "2.4 GHz", "2": "5 GHz"}.get(typ, "") if m == "wlan" else "")
            ip = x.get("mdevice_ipv4") or ""
            rssi = x.get("mdevice_rssi") or ""
            out.append(dict(mac=mac, ip="" if ip in ("0.0.0.0", "") else ip, name=x.get("mdevice_name") or "", online=str(x.get("mdevice_connected", "1")) == "1",
                            medium=m, band=b, ssid="", parent_ap="", signal=f"{rssi} dBm" if m == "wlan" and rssi not in ("", "0") else "",
                            link=x.get("mdevice_downspeed") or "", guest=str(x.get("mdevice_guest") or "0") == "1", blocked=False, vendor="", model=""))
    seen, uniq = set(), []
    for c in out:
        if c["mac"] not in seen:
            seen.add(c["mac"])
            uniq.append(c)
    return uniq


class Session:
    def __init__(self, conf, state):
        self.conf, self.state = conf, state
        scheme = "https" if conf.get("https") == "yes" else "http"
        self.base = f"{scheme}://{conf['host'].strip()}"
        self.cl = httpx.Client(base_url=self.base, timeout=12, verify=False, follow_redirects=False,
                               headers={"User-Agent": "Mozilla/5.0 (diktyo)"})
        self.key = ""

    def __enter__(self):
        return self

    def __exit__(self, *a):
        self.cl.close()

    def token(self, referer="/"):
        """httoken der Seite (Schutz gegen fremde Formulare) – der Speedport erwartet ihn bei Anmeldung und geschützten Seiten."""
        try:
            m = re.search(r"httoken\s*=\s*(\d+)", self.cl.get(referer).text)
        except httpx.HTTPError:
            return ""
        return m.group(1) if m else ""

    def get(self, page, key=DEFAULT_KEY, referer=""):
        params = {}
        if referer:
            tok = self.token(referer)
            if tok:
                params["_tn"] = tok
        try:
            r = self.cl.get(f"/data/{page}", params=params, headers={"Referer": f"{self.base}{referer or '/'}"})
        except httpx.HTTPError as ex:
            raise DriverError(f"Speedport nicht erreichbar ({ex.__class__.__name__})")
        if r.status_code != 200:
            raise DriverError(f"Speedport antwortet mit HTTP {r.status_code} auf {page}")
        return flat(decode(r.text, key))

    def _post(self, page, body, key):
        r = self.cl.post(f"/data/{page}", content=encode(body, key), headers={"Referer": f"{self.base}/"})
        return flat(decode(r.text, key))

    def login(self):
        pw = self.conf.get("password") or ""
        if not pw:
            return False
        until = self.state.get("login_paused_until", 0)
        if until > time.time():
            return False
        try:
            tok = self.token("/")
            ch = self._post("Login.json", "getChallenge=1" + (f"&httoken={tok}" if tok else ""), DEFAULT_KEY).get("challenge", "")
            if not ch:
                return False
            res = self._post("Login.json", "showpw=0&password=" + hashlib.sha256(f"{ch}:{pw}".encode()).hexdigest(), DEFAULT_KEY)
        except (httpx.HTTPError, DriverError):
            return False
        if res.get("login") == "success":
            self.key = ch
            self.state.pop("login_paused_until", None)
            self.state.pop("login_error", None)
            return True
        self.state["login_paused_until"] = time.time() + LOGIN_PAUSE
        self.state["login_error"] = "gesperrt" if res.get("login_locked") else "abgelehnt"
        return False


def poll(conf, state):
    with Session(conf, state) as s:
        st = s.get("Status.json")
        clients = parse_devices(s.get("DeviceList.json"))
        ipdata = {}
        if s.login():
            try:
                ipdata = s.get("IPData.json", s.key, "/html/content/internet/con_ipdata.html")
            except DriverError:
                ipdata = {}
    model = st.get("device_name") or "Speedport"
    fw = st.get("firmware_version") or ""
    online = (st.get("onlinestatus") or "").lower()
    res = dict(info=dict(model=model, name=model, serial=st.get("serial_number", ""), firmware=fw, hardware="", mode="Router", mac="", vendor="Telekom",
                         ssid=st.get("wlan_ssid") or "", guest_ssid=st.get("wlan_guest_ssid") or "", wlan=str(st.get("use_wlan", "")) == "1",
                         guest_wlan=str(st.get("wlan_guest_active", "")) == "1"),
               nodes=[], clients=clients)
    wan = dict(connected=online == "online" if online else None)
    for k, src in (("max_down", "dsl_downstream"), ("max_up", "dsl_upstream")):
        try:
            v = int(st.get(src) or 0)
            if v:
                wan[k] = v * 1000  # kbit/s -> bit/s
        except ValueError:
            pass
    if ipdata:
        wan["ip"] = ipdata.get("public_ip_v4") or ""
        wan["ip6"] = ipdata.get("public_ip_v6") or ""
    res["wan"] = wan
    if fw:
        res["firmware"] = dict(installed=fw, latest="", update=None)
    if conf.get("password") and state.get("login_error"):
        res["login_note"] = ("Anmeldung gesperrt – der Speedport lässt nach falschen Passwörtern eine Pause; díktyo versucht es in 30 Minuten wieder."
                             if state["login_error"] == "gesperrt" else "Gerätepasswort abgelehnt – WAN-Adressen fehlen. Passwort prüfen (steht auf der Rückseite).")
    return res, dict(clients=sum(1 for c in clients if c["online"])), state


def test(conf):
    st = {}
    res, _, st = poll(conf, st)
    if conf.get("password") and st.get("login_error"):
        raise DriverError(res.get("login_note") or "Anmeldung fehlgeschlagen")
    i = res["info"]
    return dict(model=i["model"], firmware=i["firmware"], clients=len(res["clients"]), nodes=0)


def action(conf, state, kind, params):
    raise DriverError("Diese Integration kann nur lesen")
