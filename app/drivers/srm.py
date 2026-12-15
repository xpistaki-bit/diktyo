"""Treiber Synology Router (SRM 1.2/1.3: RT2600ac, RT6600ax, WRX560, MR2200ac als Mesh-Punkt) über die Web-API.

Anmeldung: GET /webapi/auth.cgi (SYNO.API.Auth, Version 2, Login, format=sid) liefert eine Sitzungs-ID, die als Cookie
„id“ mitgeht. Danach (entry.cgi):
- SYNO.Core.Network.NSM.Device (get, info=basic): alle bekannten Geräte mit MAC, IP, Name, online, Verbindung
  (WLAN/LAN), Band, Signal, Gastnetz, Mesh-Knoten;
- SYNO.Mesh.Node.List bzw. SYNO.Mesh.System.Info: Router und Mesh-Punkte mit Modell und Firmware;
- SYNO.Mesh.Network.WANStatus: Internet verbunden ja/nein.
Abmeldung über SYNO.API.Auth Logout. Nur lesend. Für die Anmeldung reicht ein Konto der Gruppe „administrators“ –
mit eingeschalteter 2-Schritt-Bestätigung lässt sich nicht automatisch anmelden.
"""
import re

import httpx

from .controller import DriverError

NAME = "Synology Router (SRM)"
DEFAULT_INTERVAL = 300
FIELDS = [
    dict(key="host", label="Adresse", type="text", default="router.synology.com", required=True, placeholder="z. B. 192.168.1.1"),
    dict(key="https", label="Protokoll", type="select", default="yes", options=[["yes", "HTTPS (Port 8001)"], ["no", "HTTP (Port 8000)"]]),
    dict(key="username", label="Benutzer", type="text", default="admin"),
    dict(key="password", label="Passwort", type="password", default="", secret=True),
]
CAN_BACKUP = False
LOGIN_ERRORS = {400: "Anmeldung abgelehnt – Benutzer und Passwort prüfen", 401: "Konto ist deaktiviert", 402: "Konto hat keine Berechtigung (Gruppe „administrators“ nötig)",
                403: "Für das Konto ist die 2-Schritt-Bestätigung eingeschaltet – dafür ein eigenes Konto ohne 2-Schritt-Bestätigung anlegen",
                404: "Für das Konto ist die 2-Schritt-Bestätigung eingeschaltet – dafür ein eigenes Konto ohne 2-Schritt-Bestätigung anlegen"}


def _mac(v):
    v = re.sub(r"[^0-9A-Fa-f]", "", v or "")
    return ":".join(v[i:i + 2] for i in range(0, 12, 2)).upper() if len(v) == 12 else ""


def _band(v):
    v = str(v or "").lower()
    return "2.4 GHz" if v.startswith("2") else "5 GHz" if v.startswith("5") else "6 GHz" if v.startswith("6") else ""


class Session:
    def __init__(self, conf):
        if not conf.get("password"):
            raise DriverError("Passwort angeben")
        https = conf.get("https", "yes") != "no"
        host = conf["host"].strip()
        if ":" not in host:
            host += ":8001" if https else ":8000"
        self.cl = httpx.Client(base_url=f"{'https' if https else 'http'}://{host}/webapi", timeout=15, verify=False)
        self.conf, self.sid = conf, ""

    def call(self, api, method, version=1, endpoint="entry.cgi", **params):
        try:
            r = self.cl.get(f"/{endpoint}", params=dict(api=api, method=method, version=version, **params))
        except httpx.HTTPError as ex:
            raise DriverError(f"Synology Router nicht erreichbar ({ex.__class__.__name__})")
        try:
            data = r.json()
        except ValueError:
            raise DriverError(f"Unerwartete Antwort des Synology Router (HTTP {r.status_code})")
        if not data.get("success"):
            code = (data.get("error") or {}).get("code", 0)
            if endpoint == "auth.cgi" and code in LOGIN_ERRORS:
                raise DriverError(LOGIN_ERRORS[code])
            raise DriverError(f"Synology Router meldet Fehler {code} bei {api}")
        return data.get("data") or {}

    def __enter__(self):
        d = self.call("SYNO.API.Auth", "Login", 2, "auth.cgi", account=self.conf.get("username") or "admin", passwd=self.conf["password"],
                      session="diktyo", format="sid")
        self.sid = d.get("sid", "")
        self.cl.cookies.set("id", self.sid)
        return self

    def __exit__(self, *a):
        try:
            self.call("SYNO.API.Auth", "Logout", 2, "auth.cgi", session="diktyo")
        except DriverError:
            pass
        self.cl.close()

    def opt(self, api, method, version=1, **params):
        try:
            return self.call(api, method, version, **params)
        except DriverError:
            return {}


