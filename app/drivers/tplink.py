"""Treiber TP-Link Deco (Mesh) und Archer (Router mit verschlüsselter LuCI-Weboberfläche, z. B. Archer AX/C6 v3+).

Anmeldung wie die Weboberfläche: POST …/;stok=/login?form=keys (RSA-Schlüssel für das Passwort) und
…/login?form=auth (RSA-Schlüssel für die Signatur und Sequenznummer). Das Passwort geht RSA-verschlüsselt (PKCS#1 v1.5)
in einen mit AES-128-CBC verschlüsselten Rumpf; Schlüssel und IV sind je 16 zufällige Hex-Zeichen. Jede Anfrage trägt
eine Signatur „k=…&i=…&h=md5(benutzer+passwort)&s=seq+länge“ (bei der Anmeldung mit Schlüssel/IV), in 53-Zeichen-Stücken
RSA-verschlüsselt. Die Antwort {"data": base64} wird mit demselben AES-Schlüssel entschlüsselt; danach gelten stok
(im Pfad) und das Cookie sysauth.

Deco (Benutzer immer „admin“, Passwort der Deco-App bzw. des Deco-Kontos lokal): Knoten aus admin/device?form=device_list,
Clients aus admin/client?form=client_list (Namen Base64), WAN aus admin/network?form=wan_ipv4.
Archer: Status und Clients aus admin/status?form=all, Firmware aus admin/firmware?form=upgrade.
Ältere Archer-Firmware ohne diese Verschlüsselung (z. B. Archer C7 v2–v4) wird nicht unterstützt. Nur lesend; am Ende
wird abgemeldet, damit die Weboberfläche frei bleibt.
"""
import base64
import binascii
import hashlib
import json
import os
import re

import httpx
from cryptography.hazmat.primitives import padding as sympad
from cryptography.hazmat.primitives.asymmetric import padding, rsa
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

from .controller import DriverError

NAME = "TP-Link Deco / Archer"
DEFAULT_INTERVAL = 300
FIELDS = [
    dict(key="host", label="Adresse", type="text", default="", required=True, placeholder="z. B. 192.168.68.1 (Deco) oder 192.168.0.1 (Archer)"),
    dict(key="kind", label="Gerät", type="select", default="deco", options=[["deco", "Deco (Mesh)"], ["archer", "Archer (Router)"]]),
    dict(key="https", label="Protokoll", type="select", default="no", options=[["no", "HTTP"], ["yes", "HTTPS"]]),
    dict(key="username", label="Benutzer (Archer)", type="text", default="admin", show=dict(kind="archer")),
    dict(key="password", label="Passwort", type="password", default="", secret=True),
]
CAN_BACKUP = False


class Crypto:
    def __init__(self, key=None, iv=None):
        self.key = key or binascii.b2a_hex(os.urandom(8))
        self.iv = iv or binascii.b2a_hex(os.urandom(8))

    def aes_encrypt(self, text):
        p = sympad.PKCS7(128).padder()
        data = p.update(text.encode()) + p.finalize()
        e = Cipher(algorithms.AES(self.key), modes.CBC(self.iv)).encryptor()
        return base64.b64encode(e.update(data) + e.finalize()).decode()

    def aes_decrypt(self, b64):
        d = Cipher(algorithms.AES(self.key), modes.CBC(self.iv)).decryptor()
        raw = d.update(base64.b64decode(b64)) + d.finalize()
        return raw[:-raw[-1]].decode("utf-8", "ignore") if raw else ""

    @staticmethod
    def rsa_encrypt(text, nn, ee):
        key = rsa.RSAPublicNumbers(int(ee, 16), int(nn, 16)).public_key()
        return key.encrypt(text.encode(), padding.PKCS1v15()).hex()

    def signature(self, seq, login, h, nn, ee):
        s = (f"k={self.key.decode()}&i={self.iv.decode()}&" if login else "") + f"h={h}&s={seq}"
        return "".join(self.rsa_encrypt(s[i:i + 53], nn, ee) for i in range(0, len(s), 53))


def b64name(v):
    """Deco liefert Namen Base64-kodiert – aber nicht immer; nur sicher dekodierbare, lesbare Werte übernehmen."""
    v = v or ""
    try:
        out = base64.b64decode(v, validate=True).decode("utf-8")
        if out and out.isprintable():
            return out
    except (binascii.Error, UnicodeDecodeError, ValueError):
        pass
    return v


