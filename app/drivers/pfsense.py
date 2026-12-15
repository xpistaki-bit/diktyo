"""Treiber pfSense (Firewall/Router) über das REST-API-Paket „pfSense-pkg-RESTAPI“ (pfrest, API v2). Nur lesend.

Liest: Version, Hostname, Systemzustand (CPU, RAM, Temperatur, Laufzeit), Schnittstellen mit Status, Adresse und Traffic
(daraus WAN-Rate), Gateways (Status, Latenz, Verlust), DHCP-Leases und ARP-Tabelle (Clients), Portfreigaben (NAT).
Anmeldung mit API-Schlüssel (Header X-API-Key) oder – wenn ein Benutzer eingetragen ist – Benutzer und Passwort (Basic).
Das Paket ist ein Community-Projekt, steht im Wartungsmodus und wird nach pfSense 26.10 nicht mehr gepflegt; Netgate
plant eine offizielle REST-API. Antworten haben die Form {"code", "status", "data"}.
"""
import time

import httpx

from .controller import DriverError, forward, mac as norm_mac
from .opnsense import _val

NAME = "pfSense (REST-API-Paket)"
DEFAULT_INTERVAL = 60
FIELDS = [
    dict(key="host", label="Adresse", type="text", default="", required=True, placeholder="z. B. 192.168.1.1"),
    dict(key="port", label="Port", type="number", default=443),
    dict(key="username", label="Benutzer (leer = API-Schlüssel)", type="text", default=""),
    dict(key="password", label="API-Schlüssel bzw. Passwort", type="password", default="", secret=True),
]
CAN_BACKUP = False


def _client(conf):
    user, secret = (conf.get("username") or "").strip(), conf.get("password") or ""
    kw = dict(auth=(user, secret)) if user else dict(headers={"X-API-Key": secret})
    return httpx.Client(base_url=f'https://{conf["host"]}:{int(conf.get("port") or 443)}/api/v2', verify=False, timeout=20, **kw)


def _get(cl, path, optional=False):
    try:
        r = cl.get("/" + path)
    except httpx.HTTPError as ex:
        raise DriverError(f"pfSense nicht erreichbar: {ex}")
    if r.status_code == 401:
        raise DriverError("pfSense: API-Schlüssel bzw. Benutzer/Passwort falsch (System → REST API → Keys)")
    if r.status_code == 403:
        if optional:
            return None
        raise DriverError(f"pfSense: keine Berechtigung für {path} – dem Benutzer die passenden Rechte geben (siehe Anleitung)")
    try:
        j = r.json()
    except ValueError:
        if optional:
            return None
        if r.status_code == 404:
            raise DriverError("pfSense: keine REST-API unter /api/v2 – Paket „pfSense-pkg-RESTAPI“ installiert?")
        raise DriverError(f"pfSense: unerwartete Antwort (HTTP {r.status_code})")
    if r.status_code >= 400:
        if optional:
            return None
        raise DriverError(f"pfSense meldet Fehler {r.status_code} bei {path}: {(j or {}).get('message') or ''}".rstrip(": "))
    return (j or {}).get("data")


def collect(conf):
    with _client(conf) as cl:
        return dict(version=_get(cl, "system/version") or {}, system=_get(cl, "status/system", optional=True) or {},
                    hostname=_get(cl, "system/hostname", optional=True) or {}, interfaces=_get(cl, "status/interfaces") or [],
                    gateways=_get(cl, "status/gateways", optional=True) or [], leases=_get(cl, "status/dhcp_server/leases", optional=True) or [],
                    arp=_get(cl, "diagnostics/arp_table", optional=True) or [], nat=_get(cl, "firewall/nat/port_forwards", optional=True))


def _num(v):
    try:
        return float(str(v).rstrip("%ms ").strip())
    except (TypeError, ValueError):
        return None


def uptime_s(v):
    """„3 Days 04 Hours 10 Minutes 05 Seconds“ (pfSense) oder Sekunden -> Sekunden; unbekannt -> Text."""
    import re
    if isinstance(v, (int, float)):
        return int(v)
    total, hit = 0, False
    for n, unit in re.findall(r"(\d+)\s*(day|hour|min|sec)", str(v or ""), re.I):
        total += int(n) * {"day": 86400, "hour": 3600, "min": 60, "sec": 1}[unit.lower()]
        hit = True
    return total if hit else (v or "")


