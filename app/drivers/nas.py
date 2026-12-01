"""Treiber NAS: Synology DSM, TrueNAS, Unraid – Modell, Version, Laufzeit, Auslastung, Volumes/Pools, Laufwerke mit
Temperatur und Zustand, Dienste/Container, Warnungen. Nur lesend.

- Synology DSM (Web-API): Anmeldung SYNO.API.Auth (Sitzung, wird nach der Abfrage abgemeldet), SYNO.DSM.Info,
  SYNO.Core.System.Utilization, SYNO.Storage.CGI.Storage (load_info), SYNO.Core.Upgrade.Server (Update-Hinweis).
  Konten mit Zwei-Faktor-Anmeldung gehen nicht – eigenen Benutzer ohne 2FA anlegen (Administratorgruppe nötig für die
  Speicherdaten).
- TrueNAS (SCALE/CORE, REST v2.0 mit API-Schlüssel): system/info, pool, disk, disk/temperatures, alert/list, service, app.
  Seit TrueNAS 25.04 gilt die REST-API als veraltet (noch vorhanden); später folgt die JSON-RPC-Schnittstelle.
- Unraid (ab 7.2, offizielle GraphQL-API mit API-Schlüssel): info, array (Paritäts-, Daten- und Cache-Laufwerke), docker.
Probleme (Volume beschädigt, Laufwerk nicht in Ordnung, Laufwerk heiß, Volume fast voll, Warnungen des NAS) stehen in
res["problems"] mit festem Schlüssel; integrations.apply_nas meldet neue einmal (Ereignis nas_problem).
"""
import httpx

from .controller import DriverError

NAME = "NAS (Synology, TrueNAS, Unraid)"
DEFAULT_INTERVAL = 300
FIELDS = [
    dict(key="kind", label="System", type="select", default="synology", options=[["synology", "Synology DSM"], ["truenas", "TrueNAS (SCALE/CORE)"],
                                                                                 ["unraid", "Unraid (ab 7.2)"]]),
    dict(key="host", label="Adresse", type="text", default="", required=True, placeholder="z. B. 192.168.1.20"),
    dict(key="port", label="Port (leer = 5001 Synology, 443 TrueNAS/Unraid)", type="number", default=""),
    dict(key="https", label="HTTPS", type="select", default="yes", options=[["yes", "ja (Zertifikat wird nicht geprüft)"], ["no", "nein"]]),
    dict(key="username", label="Benutzer (Synology)", type="text", default="", placeholder="z. B. diktyo", show=dict(kind="synology")),
    dict(key="password", label="Passwort (Synology) bzw. API-Schlüssel (TrueNAS, Unraid)", type="password", default="", secret=True),
]
CAN_BACKUP = False
TEMP_WARN, FULL_WARN = 55, 90


def _base(conf, default_port):
    https = conf.get("https", "yes") != "no"
    port = int(conf.get("port") or (default_port if https else {5001: 5000, 443: 80}.get(default_port, 80)))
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
def _truenas(conf):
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
    out = dict(info=dict(kind="truenas", model=info.get("system_product") or info.get("model") or "", version=info.get("version", ""),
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
    res = {"synology": _syno, "truenas": _truenas, "unraid": _unraid}.get(kind, _syno)(conf)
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
