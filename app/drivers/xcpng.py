"""Treiber XCP-ng / Citrix Hypervisor (XenServer) über XAPI (JSON-RPC, https://host/jsonrpc).

Ablauf: session.login_with_password → host/VM/VIF/network/PIF/VM_guest_metrics.get_all_records → session.logout.
Ist die Adresse ein Pool-Mitglied (HOST_IS_SLAVE), fragt díktyo den Pool-Master, dessen Adresse in der Antwort steht.
- Hosts: Name, Adresse, aktiv, Version (software_version);
- VMs (ohne Vorlagen, Snapshots und Dom0): Name, läuft, Host, Netzwerkkarten (VIF) mit MAC, Netzwerk und VLAN-Tag
  (aus der PIF des Netzwerks), IP-Adressen und Betriebssystem aus den Gast-Werkzeugen (xe-guest-utilities).
Ergebnis in der Form von Proxmox (nodes, guests), Übernahme wie dort. Nur lesend; ein Pool-Benutzer mit der Rolle
„read-only“ genügt (Xen Orchestra/ACL bzw. RBAC bei Citrix).
"""
import ipaddress
import re

import httpx

from .controller import DriverError

NAME = "XCP-ng / XenServer"
DEFAULT_INTERVAL = 600
FIELDS = [
    dict(key="host", label="Adresse", type="text", default="", required=True, placeholder="Pool-Master, z. B. 192.168.1.21"),
    dict(key="username", label="Benutzer", type="text", default="root"),
    dict(key="password", label="Passwort", type="password", default="", secret=True),
]
CAN_BACKUP = False


def _mac(v):
    v = re.sub(r"[^0-9A-Fa-f]", "", v or "")
    return ":".join(v[i:i + 2] for i in range(0, 12, 2)).upper() if len(v) == 12 else ""


def _usable(ip):
    try:
        a = ipaddress.ip_address(ip)
    except ValueError:
        return False
    return not (a.is_loopback or a.is_link_local or a.is_multicast or a.is_unspecified)


class Session:
    def __init__(self, conf, host=None):
        if not conf.get("password"):
            raise DriverError("Passwort angeben")
        self.conf = conf
        self.host = host or conf["host"].strip()
        self.cl = httpx.Client(base_url=f"https://{self.host}", timeout=20, verify=False)
        self.sid, self.n = "", 0

    def rpc(self, method, *params):
        self.n += 1
        try:
            r = self.cl.post("/jsonrpc", json={"jsonrpc": "2.0", "method": method, "params": list(params), "id": self.n})
        except httpx.HTTPError as ex:
            raise DriverError(f"XCP-ng nicht erreichbar ({ex.__class__.__name__})")
        try:
            data = r.json()
        except ValueError:
            raise DriverError(f"Unter dieser Adresse läuft keine XAPI (HTTP {r.status_code})")
        err = data.get("error")
        if err:
            info = err.get("data") or err.get("message") or ""
            code = (info[0] if isinstance(info, list) and info else str(info)) or str(err.get("message", ""))
            raise XapiError(code, info if isinstance(info, list) else [])
        return data.get("result")

    def __enter__(self):
        try:
            self.sid = self.rpc("session.login_with_password", self.conf.get("username") or "root", self.conf["password"], "1.0", "diktyo")
        except XapiError as ex:
            self.cl.close()
            raise
        return self

    def __exit__(self, *a):
        try:
            if self.sid:
                self.rpc("session.logout", self.sid)
        except (DriverError, XapiError):
            pass
        self.cl.close()

    def all(self, cls):
        return self.rpc(f"{cls}.get_all_records", self.sid) or {}


class XapiError(DriverError):
    def __init__(self, code, data):
        self.code, self.data = code, data
        texts = {"SESSION_AUTHENTICATION_FAILED": "Anmeldung an XCP-ng abgelehnt – Benutzer und Passwort prüfen",
                 "RBAC_PERMISSION_DENIED": "Benutzer hat keine Berechtigung (Rolle „read-only“ oder höher nötig)"}
        super().__init__(texts.get(code) or f"XCP-ng meldet einen Fehler: {code[:80]}")


def parse(hosts, vms, vifs, networks, pifs, metrics):
    nodes, host_name = [], {}
    for ref, h in hosts.items():
        sv = h.get("software_version") or {}
        host_name[ref] = h.get("name_label") or h.get("hostname") or ref
        nodes.append(dict(name=host_name[ref], ip=h.get("address") or "", online=bool(h.get("enabled", True)),
                          product=f"{sv.get('product_brand') or 'XCP-ng'} {sv.get('product_version') or ''}".strip()))
    vlan_of = {}
    for p in pifs.values():
        try:
            v = int(p.get("VLAN", -1))
        except (TypeError, ValueError):
            v = -1
        if v >= 0 and p.get("network"):
            vlan_of[p["network"]] = str(v)
    guests = []
    for ref, v in vms.items():
        if v.get("is_a_template") or v.get("is_control_domain") or v.get("is_a_snapshot") or v.get("is_snapshot_from_vmpp"):
            continue
        gm = metrics.get(v.get("guest_metrics") or "", {}) or {}
        gnet = gm.get("networks") or {}
        nets, ips = [], []
        for vr in v.get("VIFs") or []:
            x = vifs.get(vr) or {}
            mac = _mac(x.get("MAC"))
            if not mac:
                continue
            dev = str(x.get("device", len(nets)))
            ip4 = gnet.get(f"{dev}/ipv4/0") or gnet.get(f"{dev}/ip") or ""
            got = [val for k, val in sorted(gnet.items()) if k.startswith(f"{dev}/") and _usable(str(val))]
            ips += got
            net = networks.get(x.get("network") or "", {}) or {}
            nets.append(dict(key=f"vif{dev}", mac=mac, bridge=net.get("name_label") or net.get("bridge") or "", tag=vlan_of.get(x.get("network") or "", ""),
                             ip=ip4 if _usable(str(ip4)) else ""))
        osv = gm.get("os_version") or {}
        ips = sorted(dict.fromkeys(ips), key=lambda a: ":" in a)
        guests.append(dict(vmid=v.get("uuid") or ref, name=v.get("name_label") or ref, node=host_name.get(v.get("resident_on") or "", ""), kind="vm",
                           os=osv.get("name") or osv.get("distro") or "", running=v.get("power_state") == "Running", nets=nets, ips=ips))
    return nodes, guests


def _read(s):
    return parse(s.all("host"), s.all("VM"), s.all("VIF"), s.all("network"), s.all("PIF"), s.all("VM_guest_metrics"))


def poll(conf, state):
    try:
        with Session(conf) as s:
            nodes, guests = _read(s)
    except XapiError as ex:
        if ex.code != "HOST_IS_SLAVE" or not ex.data[1:]:
            raise
        with Session(conf, host=str(ex.data[1])) as s:
            nodes, guests = _read(s)
    ver = next((n["product"] for n in nodes if n.get("product")), "")
    res = dict(info=dict(version=ver.split(" ", 1)[-1] if " " in ver else ver, product=ver.split(" ", 1)[0] if ver else "XCP-ng", nodes=len(nodes)),
               nodes=nodes, guests=guests)
    return res, dict(guests=len(guests), running=sum(1 for g in guests if g["running"])), state


def test(conf):
    res, m, _ = poll(conf, {})
    return dict(version=res["info"]["version"], product=res["info"]["product"], nodes=len(res["nodes"]), guests=m["guests"])


def action(conf, state, kind, params):
    raise DriverError("Diese Integration kann nur lesen")
