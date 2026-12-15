"""Treiber NAS: Synology DSM, TrueNAS, Unraid – Modell, Version, Laufzeit, Auslastung, Volumes/Pools, Laufwerke mit
Temperatur und Zustand, Dienste/Container, Warnungen. Nur lesend.

- Synology DSM (Web-API): Anmeldung SYNO.API.Auth (Sitzung, wird nach der Abfrage abgemeldet), SYNO.DSM.Info,
  SYNO.Core.System.Utilization, SYNO.Storage.CGI.Storage (load_info), SYNO.Core.Upgrade.Server (Update-Hinweis).
  Konten mit Zwei-Faktor-Anmeldung gehen nicht – eigenen Benutzer ohne 2FA anlegen (Administratorgruppe nötig für die
  Speicherdaten).
- TrueNAS (SCALE/CORE mit API-Schlüssel): JSON-RPC 2.0 über WebSocket (wss://…/api/current, ab 25.04; Anmeldung
  auth.login_with_api_key, dann system.info, pool.query, disk.query, disk.temperatures, alert.list, service.query,
  app.query) oder REST v2.0 (veraltet, bis zur Abschaltung vorhanden). „automatisch“ nimmt JSON-RPC und fällt auf REST
  zurück. TrueNAS widerruft API-Schlüssel, die ohne TLS gesendet werden – JSON-RPC daher nur über HTTPS.
- QNAP QTS/QuTS hero (Web-API wie die QNAP-App): authLogin.cgi (Passwort Base64), manaRequest.cgi sysinfo, chartReq.cgi
  disk_usage (Volumes), qsmart.cgi all_hd_data (Laufwerke mit Zustand und Temperatur), sysRequest.cgi firm_update;
  Abmeldung danach. Konten mit Zwei-Schritt-Bestätigung gehen nicht – eigenen Benutzer anlegen.
- Unraid (ab 7.2, offizielle GraphQL-API mit API-Schlüssel): info, array (Paritäts-, Daten- und Cache-Laufwerke), docker.
Probleme (Volume beschädigt, Laufwerk nicht in Ordnung, Laufwerk heiß, Volume fast voll, Warnungen des NAS) stehen in
res["problems"] mit festem Schlüssel; integrations.apply_nas meldet neue einmal (Ereignis nas_problem).
"""
import httpx

from .controller import DriverError

NAME = "NAS (Synology, QNAP, TrueNAS, Unraid)"
DEFAULT_INTERVAL = 300
FIELDS = [
    dict(key="kind", label="System", type="select", default="synology", options=[["synology", "Synology DSM"], ["qnap", "QNAP (QTS, QuTS hero)"],
                                                                                 ["truenas", "TrueNAS (SCALE/CORE)"], ["unraid", "Unraid (ab 7.2)"]]),
    dict(key="host", label="Adresse", type="text", default="", required=True, placeholder="z. B. 192.168.1.20"),
    dict(key="port", label="Port (leer = 5001 Synology, 443 QNAP/TrueNAS/Unraid)", type="number", default=""),
    dict(key="https", label="HTTPS", type="select", default="yes", options=[["yes", "ja (Zertifikat wird nicht geprüft)"], ["no", "nein"]]),
    dict(key="username", label="Benutzer (Synology, QNAP)", type="text", default="", placeholder="z. B. diktyo", show=dict(kind=["synology", "qnap"])),
    dict(key="password", label="Passwort (Synology, QNAP) bzw. API-Schlüssel (TrueNAS, Unraid)", type="password", default="", secret=True),
    dict(key="api", label="Schnittstelle (TrueNAS)", type="select", default="auto", show=dict(kind="truenas"),
         options=[["auto", "automatisch (JSON-RPC, sonst REST)"], ["jsonrpc", "JSON-RPC (ab 25.04)"], ["rest", "REST (veraltet)"]]),
]
CAN_BACKUP = False
TEMP_WARN, FULL_WARN = 55, 90


def _base(conf, default_port, plain_port=None):
    https = conf.get("https", "yes") != "no"
    port = int(conf.get("port") or (default_port if https else plain_port or {5001: 5000, 443: 80}.get(default_port, 80)))
    return f"{'https' if https else 'http'}://{conf['host']}:{port}"


def _num(v, default=None):
    try:
        return float(v)
    except (TypeError, ValueError):
        return default


