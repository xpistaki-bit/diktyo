"""Treiber ntopng: aktive Hosts mit Datenmengen, Durchsatz, Flows und Alarmen – als Datenquelle für den Verkehr je Gerät
(statt einer eigenen Flow-Analyse). Nur lesend.

REST-API v2: /lua/rest/v2/get/ntopng/interfaces.lua (Schnittstellen), /lua/rest/v2/get/host/active.lua?ifid=…
(aktive Hosts). Anmeldung mit API-Token („Authorization: Token …“, ntopng: Settings → Manage Users → Bearbeiten → Auth. Token) oder Benutzer/Passwort.
Live-Raten je Richtung entstehen aus den Byte-Zählern zwischen zwei Abfragen (aus Sicht des Hosts: empfangen = Download).
Ergebnis: info, clients (mac, ip, name, down_bps, up_bps – wie bei den Router-Integrationen, damit Topologie und
„Gerade aktiv“ sie nutzen), hosts (Top-Talker mit Bytes, Flows, Alarmen), remote (Gegenstellen im Internet mit Land – Weltkarte).
"""
import ipaddress
import time

import httpx

from .controller import DriverError, mac as norm_mac

NAME = "ntopng (Verkehr je Gerät, Alarme)"
DEFAULT_INTERVAL = 60
FIELDS = [
    dict(key="host", label="Adresse", type="text", default="", required=True, placeholder="z. B. 192.168.1.30"),
    dict(key="port", label="Port", type="number", default=3000),
    dict(key="https", label="HTTPS", type="select", default="no", options=[["no", "nein"], ["yes", "ja (Zertifikat wird nicht geprüft)"]]),
    dict(key="username", label="Benutzer (leer = API-Token)", type="text", default=""),
    dict(key="password", label="API-Token bzw. Passwort", type="password", default="", secret=True),
    dict(key="ifid", label="Schnittstelle (leer = alle)", type="text", default="", placeholder="z. B. 0"),
]
CAN_BACKUP = False
MAX_HOSTS = 2000
MAX_REMOTE = 300  # Gegenstellen im Internet für die Weltkarte


def _get(cl, path, **params):
    try:
        r = cl.get(path, params=params)
    except httpx.HTTPError as ex:
        raise DriverError(f"ntopng nicht erreichbar: {ex}")
    if r.status_code in (401, 403) or "login.lua" in str(r.url) or (r.is_redirect and "login" in r.headers.get("location", "")):
        raise DriverError("ntopng: Anmeldung abgelehnt – API-Token bzw. Benutzer/Passwort prüfen")
    if r.status_code >= 400:
        raise DriverError(f"ntopng: HTTP {r.status_code} bei {path}")
    try:
        j = r.json()
    except ValueError:
        raise DriverError("ntopng: keine JSON-Antwort – Adresse/Port prüfen (REST-API ab ntopng 5)")
    if isinstance(j, dict) and j.get("rc", 0) not in (0, None):
        raise DriverError(f"ntopng meldet: {j.get('rc_str') or j.get('rc')}")
    return j.get("rsp") if isinstance(j, dict) and "rsp" in j else j


