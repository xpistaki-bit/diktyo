"""Treiber ntopng: aktive Hosts mit Datenmengen, Durchsatz, Flows und Alarmen – als Datenquelle für den Verkehr je Gerät
(statt einer eigenen Flow-Analyse). Nur lesend.

REST-API v2: /lua/rest/v2/get/ntopng/interfaces.lua (Schnittstellen), /lua/rest/v2/get/host/active.lua?ifid=…
(aktive Hosts). Anmeldung mit API-Token („Authorization: Token …“, ntopng: Settings → Manage Users → Bearbeiten → Auth. Token) oder Benutzer/Passwort.
Live-Raten je Richtung entstehen aus den Byte-Zählern zwischen zwei Abfragen (aus Sicht des Hosts: empfangen = Download).
Ergebnis: info, clients (mac, ip, name, down_bps, up_bps – wie bei den Router-Integrationen, damit Topologie und
„Gerade aktiv“ sie nutzen), hosts (Top-Talker mit Bytes, Flows, Alarmen), remote (Gegenstellen im Internet mit Land – Weltkarte).
Alle 5 Minuten dazu: Warnungen der letzten 24 Stunden (Flow- und Host-Alarme, …/flow|host/alert/list.lua), Kennzahlen der
Schnittstelle (Flows mit Warnung/Fehler, Anomalien, verworfene Pakete; interface/data.lua) und die Anwendungen mit der
größten Datenmenge seit dem Start (interface/l7/stats.lua). Fehler dabei lassen die letzte Liste stehen.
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
ALERT_EVERY_S = 300     # Warnungen, Kennzahlen und Anwendungen: alle 5 Minuten (sofort bei „Jetzt abfragen“ oder neuem Format)
ALERTS_V = 2            # Format der gespeicherten Warnungen; ändert es sich (Update), liest díktyo sie bei der nächsten Abfrage neu
ALERT_WINDOW_S = 86400  # Warnungen der letzten 24 Stunden
MAX_ALERTS = 100
MAX_LIVE = 300   # aktive Flows (nach Score sortiert) – die Warnungen laufender Verbindungen landen erst am Ende im Verlauf
SEVERITY = {2: "info", 3: "notice", 4: "warning", 5: "error", 6: "critical", 7: "alert", 8: "emergency"}  # ntopng-Stufen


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


def _val(x, key="value"):
    return x.get(key) if isinstance(x, dict) else x


def _hostname(d):
    """Name aus einem ntopng-Adressfeld; interne Kennungen („!cb0c…“) und die IP selbst zählen nicht als Name."""
    if not isinstance(d, dict):
        return ""
    n = str(d.get("name") or d.get("label") or "")
    return "" if not n or n.startswith("!") or n == str(d.get("ip") or d.get("value") or "") or "<" in n else n


def parse_alerts(rows, family):
    """Alarm-Einträge (flow|host/alert/list.lua) -> kompakte Liste ohne HTML."""
    out = []
    for a in rows or []:
        if not isinstance(a, dict):
            continue
        msg = a.get("msg") if isinstance(a.get("msg"), dict) else {}
        cli = a.get("cli_ip") if isinstance(a.get("cli_ip"), dict) else {}
        srv = a.get("srv_ip") if isinstance(a.get("srv_ip"), dict) else {}
        host = a.get("ip") if isinstance(a.get("ip"), dict) else {}
        desc = msg.get("description") or _val(a.get("description"), "descr") or ""
        name = str(a.get("alert_name") or msg.get("name") or _val(a.get("alert_id"), "label") or "")
        out.append(dict(ts=int(_num(_val(a.get("tstamp")))), family=family, name=name, sev=int(_num(_val(a.get("severity")))),
                        score=int(_num(_val(a.get("score")))), descr=str(desc)[:200] if "<" not in str(desc) else "",
                        cli=str(cli.get("ip") or cli.get("value") or host.get("ip") or host.get("value") or ""),
                        cli_name=_hostname(cli) or _hostname(host),
                        srv=str(srv.get("ip") or srv.get("value") or ""), srv_name=_hostname(srv), srv_cc=str(srv.get("country") or "")[:2].upper(),
                        cli_loc=str(cli.get("location") or host.get("location") or ""), srv_loc=str(srv.get("location") or ""),
                        app=str(_val(a.get("l7_proto"), "label") or ""), info=str(_val(a.get("info")) or "")[:160]))
    return out


def _score_sev(score):
    """ntopng: Score -> Stufe (map_score_to_severity)."""
    return 6 if score >= 200 else 5 if score >= 100 else 4 if score >= 50 else 3 if score >= 10 else 2


def parse_live(rows):
    """Aktive Flows mit Warnung (flow/active_list.lua) -> Einträge wie parse_alerts, family „live“."""
    out = []
    for f in rows or []:
        if not isinstance(f, dict) or not f.get("alerts"):
            continue
        al = [a for a in f["alerts"] if isinstance(a, dict)]
        pre = f.get("predominant_alert") if isinstance(f.get("predominant_alert"), dict) else {}
        top = next((a for a in al if a.get("is_predominant")), None) or max(al, key=lambda a: _num(a.get("score")), default={})
        name = str(pre.get("name") or top.get("alert_label") or "")
        if not name:
            continue
        cli = f.get("client") if isinstance(f.get("client"), dict) else {}
        srv = f.get("server") if isinstance(f.get("server"), dict) else {}
        loc = lambda e: "local" if e.get("localhost") else "remote" if e.get("remotehost") else ""
        org = lambda k: str((f.get(k) or {}).get("name") or "") if isinstance(f.get(k), dict) and (f.get(k) or {}).get("asn") else ""
        app = f.get("application") if isinstance(f.get("application"), dict) else {}
        l4 = str(_val(f.get("l4_proto"), "name") or "")
        out.append(dict(ts=int(_num(f.get("last_seen"))), family="live", name=name, sev=int(_num(pre.get("severity_id"))) or _score_sev(_num(top.get("score"))),
                        score=int(_num(f.get("score"))), descr=", ".join(str(a.get("alert_label")) for a in al if a is not top and a.get("alert_label"))[:200],
                        cli=str(cli.get("ip") or ""), cli_name=_hostname(cli), cli_cc=str(cli.get("country") or "")[:2].upper(), cli_loc=loc(cli), cli_org=org("cli_asn"),
                        srv=str(srv.get("ip") or ""), srv_name=_hostname(srv), srv_cc=str(srv.get("country") or "")[:2].upper(), srv_loc=loc(srv), srv_org=org("srv_asn"),
                        app=f"{l4}:{app['name']}" if l4 and app.get("name") else str(app.get("name") or ""), info=str(f.get("info") or "")[:160],
                        first=int(_num(f.get("first_seen")))))
    return out


def _alerts(cl, ids, now):
    """Warnungen (24 h), Kennzahlen je Schnittstelle und Top-Anwendungen."""
    end = int(now)
    alerts, apps = [], {}
    iface = dict(flows=0, alerted_warning=0, alerted_error=0, anomalies_local=0, anomalies_remote=0, engaged=0, drops=0)
    for ifid in ids:
        for fam in ("flow", "host"):
            rsp = _get(cl, f"/lua/rest/v2/get/{fam}/alert/list.lua", ifid=ifid, epoch_begin=end - ALERT_WINDOW_S, epoch_end=end,
                       start=0, length=MAX_ALERTS, sort="tstamp", order="desc")
            alerts += parse_alerts(rsp.get("records") if isinstance(rsp, dict) else rsp, fam)
        try:  # ältere ntopng-Versionen kennen active_list.lua nicht
            live = _get(cl, "/lua/rest/v2/get/flow/active_list.lua", ifid=ifid, start=0, length=MAX_LIVE, sort="score", order="desc")
            alerts += parse_live(live.get("data") if isinstance(live, dict) else live)
        except DriverError:
            pass
        d = _get(cl, "/lua/rest/v2/get/interface/data.lua", ifid=ifid) or {}
        if isinstance(d, dict):
            for k, src in (("flows", "num_flows"), ("alerted_warning", "alerted_flows_warning"), ("alerted_error", "alerted_flows_error"),
                           ("anomalies_local", "num_local_hosts_anomalies"), ("anomalies_remote", "num_remote_hosts_anomalies"),
                           ("engaged", "engaged_alerts"), ("drops", "drops")):
                iface[k] += int(_num(d.get(src)))
        for x in _get(cl, "/lua/rest/v2/get/interface/l7/stats.lua", ifid=ifid, ndpistats_mode="sinceStartup", max_values=12) or []:
            if isinstance(x, dict) and x.get("label") and str(x["label"]).lower() != "other":
                apps[str(x["label"])] = apps.get(str(x["label"]), 0) + int(_num(x.get("value")))
    hist = sorted([a for a in alerts if a["family"] != "live"], key=lambda x: -x["ts"])[:MAX_ALERTS]
    live = sorted([a for a in alerts if a["family"] == "live"], key=lambda x: (-x["sev"], -x["ts"]))[:MAX_LIVE]
    return sorted(hist + live, key=lambda x: -x["ts"]), iface, [dict(name=k, bytes=v) for k, v in sorted(apps.items(), key=lambda kv: -kv[1])[:12]]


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
        if now - state.get("alerts_ts", 0) >= ALERT_EVERY_S or conf.get("manual") or state.get("alerts_v") != ALERTS_V:
            state["alerts_ts"], state["alerts_v"] = now, ALERTS_V
            try:
                state["alerts"], state["iface"], state["apps"] = _alerts(cl, ids, now)
                state.pop("alerts_err", None)
            except DriverError as ex:  # z. B. ältere ntopng-Version ohne diese Abfragen
                state["alerts_err"] = str(ex)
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
    al = state.get("alerts") or []
    alert_info = dict(ts=state.get("alerts_ts"), error=state.get("alerts_err"), total=len(al),
                      by_sev={SEVERITY.get(k, str(k)): sum(1 for a in al if a["sev"] == k) for k in sorted({a["sev"] for a in al})})
    return (dict(info=info, clients=clients, hosts=top, remote=remote, alerts=al, alert_info=alert_info, iface=state.get("iface"), apps=state.get("apps") or []),
            {"hosts": info["hosts"], "alerts": info["alerts"]}, state)


def test(conf):
    res, _, _ = poll(conf, {})
    return {k: res["info"][k] for k in ("interfaces", "hosts", "local", "alerts")}


def action(conf, state, kind, params):
    raise DriverError("Diese Integration kann nur lesen")