# ------------------------------------------------------------ Synology
SYNO_ERR = {400: "Benutzer oder Passwort falsch", 401: "Konto deaktiviert", 402: "keine Berechtigung", 403: "Konto verlangt Zwei-Faktor-Anmeldung – "
            "für díktyo einen eigenen Benutzer ohne 2FA anlegen", 404: "Zwei-Faktor-Code falsch", 407: "Adresse von díktyo ist auf dem NAS gesperrt "
            "(Systemsteuerung → Sicherheit → Schutz)", 408: "Passwort abgelaufen", 410: "Passwort muss geändert werden"}


def _syno(conf):
    with httpx.Client(base_url=_base(conf, 5001), verify=False, timeout=15) as cl:
        def call(api, method, version, **params):
            try:
                r = cl.post("/webapi/entry.cgi", data=dict(api=api, method=method, version=version, **params))
            except httpx.HTTPError as ex:
                raise DriverError(f"Synology nicht erreichbar: {ex}")
            try:
                j = r.json()
            except ValueError:
                raise DriverError(f"Synology: unerwartete Antwort (HTTP {r.status_code}) – Port und HTTPS prüfen")
            if not j.get("success"):
                code = (j.get("error") or {}).get("code")
                if api == "SYNO.API.Auth":
                    raise DriverError("Synology: " + SYNO_ERR.get(code, f"Anmeldung abgelehnt (Code {code})"))
                return None
            return j.get("data") or {}
        login = call("SYNO.API.Auth", "login", 6, account=conf.get("username") or "", passwd=conf.get("password") or "", session="diktyo", format="sid")
        sid = login.get("sid")
        try:
            info = call("SYNO.DSM.Info", "getinfo", 2, _sid=sid) or {}
            util = call("SYNO.Core.System.Utilization", "get", 1, _sid=sid) or {}
            stor = call("SYNO.Storage.CGI.Storage", "load_info", 1, _sid=sid)
            upd = call("SYNO.Core.Upgrade.Server", "check", 1, _sid=sid) or {}
        finally:
            try:
                call("SYNO.API.Auth", "logout", 6, session="diktyo", _sid=sid)
            except DriverError:
                pass
    if stor is None:
        raise DriverError("Synology: Speicherdaten nicht lesbar – der Benutzer muss zur Gruppe „administrators“ gehören")
    cpu = util.get("cpu") or {}
    out = dict(info=dict(kind="synology", model=info.get("model", ""), version=info.get("version_string", ""), hostname=info.get("hostname", ""),
                         uptime=int(_num(info.get("uptime"), 0)), temp=_num(info.get("temperature")),
                         cpu=(_num(cpu.get("user_load"), 0) + _num(cpu.get("system_load"), 0)) if cpu else None,
                         mem=_num((util.get("memory") or {}).get("real_usage"))),
               volumes=[], disks=[], services=[], alerts=[])
    for v in stor.get("volumes") or []:
        size = v.get("size") or {}
        st = str(v.get("status") or "")
        out["volumes"].append(dict(name=v.get("display_name") or v.get("vol_path") or v.get("id") or "", status=st, healthy=st in ("normal", ""),
                                   total=_num(size.get("total")), used=_num(size.get("used"))))
    for d in stor.get("disks") or []:
        st, sm = str(d.get("status") or ""), str(d.get("smart_status") or "")
        out["disks"].append(dict(name=d.get("name") or d.get("id") or "", model=(d.get("model") or "").strip(), serial=d.get("serial", ""),
                                 size=_num(d.get("size_total")), temp=_num(d.get("temp")), status=st if sm in ("", "normal") else f"{st}/SMART {sm}",
                                 healthy=st in ("normal", "") and sm in ("normal", "")))
    u = upd.get("update") or {}
    out["firmware"] = dict(installed=out["info"]["version"], latest=str(u.get("version") or ""), update=bool(u.get("available")), info="")
    return out


# ------------------------------------------------------------ TrueNAS
class _NoJsonRpc(Exception):
    """Unter /api/current antwortet kein WebSocket (TrueNAS vor 25.04)."""