def _mac(v):
    v = re.sub(r"[^0-9A-Fa-f]", "", v or "")
    return ":".join(v[i:i + 2] for i in range(0, 12, 2)).upper() if len(v) == 12 else ""


class Session:
    def __init__(self, conf):
        self.deco = (conf.get("kind") or "deco") == "deco"
        self.user = "admin" if self.deco else (conf.get("username") or "admin")
        self.pw = conf.get("password") or ""
        if not self.pw:
            raise DriverError("Passwort angeben")
        scheme = "https" if conf.get("https") == "yes" else "http"
        self.cl = httpx.Client(base_url=f"{scheme}://{conf['host'].strip()}", timeout=20, verify=False, headers={"User-Agent": "Mozilla/5.0 (diktyo)"})
        self.block = "result" if self.deco else "data"
        self.cr, self.stok, self.logged = Crypto(), "", False

    def __enter__(self):
        return self

    def __exit__(self, *a):
        try:
            if self.logged:
                self.call("admin/system?form=logout", {"operation": "logout"}, ignore=True)
        except Exception:
            pass
        self.cl.close()

    def _key(self, form):
        try:
            r = self.cl.post(f"/cgi-bin/luci/;stok=/login?form={form}&operation=read")
            return r.json()[self.block]
        except (httpx.HTTPError, ValueError, KeyError, TypeError):
            raise DriverError("Keine TP-Link-Weboberfläche mit verschlüsselter Anmeldung gefunden (Adresse, Gerät „Deco/Archer“ und Protokoll prüfen)")

    def _body(self, text):
        data = self.cr.aes_encrypt(text)
        sign = self.cr.signature(int(self.seq) + len(data), not self.logged, self.hash, self.nn, self.ee)
        return {"sign": sign, "data": data}

    def login(self):
        pwd = self._key("keys")["password"]
        auth = self._key("auth")
        self.seq, (self.nn, self.ee) = auth["seq"], auth["key"][:2]
        self.hash = hashlib.md5((self.user + self.pw).encode()).hexdigest()
        crypted = Crypto.rsa_encrypt(self.pw, pwd[0], pwd[1])
        text = json.dumps({"params": {"password": crypted}, "operation": "login"}) if self.deco else f"operation=login&password={crypted}&confirm=true"
        r = self.cl.post("/cgi-bin/luci/;stok=/login?form=login", data=self._body(text),
                         headers={"Content-Type": "application/json"} if self.deco else {})
        try:
            res = json.loads(self.cr.aes_decrypt(r.json()["data"]))
            self.stok = res[self.block]["stok"]
        except Exception:
            raise DriverError("Anmeldung abgelehnt – Passwort prüfen (nach mehreren Fehlversuchen sperrt TP-Link die Anmeldung für einige Minuten)")
        m = re.search(r"sysauth=([^;]+)", r.headers.get("set-cookie", ""))
        if m and "sysauth" not in self.cl.cookies:  # httpx übernimmt das Cookie meist selbst
            self.cl.cookies.set("sysauth", m.group(1))
        self.logged = True
        return self

    def call(self, path, payload, ignore=False):
        if not self.deco:  # Archer: Parameter zusätzlich in die Adresse
            path += "".join(f"&{k}={v}" for k, v in payload.items() if f"{k}=" not in path)
        r = self.cl.post(f"/cgi-bin/luci/;stok={self.stok}/{path}", data=self._body(json.dumps(payload)), headers={"Content-Type": "application/json"})
        if ignore:
            return None
        try:
            res = json.loads(self.cr.aes_decrypt(r.json()["data"]))
        except Exception:
            raise DriverError(f"Unerwartete Antwort auf {path.split('?')[0]}")
        ok = res.get("error_code") == 0 if self.deco else res.get("success")
        if not ok:
            raise DriverError(f"TP-Link meldet einen Fehler bei {path.split('?')[0]} ({res.get('error_code', res.get('errorcode', '?'))})")
        return res.get(self.block) or {}


