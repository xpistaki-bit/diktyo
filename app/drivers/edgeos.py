"""Treiber Ubiquiti EdgeRouter (EdgeOS 1.x/2.x, z. B. ER-X, ER-4, ER-12) über die Web-API der Oberfläche.

Anmeldung wie im Browser: POST / mit username/password (Formular) setzt die Cookies PHPSESSID und beaker.session.id
(gleicher Wert = angemeldet) sowie X-CSRF-TOKEN; die Startseite nennt das Modell (EDGE.DeviceModel). Danach:
- /api/edge/get.json: Konfiguration – Hostname, Schnittstellen (Ethernet, Switch, PPPoE, VLAN) mit Beschreibung und
  Adresse, DHCP-Server mit festen Zuordnungen (static-mapping);
- /api/edge/data.json?data=dhcp_leases: vergebene DHCP-Adressen mit MAC und Hostname;
- /api/edge/data.json?data=sys_info: u. a. verfügbare Firmware (fw-latest).
Clients sind die DHCP-Leases (aktiv) und festen Zuordnungen. Am Ende /logout. Nur lesend.
"""
import re

import httpx

from .controller import DriverError

NAME = "Ubiquiti EdgeRouter"
DEFAULT_INTERVAL = 300
FIELDS = [
    dict(key="host", label="Adresse", type="text", default="192.168.1.1", required=True),
    dict(key="username", label="Benutzer", type="text", default="ubnt"),
    dict(key="password", label="Passwort", type="password", default="", secret=True),
]
CAN_BACKUP = False


def _mac(v):
    v = re.sub(r"[^0-9A-Fa-f]", "", v or "")
    return ":".join(v[i:i + 2] for i in range(0, 12, 2)).upper() if len(v) == 12 else ""


class Session:
    def __init__(self, conf):
        if not conf.get("password"):
            raise DriverError("Passwort angeben")
        self.conf = conf
        self.cl = httpx.Client(base_url=f"https://{conf['host'].strip()}", timeout=15, verify=False, follow_redirects=True,
                               headers={"User-Agent": "Mozilla/5.0 (diktyo)"})
        self.model = ""

    def __enter__(self):
        try:
            r = self.cl.post("/", data={"username": self.conf.get("username") or "ubnt", "password": self.conf["password"]})
        except httpx.HTTPError as ex:
            self.cl.close()
            raise DriverError(f"EdgeRouter nicht erreichbar ({ex.__class__.__name__})")
        sid, beaker = self.cl.cookies.get("PHPSESSID"), self.cl.cookies.get("beaker.session.id")
        if not beaker or beaker != sid:
            self.cl.close()
            raise DriverError("Anmeldung am EdgeRouter abgelehnt – Benutzer und Passwort prüfen")
        m = re.search(r"EDGE\.DeviceModel\s*=\s*['\"]([^'\"]+)", r.text)
        self.model = m.group(1) if m else ""
        return self

    def __exit__(self, *a):
        try:
            self.cl.get("/logout")
        except httpx.HTTPError:
            pass
        self.cl.close()

    def get(self, path):
        r = self.cl.get(path, headers={"X-Csrf-token": self.cl.cookies.get("X-CSRF-TOKEN") or ""})
        if r.status_code != 200:
            raise DriverError(f"EdgeRouter antwortet mit HTTP {r.status_code} auf {path.split('?')[0]}")
        try:
            data = r.json()
        except ValueError:
            raise DriverError(f"Unerwartete Antwort des EdgeRouter auf {path.split('?')[0]}")
        if str(data.get("success", "1")).lower() in ("0", "false"):
            raise DriverError(f"EdgeRouter meldet einen Fehler: {str(data.get('error') or '')[:80]}")
        return data


def parse(cfg, leases, sysinfo, model):
    system = cfg.get("system") or {}
    clients, seen = [], set()
    for pool, ips in ((leases.get("dhcp-server-leases") or {}).items()):
        for ip, x in (ips or {}).items():
            mac = _mac(x.get("mac"))
            if mac and mac not in seen:
                seen.add(mac)
                name = x.get("client-hostname") or ""
                clients.append(dict(mac=mac, ip=ip, name="" if name in ("?", "*") else name, online=True, medium="lan", port=None, pool=pool))
    dhcp = (((cfg.get("service") or {}).get("dhcp-server") or {}).get("shared-network-name")) or {}
    for net in dhcp.values():
        for sub in ((net or {}).get("subnet") or {}).values():
            for name, m in ((sub or {}).get("static-mapping") or {}).items():
                mac = _mac((m or {}).get("mac-address"))
                if mac and mac not in seen:
                    seen.add(mac)
                    clients.append(dict(mac=mac, ip=m.get("ip-address") or "", name=name, online=False, medium="lan", port=None, pool="fest"))
    ports = []
    eth = ((cfg.get("interfaces") or {}).get("ethernet")) or {}
    for n, (iface, x) in enumerate(sorted(eth.items(), key=lambda kv: int(re.sub(r"\D", "", kv[0]) or 0)), start=1):
        x = x or {}
        addr = x.get("address")
        ports.append(dict(port_no=n, iface=iface, name=x.get("description") or iface, address=", ".join(addr) if isinstance(addr, list) else (addr or ""),
                          up=None, speed=0, macs=[], lldp=None, disabled="disable" in x))
    wan_if = next((p["iface"] for p in ports if "wan" in (p["name"] or "").lower() or p["address"] == "dhcp" or "pppoe" in (eth.get(p["iface"]) or {})), "")
    latest = (sysinfo.get("fw-latest") or {})
    info = dict(name=system.get("host-name") or "EdgeRouter", model=model or "EdgeRouter", vendor="Ubiquiti", version=sysinfo.get("sw_ver") or sysinfo.get("version") or "")
    res = dict(info=info, clients=clients, ports=ports, wan=dict(iface=wan_if) if wan_if else {}, role="router")
    if latest.get("version") or info["version"]:
        res["firmware"] = dict(installed=info["version"], latest=latest.get("version") or "", update=latest.get("state") == "can-upgrade" if latest.get("state") else None)
    return res


def poll(conf, state):
    with Session(conf) as s:
        cfg = s.get("/api/edge/get.json").get("GET") or {}
        leases = s.get("/api/edge/data.json?data=dhcp_leases").get("output") or {}
        try:
            sysinfo = s.get("/api/edge/data.json?data=sys_info").get("output") or {}
        except DriverError:
            sysinfo = {}
        res = parse(cfg, leases, sysinfo, s.model)
    return res, dict(clients=sum(1 for c in res["clients"] if c["online"])), state


def test(conf):
    res, m, _ = poll(conf, {})
    return dict(model=res["info"]["model"], name=res["info"]["name"], clients=len(res["clients"]), ports=len(res["ports"]))


def action(conf, state, kind, params):
    raise DriverError("Diese Integration kann nur lesen")