def _truenas_rpc(conf):
    """JSON-RPC 2.0 über WebSocket -> dieselben Rohdaten wie die REST-Abfrage."""
    from .wsclient import WebSocket, WSError
    if conf.get("https", "yes") == "no":
        raise DriverError("TrueNAS: JSON-RPC nur über HTTPS – ohne TLS widerruft TrueNAS den API-Schlüssel")
    url = _base(conf, 443).replace("https://", "wss://", 1) + "/api/current"
    try:
        ws = WebSocket(url, timeout=20, verify=False)
    except WSError as ex:
        raise _NoJsonRpc(str(ex))  # „automatisch“ versucht dann REST (meldet selbst, wenn das NAS nicht erreichbar ist)
    seq = [0]

    def call(method, params=None, optional=False):
        seq[0] += 1
        ws.send({"jsonrpc": "2.0", "id": seq[0], "method": method, "params": params or []})
        while True:
            msg = ws.recv_json()
            if isinstance(msg, dict) and msg.get("id") == seq[0]:
                break  # Benachrichtigungen (ohne id) überspringen
        if "error" in msg:
            if optional:
                return None
            err = msg["error"] or {}
            raise DriverError(f"TrueNAS: {method} – {(err.get('data') or {}).get('reason') or err.get('message') or 'Fehler'}")
        return msg.get("result")
    try:
        if call("auth.login_with_api_key", [conf.get("password") or ""]) is not True:
            raise DriverError("TrueNAS: API-Schlüssel abgelehnt (Einstellungen → API-Schlüssel)")
        raw = dict(info=call("system.info") or {}, pools=call("pool.query") or [], disks=call("disk.query", optional=True) or [],
                   temps=call("disk.temperatures", optional=True) or {}, alerts=call("alert.list", optional=True) or [],
                   services=call("service.query", optional=True) or [], apps=call("app.query", optional=True) or [])
    except WSError as ex:
        raise DriverError(f"TrueNAS: Verbindung abgebrochen ({ex})")
    finally:
        ws.close()
    return raw


def _truenas(conf):
    api = conf.get("api") or "auto"
    if api in ("auto", "jsonrpc"):
        try:
            raw = _truenas_rpc(conf)
            return _truenas_parse(raw, "jsonrpc")
        except _NoJsonRpc as ex:
            if api == "jsonrpc":
                raise DriverError(f"TrueNAS: keine JSON-RPC-Schnittstelle ({ex}) – erst ab TrueNAS 25.04; sonst „REST“ wählen")
    return _truenas_parse(_truenas_rest(conf), "rest")


def _truenas_rest(conf):
    h = {"Authorization": f"Bearer {conf.get('password') or ''}"}
    with httpx.Client(base_url=_base(conf, 443) + "/api/v2.0", verify=False, timeout=20, headers=h) as cl:
        def get(path, optional=False, method="GET", body=None):
            try:
                r = cl.request(method, path, json=body)
            except httpx.HTTPError as ex:
                raise DriverError(f"TrueNAS nicht erreichbar: {ex}")
            if r.status_code in (401, 403):
                raise DriverError("TrueNAS: API-Schlüssel abgelehnt (Einstellungen → API-Schlüssel)")
            if r.status_code >= 400:
                if optional:
                    return None
                raise DriverError(f"TrueNAS: HTTP {r.status_code} bei {path}")
            try:
                return r.json()
            except ValueError:
                raise DriverError("TrueNAS: keine JSON-Antwort – Adresse/Port prüfen")
        info = get("/system/info")
        pools = get("/pool") or []
        disks = get("/disk", optional=True) or []
        temps = get("/disk/temperatures", optional=True, method="POST", body={"names": []}) or {}
        alerts = get("/alert/list", optional=True) or []
        services = get("/service", optional=True) or []
        apps = get("/app", optional=True) or []
    return dict(info=info, pools=pools, disks=disks, temps=temps, alerts=alerts, services=services, apps=apps)