def normalize(raw, state, now=None):
    now = now or time.time()
    ver, si, hn = raw["version"], raw["system"], raw["hostname"]
    name = ".".join(x for x in (hn.get("hostname"), hn.get("domain")) if x) if isinstance(hn, dict) else ""
    info = dict(name=name or "pfSense", model=si.get("platform") or "pfSense", vendor="Netgate", version=str(ver.get("version") or "").replace("-RELEASE", ""),
                uptime=uptime_s(si.get("uptime")), cpu=round(_num(si.get("cpu_usage"))) if _num(si.get("cpu_usage")) is not None else None,
                mem=_num(si.get("mem_usage")), temp=_num(si.get("temp_c")), serial=si.get("serial") or "")
    prev = state.get("counters", {})
    counters, metrics, ports, wan, addresses = {}, {}, [], None, []
    for n, i in enumerate([x for x in raw["interfaces"] if isinstance(x, dict) and x.get("name")], start=1):
        rx, tx = int(_num(i.get("inbytes")) or 0), int(_num(i.get("outbytes")) or 0)
        key = i["name"]
        rate = None
        if key in prev and now > prev[key][2] and rx >= prev[key][0] and tx >= prev[key][1]:
            dt = now - prev[key][2]
            rate = (round((rx - prev[key][0]) * 8 / dt), round((tx - prev[key][1]) * 8 / dt))
            metrics[f"port:{n}:rx"], metrics[f"port:{n}:tx"] = rate
        counters[key] = (rx, tx, now)
        up = str(i.get("status") or "").lower() in ("up", "associated")
        addr = str(i.get("ipaddr") or "")
        if addr:
            addresses.append(addr)
        dev = str(i.get("hwif") or i.get("if") or "")
        ports.append(dict(port_no=n, iface=key, id=key, name=f'{i.get("descr") or key.upper()} ({dev})'.replace(" ()", ""), alias=key, kind="rj45",
                          oper="up" if up else "down", admin="down" if i.get("enable") is False else "up", speed=0, poe=None,
                          in_bps=rate[0] if rate else None, out_bps=rate[1] if rate else None, macs=[], lldp=None, mac=norm_mac(i.get("macaddr")),
                          addr4=addr, device=dev))
        if key == "wan" or str(i.get("descr") or "").upper() == "WAN":
            wan = dict(iface=key, mac=norm_mac(i.get("macaddr")), connected=up, rx_bps=rate[0] if rate else None, tx_bps=rate[1] if rate else None)
            if rate:
                metrics["wan:rx"], metrics["wan:tx"] = rate
    clients = {}
    for le in raw["leases"]:
        m, ip = norm_mac(_val(le, "mac", "hwaddr")), _val(le, "ip", "address")
        if not m or not ip or str(le.get("active_status") or "").lower() == "expired":
            continue
        online = "online" in str(le.get("online_status") or "online").lower()
        clients[m] = dict(mac=m, ip=ip, name=str(_val(le, "hostname", "descr")).strip("."), online=online, iface=_val(le, "if", "interface"))
    own = {p["mac"] for p in ports}
    for a in raw["arp"]:
        m, ip = norm_mac(_val(a, "mac_address", "mac")), _val(a, "ip_address", "ip")
        if not m or not ip or m in own or a.get("permanent") is True or str(a.get("type") or "").lower() == "permanent":
            continue
        nm = str(_val(a, "hostname")).strip().strip("?").strip()
        c = clients.setdefault(m, dict(mac=m, ip=ip, name=nm, online=True, iface=_val(a, "interface")))
        c["online"] = True
        if nm and not c["name"]:
            c["name"] = nm
    gws = []
    for g in raw["gateways"]:
        if isinstance(g, dict) and g.get("name"):
            gws.append(dict(name=g["name"], status=str(g.get("status") or ""), ok=str(g.get("status") or "").lower() in ("online", "none", ""),
                            delay=_num(g.get("delay")), loss=_num(g.get("loss")), monitor=g.get("monitorip") or ""))
            if g.get("delay") is not None and _num(g.get("delay")) is not None:
                metrics[f"gw:{g['name']}:ms"] = _num(g.get("delay"))
    info["addresses"] = addresses
    res = dict(info=info, ports=ports, wifi=[], clients=[dict(c, medium="lan", port=None, band="", signal="") for c in clients.values()], wan=wan,
               firmware=dict(installed=info["version"], latest="", update=None, info=""), fdb_size=None, gateways=gws, role="firewall")
    if isinstance(raw.get("nat"), list):
        res["forwards"] = [forward("static", _val(r, "protocol"), _val(r, "destination_port"), _val(r, "target"), _val(r, "local_port"),
                                   _val(r, "descr"), not r.get("disabled"), _val(r, "source") if _val(r, "source") not in ("any", "") else "")
                           for r in raw["nat"] if isinstance(r, dict) and _val(r, "target")]
    return res, metrics, counters


def poll(conf, state):
    res, metrics, counters = normalize(collect(conf), state)
    return res, metrics, dict(state, counters=counters)


def test(conf):
    res, _, _ = poll(conf, {})
    return dict(name=res["info"]["name"], version=res["info"]["version"], ports=len(res["ports"]), clients=len(res["clients"]),
                gateways=len(res["gateways"]))


def action(conf, state, kind, params):
    raise DriverError("Diese Integration kann nur lesen")