def parse(devices, nodes_raw, sysinfo, wan):
    nodes, by_id = [], {}
    for n in nodes_raw:
        nid = str(n.get("node_id", n.get("id", "")))
        mac = _mac(n.get("mac") or n.get("mac_addr"))
        node = dict(mac=mac, ip=n.get("ip") or n.get("ip_addr") or "", name=n.get("name") or n.get("node_name") or n.get("model") or "Mesh-Punkt",
                    model=n.get("model") or "", online=str(n.get("status", n.get("is_online", "online"))).lower() in ("online", "true", "1", "connected"),
                    firmware=n.get("firmware_ver") or n.get("firmware") or "", level=0 if str(n.get("role", "")).lower() in ("root", "master", "router") or nid in ("0", "") else 1,
                    aps=[mac] if mac else [], parent_ap="", wired_backhaul=str(n.get("connected_dev", n.get("backhaul", ""))).lower() in ("ethernet", "wired", "lan"))
        by_id[nid] = node
        nodes.append(node)
    main = next((n for n in nodes if n["level"] == 0), nodes[0] if nodes else {})
    clients = []
    for d in devices:
        mac = _mac(d.get("mac"))
        if not mac:
            continue
        wifi = bool(d.get("is_wireless")) or str(d.get("connection", "")).lower() in ("wifi", "wireless", "wlan")
        node = by_id.get(str(d.get("mesh_node_id", "")))
        sig = d.get("signalstrength")
        clients.append(dict(mac=mac, ip=d.get("ip_addr") or d.get("ip") or "", name=d.get("hostname") or "", online=bool(d.get("is_online")),
                            medium="wlan" if wifi else "lan", band=_band(d.get("band")) if wifi else "", ssid="", parent_ap=(node or {}).get("mac", "") if node is not main else "",
                            signal=f"{sig} %" if wifi and sig not in (None, "", 0) else "", link=str(d.get("current_rate") or ""), guest=bool(d.get("is_guest")),
                            blocked=bool(d.get("is_baned")), vendor="", model=""))
    model = main.get("model") or sysinfo.get("model") or "Synology Router"
    fw = main.get("firmware") or sysinfo.get("firmware_ver") or sysinfo.get("version_string") or ""
    info = dict(model=model, name=main.get("name") or sysinfo.get("hostname") or model, serial=sysinfo.get("serial", ""), firmware=fw, hardware="",
                mode="Router", mac=main.get("mac", ""), vendor="Synology")
    res = dict(info=info, nodes=[n for n in nodes if n is not main], clients=clients)
    status = " ".join(str(v) for k, v in (wan or {}).items() if "status" in k.lower() or "connect" in k.lower()).lower()
    if status:
        res["wan"] = dict(connected=any(w in status for w in ("true", "connected", "online", "up")) and "disconnect" not in status)
    if fw:
        res["firmware"] = dict(installed=fw, latest="", update=None)
    return res


def poll(conf, state):
    with Session(conf) as s:
        devices = s.call("SYNO.Core.Network.NSM.Device", "get", info="basic").get("devices") or []
        nodes = s.opt("SYNO.Mesh.Node.List", "get").get("nodes") or []
        sysinfo = s.opt("SYNO.Mesh.System.Info", "get")
        if not nodes:
            nodes = sysinfo.get("nodes") or []
        wan = s.opt("SYNO.Mesh.Network.WANStatus", "get")
    res = parse(devices, nodes, sysinfo, wan.get("wan_status") if isinstance(wan.get("wan_status"), dict) else wan)
    return res, dict(clients=sum(1 for c in res["clients"] if c["online"])), state


def test(conf):
    res, _, _ = poll(conf, {})
    i = res["info"]
    return dict(model=i["model"], firmware=i["firmware"], clients=len(res["clients"]), nodes=len(res["nodes"]))


def action(conf, state, kind, params):
    raise DriverError("Diese Integration kann nur lesen")