def _truenas_parse(raw, via):
    info, pools, disks, temps, alerts, services, apps = (raw[k] for k in ("info", "pools", "disks", "temps", "alerts", "services", "apps"))
    out = dict(info=dict(kind="truenas", api=via, model=info.get("system_product") or info.get("model") or "", version=info.get("version", ""),
                         hostname=info.get("hostname", ""), uptime=int(_num(info.get("uptime_seconds"), 0)), temp=None, cpu=None,
                         mem=None), volumes=[], disks=[], services=[], alerts=[])
    for p in pools:
        size, alloc = _num(p.get("size")), _num(p.get("allocated"))
        out["volumes"].append(dict(name=p.get("name", ""), status=str(p.get("status") or ""), healthy=bool(p.get("healthy", p.get("status") == "ONLINE")),
                                   total=size, used=alloc))
    for d in disks:
        t = temps.get(d.get("name")) if isinstance(temps, dict) else None
        out["disks"].append(dict(name=d.get("name", ""), model=(d.get("model") or "").strip(), serial=d.get("serial", ""), size=_num(d.get("size")),
                                 temp=_num(t), status="", healthy=True))
    for s in services:
        if s.get("enable"):
            out["services"].append(dict(name=s.get("service", ""), running=s.get("state") == "RUNNING"))
    for a in apps:
        out["services"].append(dict(name=f"App {a.get('name', '')}", running=str(a.get("state") or "").upper() == "RUNNING"))
    for a in alerts:
        if not a.get("dismissed") and str(a.get("level") or "").upper() in ("WARNING", "ERROR", "CRITICAL", "ALERT", "EMERGENCY"):
            out["alerts"].append(dict(level=str(a["level"]).lower(), text=str(a.get("formatted") or a.get("text") or "")[:300], key=a.get("uuid") or a.get("klass")))
    out["firmware"] = dict(installed=out["info"]["version"], latest="", update=False, info="")
    return out


# ------------------------------------------------------------ QNAP
def _qx(text, *tags):
    """Erster Wert eines der Tags (mit oder ohne CDATA) aus einer QNAP-XML-Antwort."""
    import html as _h
    import re
    for tag in tags:
        m = re.search(rf"<{tag}>\s*(?:<!\[CDATA\[(.*?)\]\]>|([^<]*))\s*</{tag}>", text or "", re.S)
        if m:
            return _h.unescape((m.group(1) if m.group(1) is not None else m.group(2)) or "").strip()
    return ""


def _qblocks(text, tag):
    import re
    return [m.group(1) for m in re.finditer(rf"<{tag}>(.*?)</{tag}>", text or "", re.S)]


def _qsize(s):
    """„3.64 TB“, „931.51 GB“ oder Bytes -> Bytes"""
    import re
    m = re.match(r"\s*([\d.]+)\s*([KMGTP]?)i?B?", str(s or ""), re.I)
    if not m:
        return None
    return float(m.group(1)) * 1024 ** "KMGTP".find(m.group(2).upper()) * 1024 if m.group(2) else float(m.group(1))


QNAP_BAD = ("warning", "error", "abnormal", "degraded", "failed", "crash", "not active", "rebuilding", "read only", "read-only")