def _num(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return 0.0


def _local(ip):
    try:
        a = ipaddress.ip_address(ip)
    except ValueError:
        return False
    return a.is_private or a.is_link_local


def parse_hosts(rows):
    out = []
    for h in rows or []:
        if not isinstance(h, dict):
            continue
        b = h.get("bytes") if isinstance(h.get("bytes"), dict) else {}
        th = h.get("thpt") if isinstance(h.get("thpt"), dict) else {}
        fl = h.get("num_flows")
        ip = str(h.get("ip") or h.get("host") or "").split("@")[0]
        out.append(dict(ip=ip, mac=norm_mac(h.get("mac") or ""), name=str(h.get("name") or ""), sent=_num(b.get("sent", h.get("bytes.sent"))),
                        rcvd=_num(b.get("recvd", h.get("bytes.rcvd"))), bps=_num(th.get("bps", h.get("thpt"))),
                        flows=int(_num(fl.get("total") if isinstance(fl, dict) else fl)),
                        alerts=int(_num(h.get("num_alerts", h.get("alerts")))), local=bool(h.get("is_localhost", _local(ip))),
                        country=str(h.get("country") or "")[:2].upper()))
    return out


def poll(conf, state):
    state = dict(state)
    base = f"{'https' if conf.get('https') == 'yes' else 'http'}://{conf['host']}:{int(conf.get('port') or 3000)}"
    # ntopng 7 schließt HTTPS-Verbindungen nach jeder Antwort, ohne „Connection: close“ zu senden – eine wiederverwendete
    # Verbindung endet in „Broken pipe“. Darum jede Anfrage auf eigener Verbindung.
    headers = {"Connection": "close"}
    kw = {}
    if conf.get("username"):
        kw["auth"] = (conf["username"], conf.get("password") or "")
    else:
        headers["Authorization"] = f"Token {conf.get('password') or ''}"
    with httpx.Client(base_url=base, verify=False, timeout=20, follow_redirects=False, headers=headers,
                      limits=httpx.Limits(max_keepalive_connections=0), **kw) as cl:
        ifs = _get(cl, "/lua/rest/v2/get/ntopng/interfaces.lua") or []
        want = str(conf.get("ifid") or "").strip()
        ids = [str(i.get("ifid")) for i in ifs if isinstance(i, dict) and (not want or str(i.get("ifid")) == want)] or ([want] if want else ["0"])
        hosts = []
        for ifid in ids:
            rsp = _get(cl, "/lua/rest/v2/get/host/active.lua", ifid=ifid, perPage=MAX_HOSTS, currentPage=1)
            rows = rsp.get("data") if isinstance(rsp, dict) else rsp
            hosts += parse_hosts(rows)
    now = time.time()
    prev, t0 = state.get("counters") or {}, state.get("counters_ts")
    clients, counters = [], {}
    for h in hosts:
        if not h["local"] or not h["mac"]:
            continue
        counters[h["mac"]] = [h["rcvd"], h["sent"]]
        p = prev.get(h["mac"])
        down = up = None
        if p and t0 and now > t0 and h["rcvd"] >= p[0] and h["sent"] >= p[1]:
            dt = now - t0
            down, up = round((h["rcvd"] - p[0]) * 8 / dt), round((h["sent"] - p[1]) * 8 / dt)
        clients.append(dict(mac=h["mac"], ip=h["ip"], name=h["name"], down_bps=down, up_bps=up, alerts=h["alerts"], flows=h["flows"]))
    state.update(counters=counters, counters_ts=now)
    top = sorted([h for h in hosts if h["local"]], key=lambda x: -(x["sent"] + x["rcvd"]))[:30]
    info = dict(interfaces=[i.get("ifname") for i in ifs if isinstance(i, dict)], hosts=len(hosts), local=sum(1 for h in hosts if h["local"]),
                alerts=sum(h["alerts"] for h in hosts if h["local"]))
    remote = [dict(ip=h["ip"], name=h["name"] if h["name"] != h["ip"] else "", country=h["country"], bytes=int(h["sent"] + h["rcvd"]))
              for h in sorted([h for h in hosts if not h["local"] and not _local(h["ip"])], key=lambda x: -(x["sent"] + x["rcvd"]))[:MAX_REMOTE]]
    return dict(info=info, clients=clients, hosts=top, remote=remote), {"hosts": info["hosts"], "alerts": info["alerts"]}, state


def test(conf):
    res, _, _ = poll(conf, {})
    return {k: res["info"][k] for k in ("interfaces", "hosts", "local", "alerts")}


def action(conf, state, kind, params):
    raise DriverError("Diese Integration kann nur lesen")