def parse_deco(devices, clients, wan):
    nodes, main = [], {}
    for d in devices:
        mac = _mac(d.get("mac"))
        n = dict(mac=mac, ip=d.get("device_ip") or "", name=b64name(d.get("nickname")) or d.get("device_model") or "Deco", model=d.get("device_model") or "Deco",
                 online=(d.get("group_status") or "connected") == "connected", firmware=d.get("software_ver") or "", hardware=d.get("hardware_ver") or "",
                 level=0 if d.get("role") == "master" else 1, aps=[mac], parent_ap=_mac(d.get("previous")), wired_backhaul=bool(d.get("wired") or d.get("backhaul_type") == "wired"))
        nodes.append(n)
        if d.get("role") == "master" or len(devices) == 1:
            main = n
    out = []
    for c in clients:
        mac = _mac(c.get("mac"))
        if not mac:
            continue
        wired = c.get("wire_type") == "wired"
        band = {"band2_4": "2.4 GHz", "band5": "5 GHz", "band6": "6 GHz"}.get(c.get("connection_type") or "", "")
        out.append(dict(mac=mac, ip=c.get("ip") if c.get("ip") not in (None, "", "0.0.0.0", "UNKNOWN") else "", name=b64name(c.get("name")), online=bool(c.get("online", True)),
                        medium="lan" if wired else "wlan", band="" if wired else band, ssid="", parent_ap=_mac(c.get("access_host")), signal="", link="",
                        guest=c.get("interface") == "guest", blocked=False, vendor="", model=""))
    info = dict(model=f"Deco {main.get('model', '')}".strip() if main and not main.get("model", "").lower().startswith("deco") else main.get("model", "Deco"),
                name=main.get("name") or "Deco", serial="", firmware=main.get("firmware", ""), hardware=main.get("hardware", ""), mode="Router", mac=main.get("mac", ""), vendor="TP-Link")
    w = (wan.get("wan") or {}).get("ip_info") or {}
    return info, nodes, out, dict(ip=w.get("ip") or "", connected=bool(w.get("ip")) if w else None)


def parse_archer(st, fw):
    out = []
    for key, medium, guest in (("access_devices_wired", "lan", False), ("access_devices_wireless_host", "wlan", False), ("access_devices_wireless_guest", "wlan", True)):
        for c in st.get(key) or []:
            mac = _mac(c.get("macaddr"))
            if not mac:
                continue
            wt = str(c.get("wire_type") or "")
            band = "2.4 GHz" if wt.startswith("2.4") else "5 GHz" if wt.startswith("5") else "6 GHz" if wt.startswith("6") else ""
            out.append(dict(mac=mac, ip=c.get("ipaddr") or "", name=c.get("hostname") or "", online=True, medium="lan" if wt == "wired" or medium == "lan" else "wlan",
                            band=band, ssid="", parent_ap="", signal="", link="", guest=guest, blocked=False, vendor="", model=""))
    model = fw.get("model") or "Archer"
    info = dict(model=model if model.lower().startswith("archer") else f"Archer {model}", name=model, serial="", firmware=fw.get("firmware_version") or "",
                hardware=fw.get("hardware_version") or "", mode="Router", mac=_mac(st.get("lan_macaddr")), vendor="TP-Link")
    return info, out, dict(ip=st.get("wan_ipv4_ipaddr") or "", connected=bool(st.get("wan_ipv4_ipaddr")) if "wan_ipv4_ipaddr" in st else None)


def poll(conf, state):
    try:
        with Session(conf) as s:
            s.login()
            if s.deco:
                devices = s.call("admin/device?form=device_list", {"operation": "read"}).get("device_list", [])
                clients = s.call("admin/client?form=client_list", {"operation": "read", "params": {"device_mac": "default"}}).get("client_list", [])
                try:
                    wan = s.call("admin/network?form=wan_ipv4", {"operation": "read"})
                except DriverError:
                    wan = {}
                info, nodes, clients, w = parse_deco(devices, clients, wan)
            else:
                st = s.call("admin/status?form=all", {"operation": "read"})
                try:
                    fw = s.call("admin/firmware?form=upgrade", {"operation": "read"})
                except DriverError:
                    fw = {}
                info, clients = parse_archer(st, fw)[:2]
                w = parse_archer(st, fw)[2]
                nodes = []
    except httpx.HTTPError as ex:
        raise DriverError(f"TP-Link nicht erreichbar ({ex.__class__.__name__})")
    res = dict(info=info, nodes=nodes, clients=clients, wan={k: v for k, v in w.items() if v not in (None, "")})
    if info.get("firmware"):
        res["firmware"] = dict(installed=info["firmware"], latest="", update=None)
    return res, dict(clients=sum(1 for c in clients if c["online"])), state


def test(conf):
    res, _, _ = poll(conf, {})
    i = res["info"]
    return dict(model=i["model"], firmware=i["firmware"], clients=len(res["clients"]), nodes=len(res["nodes"]))


def action(conf, state, kind, params):
    raise DriverError("Diese Integration kann nur lesen")