def _qnap(conf):
    import base64
    base = _base(conf, 443, plain_port=8080) + "/cgi-bin"
    with httpx.Client(verify=False, timeout=20) as cl:
        def get(path, params, optional=False):
            try:
                r = cl.get(base + path, params=params)
            except httpx.HTTPError as ex:
                raise DriverError(f"QNAP nicht erreichbar: {ex}")
            if r.status_code >= 400:
                if optional:
                    return ""
                raise DriverError(f"QNAP: HTTP {r.status_code} bei {path}")
            return r.text
        t = get("/authLogin.cgi", dict(user=conf.get("username") or "", pwd=base64.b64encode((conf.get("password") or "").encode()).decode(),
                                       remme="0", serviceKey="1"))
        if "QDocRoot" not in t:
            raise DriverError("QNAP: keine QTS-Antwort – Adresse/Port prüfen (HTTPS meist 443, HTTP 8080)")
        if _qx(t, "need_2sv") == "1":
            raise DriverError("QNAP: Konto verlangt Zwei-Schritt-Bestätigung – für díktyo einen eigenen Benutzer ohne 2SV anlegen")
        sid = _qx(t, "authSid")
        if _qx(t, "authPassed") != "1" or not sid:
            raise DriverError("QNAP: Benutzer oder Passwort falsch")
        try:
            si = get("/management/manaRequest.cgi", dict(subfunc="sysinfo", hd="no", multicpu="1", sid=sid))
            vol = get("/management/chartReq.cgi", dict(chart_func="disk_usage", disk_select="all", include="all", sid=sid), optional=True)
            hd = get("/disk/qsmart.cgi", dict(func="all_hd_data", sid=sid), optional=True)
            fw = get("/sys/sysRequest.cgi", dict(subfunc="firm_update", sid=sid), optional=True)
        finally:
            try:
                cl.get(base + "/authLogout.cgi", params=dict(sid=sid))
            except httpx.HTTPError:
                pass
    if _qx(si, "authPassed") == "0":
        raise DriverError("QNAP: keine Berechtigung (Administratorgruppe nötig)")
    up = sum(int(_num(_qx(si, k), 0)) * f for k, f in (("uptime_day", 86400), ("uptime_hour", 3600), ("uptime_min", 60), ("uptime_sec", 1)))
    tot, free = _num(_qx(si, "total_memory")), _num(_qx(si, "free_memory"))
    cpu = _num((_qx(si, "cpu_usage") or "").replace("%", "").strip())
    version = " ".join(x for x in (_qx(si, "version"), _qx(si, "build") and f"Build {_qx(si, 'build')}") if x)
    out = dict(info=dict(kind="qnap", model=_qx(si, "displayModelName", "modelName", "internalModelName"), version=version,
                         hostname=_qx(si, "server_name", "hostname"), uptime=up, temp=_num(_qx(si, "sys_tempc", "cpu_tempc")),
                         cpu=round(cpu) if cpu is not None else None, mem=round((tot - free) / tot * 100) if tot and free is not None else None),
               volumes=[], disks=[], services=[], alerts=[])
    use = {}
    for b in _qblocks(vol, "volumeUse"):
        use[_qx(b, "volumeValue")] = (_num(_qx(b, "total_size")), _num(_qx(b, "free_size")))
    for b in _qblocks(vol, "volume"):
        vid = _qx(b, "volumeValue")
        total, freeb = use.get(vid, (None, None))
        status = _qx(b, "volumeStatus", "volumeStat", "status")
        out["volumes"].append(dict(name=_qx(b, "volumeLabel") or f"Volume {vid}", status=status,
                                   healthy=not any(w in status.lower() for w in QNAP_BAD) and status not in ("-1", "-2"),
                                   total=total, used=(total - freeb) if total is not None and freeb is not None else None))
    for b in _qblocks(hd, "entry"):
        health = _qx(b, "Health")
        name = _qx(b, "Disk_Alias") or f"Laufwerk {_qx(b, 'HDNo')}"
        out["disks"].append(dict(name=name, model=_qx(b, "Model"), serial=_qx(b, "Serial", "SerialNo"), size=_qsize(_qx(b, "Capacity")),
                                 temp=_num(_qx(b, "oC")), status=health if health.upper() not in ("OK", "GOOD", "") else "",
                                 healthy=health.upper() in ("OK", "GOOD", "")))
    newv = _qx(fw, "newVersion")
    has = bool(newv) and newv.lower() not in ("none", "0", "")
    out["firmware"] = dict(installed=_qx(si, "version"), latest=newv if has else "", update=has if fw else None, info="")
    return out


# ------------------------------------------------------------ Unraid
UNRAID_Q = """query { info { os { hostname uptime } versions { core { unraid } } }
  array { state capacity { kilobytes { free used total } }
    parities { name device status temp size } disks { name device status temp size } caches { name device status temp size } }
  docker { containers { names state } } }"""
UNRAID_Q_OLD = """query { info { os { hostname uptime } versions { unraid } }
  array { state capacity { kilobytes { free used total } }
    parities { name device status temp size } disks { name device status temp size } caches { name device status temp size } }
  docker { containers { names state } } }"""


def _unraid(conf):
    h = {"x-api-key": conf.get("password") or "", "Content-Type": "application/json"}
    data = None
    for q in (UNRAID_Q, UNRAID_Q_OLD):
        try:
            r = httpx.post(_base(conf, 443) + "/graphql", json={"query": q}, headers=h, verify=False, timeout=20)
        except httpx.HTTPError as ex:
            raise DriverError(f"Unraid nicht erreichbar: {ex}")
        if r.status_code in (401, 403):
            raise DriverError("Unraid: API-Schlüssel abgelehnt (Einstellungen → Management Access → API-Schlüssel, Rolle „viewer“ genügt)")
        try:
            j = r.json()
        except ValueError:
            raise DriverError("Unraid: keine JSON-Antwort – ist die API aktiv (Unraid 7.2 oder Plugin „Unraid Connect“)?")
        if j.get("data") and not j.get("errors"):
            data = j["data"]
            break
        data = j.get("data") or data
    if not data:
        raise DriverError("Unraid: die API hat keine Daten geliefert")
    info, arr = data.get("info") or {}, data.get("array") or {}
    ver = (info.get("versions") or {})
    ver = (ver.get("core") or {}).get("unraid") or ver.get("unraid") or ""
    kb = ((arr.get("capacity") or {}).get("kilobytes") or {})
    out = dict(info=dict(kind="unraid", model="Unraid", version=str(ver), hostname=(info.get("os") or {}).get("hostname", ""),
                         uptime=0, temp=None, cpu=None, mem=None), volumes=[], disks=[], services=[], alerts=[])
    state = str(arr.get("state") or "")
    if kb:
        out["volumes"].append(dict(name="Array", status=state, healthy=state.upper() in ("STARTED", ""), total=_num(kb.get("total"), 0) * 1024,
                                   used=_num(kb.get("used"), 0) * 1024))
    for group in ("parities", "disks", "caches"):
        for d in arr.get(group) or []:
            st = str(d.get("status") or "")
            out["disks"].append(dict(name=d.get("name") or d.get("device") or "", model=d.get("device") or "", serial="",
                                     size=_num(d.get("size"), 0) * 1024 if d.get("size") else None, temp=_num(d.get("temp")),
                                     status=st, healthy=st.upper() in ("DISK_OK", "DISK_NP", "") ))
    for ct in (data.get("docker") or {}).get("containers") or []:
        names = ct.get("names") or []
        out["services"].append(dict(name=f"Docker {(names[0] if names else '?').lstrip('/')}", running=str(ct.get("state") or "").upper() == "RUNNING"))
    out["firmware"] = dict(installed=out["info"]["version"], latest="", update=False, info="")
    return out


# ------------------------------------------------------------ gemeinsam
def problems(res):
    """-> [dict(key, level, text)] – Schlüssel bleiben gleich, solange das Problem besteht."""
    out = []
    for v in res.get("volumes") or []:
        if not v.get("healthy"):
            out.append(dict(key=f"vol:{v['name']}:{v['status']}", level="error", text=f"Volume „{v['name']}“: {v['status'] or 'nicht in Ordnung'}"))
        if v.get("total") and v.get("used") is not None and v["used"] / v["total"] * 100 >= FULL_WARN:
            out.append(dict(key=f"full:{v['name']}", level="warning", text=f"Volume „{v['name']}“ zu {v['used'] / v['total'] * 100:.0f} % belegt"))
    for d in res.get("disks") or []:
        if not d.get("healthy"):
            out.append(dict(key=f"disk:{d['name']}:{d['status']}", level="error", text=f"Laufwerk {d['name']}: {d['status'] or 'nicht in Ordnung'}"))
        if d.get("temp") is not None and d["temp"] >= TEMP_WARN:
            out.append(dict(key=f"temp:{d['name']}", level="warning", text=f"Laufwerk {d['name']} ist {d['temp']:.0f} °C warm"))
    for a in res.get("alerts") or []:
        out.append(dict(key=f"alert:{a.get('key') or a['text'][:60]}", level=a["level"], text=a["text"]))
    return out


def poll(conf, state):
    kind = conf.get("kind") or "synology"
    res = {"synology": _syno, "qnap": _qnap, "truenas": _truenas, "unraid": _unraid}.get(kind, _syno)(conf)
    res["problems"] = problems(res)
    metrics = {}
    for v in res["volumes"]:
        if v.get("total"):
            metrics[f"vol:{v['name']}:pct"] = round(v["used"] / v["total"] * 100, 1)
    temps = [d["temp"] for d in res["disks"] if d.get("temp") is not None]
    if temps:
        metrics["disk_temp_max"] = max(temps)
    return res, metrics, state


def test(conf):
    res, _, _ = poll(conf, {})
    i = res["info"]
    return dict(model=i["model"], version=i["version"], volumes=len(res["volumes"]), disks=len(res["disks"]), problems=len(res["problems"]))


def action(conf, state, kind, params):
    raise DriverError("Diese Integration kann nur lesen")
