"""API: Integrationen (FRITZ!Box, SNMP), Ping-Überwachung, Messwerte."""
import json
import time

from fastapi import APIRouter, Body, Depends, HTTPException

from fastapi.responses import Response

from . import configbackup, integrations, metrics, monitor, security
from .auth import profile_access, require_admin, require_user, text, touch
from .db import audit, db, now, set_setting
from .drivers import DRIVERS, ERRORS, schema

router = APIRouter()


CORE = ("host", "port", "username")


def _names_by_mac(r):
    """Gerätenamen zu den MACs aus dem Traffic Analyzer (für die Anzeige auf der Karte)."""
    st = json.loads(r["state"] or "{}")
    macs = [x["mac"] for x in ((st.get("result") or {}).get("analyzer") or {}).get("clients") or []][:20]
    if not macs:
        return []
    with db() as c:
        q = f"SELECT i.mac, d.name FROM interfaces i JOIN devices d ON d.id=i.device_id WHERE d.profile_id=? AND i.mac IN ({','.join('?' * len(macs))})"
        return [dict(mac=x["mac"], name=x["name"]) for x in c.execute(q, (r["profile_id"], *macs))]


def _dns_names(r):
    """DNS-Filter-Karte: díktyo-Gerät zu jeder IP."""
    st = json.loads(r["state"] or "{}")
    ips = [x.get("ip") for x in ((st.get("result") or {}).get("clients") or []) if x.get("ip")][:60]
    if not ips:
        return []
    with db() as c:
        q = f"SELECT a.address, d.id, d.name FROM ip_addresses a JOIN devices d ON d.id=a.device_id WHERE d.profile_id=? AND a.address IN ({','.join('?' * len(ips))})"
        return [dict(ip=x["address"], id=x["id"], name=x["name"]) for x in c.execute(q, (r["profile_id"], *ips))]


def _smart_names(r):
    """Shelly/Tasmota-Karte: díktyo-Gerät (Name, ID) zu jedem Gerät – über die MAC, sonst die IP (Shelly Pro am Kabel meldet
    in /shelly die WLAN-MAC, im Netz hängt er mit der Ethernet-MAC)."""
    st = json.loads(r["state"] or "{}")
    devs = ((st.get("result") or {}).get("devices") or [])[:200]
    out = []
    with db() as c:
        for x in devs:
            hit = None
            if x.get("mac"):
                hit = c.execute("""SELECT d.id, d.name FROM interfaces i JOIN devices d ON d.id=i.device_id WHERE d.profile_id=? AND i.mac=?""",
                                (r["profile_id"], x["mac"])).fetchone()
            if not hit and x.get("ip"):
                hit = c.execute("""SELECT d.id, d.name FROM ip_addresses a JOIN devices d ON d.id=a.device_id WHERE d.profile_id=? AND a.address=?""",
                                (r["profile_id"], x["ip"])).fetchone()
            if hit:
                out.append(dict(mac=x.get("mac", ""), ip=x.get("ip", ""), id=hit["id"], name=hit["name"]))
    return out


def _out(r):
    st = json.loads(r["state"] or "{}")
    sec = integrations.secrets_of(r)
    return dict(can_backup=configbackup.can_backup(r), cfg_result=st.get("cfg_result"), cfg_ok=st.get("cfg_ok"),
                devices_by_mac=_names_by_mac(r) if r["driver"] == "asuswrt" else _smart_names(r) if r["driver"] == "shelly" else _dns_names(r) if r["driver"] == "dnsfilter" else [],
                id=r["id"], driver=r["driver"], name=r["name"], host=r["host"], port=r["port"], username=r["username"],
                options=json.loads(r["options"] or "{}"), secrets={k: security.MASK for k, v in sec.items() if v},
                password=security.MASK if sec.get("password") else "", device_id=r["device_id"], interval_s=r["interval_s"],
                enabled=bool(r["enabled"]), last_poll=r["last_poll"], last_ok=r["last_ok"], last_error=r["last_error"],
                summary=st.get("summary"), result=st.get("result"), poll_ms=r["poll_ms"],
                polling=round(time.time() - r["poll_started"]) if r["poll_started"] else None, hung=bool(r["hung_since"]),
                hang_limit=integrations.hang_limit(r))


def _body(body, old=None):
    drv = body.get("driver") if not old else old["driver"]
    if drv not in DRIVERS:
        raise HTTPException(400, "Unbekannter Treiber")
    host = text(body, "host", 120)
    if not host:
        raise HTTPException(400, "Adresse fehlt")
    try:
        interval = max(15, min(int(body.get("interval_s") or DRIVERS[drv].DEFAULT_INTERVAL), 3600))
    except ValueError:
        interval = DRIVERS[drv].DEFAULT_INTERVAL
    old_sec = integrations.secrets_of(old) if old else {}
    secrets, options = {}, {}
    for f in DRIVERS[drv].FIELDS:
        k = f["key"]
        if k in CORE or f.get("type") == "sshpub":  # reine Anzeige, wird nicht gespeichert
            continue
        v = body.get(k)
        if f.get("secret"):
            v = str(v or "")
            if v == security.MASK:
                v = old_sec.get(k, "")
            if v:
                secrets[k] = v
        elif f.get("type") == "select":
            allowed = [o[0] for o in f.get("options", [])]
            options[k] = v if v in allowed else f.get("default")
        elif v not in (None, ""):
            options[k] = str(v).strip()[:120]
    port = body.get("port")
    return dict(driver=drv, name=text(body, "name", 80) or DRIVERS[drv].NAME, host=host, port=int(port) if str(port or "").isdigit() else None,
                username=text(body, "username", 80), secret=security.encrypt(json.dumps(secrets)) if secrets else "",
                options=json.dumps(options), interval_s=interval, enabled=1 if body.get("enabled", True) else 0,
                device_id=int(body["device_id"]) if body.get("device_id") else None, _secrets=secrets, _options=options)


@router.get("/api/ssh-key")
def ssh_key(user=Depends(require_user)):
    """Öffentlicher Teil von díktyos SSH-Schlüssel (für Konfigurations-Backups ohne Passwort). Wird beim ersten Abruf erzeugt."""
    from . import sshcfg
    with db() as c:
        _, pub = sshcfg.own_key(c)
    return dict(public=pub, type="RSA 4096")


@router.get("/api/profiles/{pid}/integrations")
def list_(pid: int, user=Depends(require_user)):
    with db() as c:
        p, _ = profile_access(c, user, pid)
        rows = c.execute("SELECT * FROM integrations WHERE profile_id=? ORDER BY id", (pid,)).fetchall()
        return dict(integrations=[_out(r) for r in rows], drivers=schema(), monitor=monitor.settings(p), intervals=list(monitor.INTERVALS),
                    metrics_days=metrics.retention_days(c))


@router.post("/api/profiles/{pid}/integrations")
def create(pid: int, body: dict = Body(...), user=Depends(require_user)):
    with db() as c:
        profile_access(c, user, pid, "edit")
        v = _body(body)
        if v["device_id"] and not c.execute("SELECT 1 FROM devices WHERE id=? AND profile_id=?", (v["device_id"], pid)).fetchone():
            raise HTTPException(400, "Gerät gehört nicht zu diesem Profil")
        cur = c.execute("""INSERT INTO integrations(profile_id, driver, name, host, port, username, secret, options, interval_s, enabled, device_id, created)
                           VALUES(?,?,?,?,?,?,?,?,?,?,?,?)""", (pid, v["driver"], v["name"], v["host"], v["port"], v["username"], v["secret"],
                                                               v["options"], v["interval_s"], v["enabled"], v["device_id"], now()))
        audit(c, "integration.create", user["id"], pid, dict(driver=v["driver"], host=v["host"]))
        touch(c, pid, user)
        return _out(c.execute("SELECT * FROM integrations WHERE id=?", (cur.lastrowid,)).fetchone())


def _get(c, pid, iid):
    r = c.execute("SELECT * FROM integrations WHERE id=? AND profile_id=?", (iid, pid)).fetchone()
    if not r:
        raise HTTPException(404, "Integration nicht gefunden")
    return r


@router.put("/api/profiles/{pid}/integrations/{iid}")
def update(pid: int, iid: int, body: dict = Body(...), user=Depends(require_user)):
    with db() as c:
        profile_access(c, user, pid, "edit")
        old = _get(c, pid, iid)
        v = _body(body, old)
        c.execute("""UPDATE integrations SET name=?, host=?, port=?, username=?, secret=?, options=?, interval_s=?, enabled=?, device_id=?, last_poll=NULL
                     WHERE id=?""", (v["name"], v["host"], v["port"], v["username"], v["secret"], v["options"], v["interval_s"], v["enabled"],
                                    v["device_id"], iid))
        st = json.loads(old["state"] or "{}")
        if st.pop("ssh_hostkey", None) is not None or st.pop("token", None) is not None:  # nach dem Speichern neu anmelden / Schlüssel neu lernen
            c.execute("UPDATE integrations SET state=? WHERE id=?", (json.dumps(st, ensure_ascii=False), iid))
        touch(c, pid, user)
        return _out(_get(c, pid, iid))


@router.delete("/api/profiles/{pid}/integrations/{iid}")
def delete(pid: int, iid: int, user=Depends(require_user)):
    with db() as c:
        profile_access(c, user, pid, "edit")
        _get(c, pid, iid)
        c.execute("DELETE FROM integrations WHERE id=?", (iid,))
        c.execute("DELETE FROM series WHERE profile_id=? AND key LIKE ?", (pid, f"i{iid}:%"))
        from . import portforwards
        portforwards.forget_integration(c, pid, iid)
        touch(c, pid, user)
    return dict(ok=True)


# ------------------------------------------------------------ Portfreigaben und UPnP
@router.get("/api/profiles/{pid}/portforwards")
def portforwards_get(pid: int, device: int = 0, user=Depends(require_user)):
    from . import portforwards
    with db() as c:
        profile_access(c, user, pid)
        return portforwards.state(c, pid, device or None)


@router.get("/api/profiles/{pid}/portforwards.csv")
def portforwards_csv(pid: int, lang: str = "de", user=Depends(require_user)):
    from . import portforwards
    with db() as c:
        profile_access(c, user, pid)
        txt = portforwards.csv_text(portforwards.state(c, pid), "en" if lang == "en" else "de")
    return Response("\ufeff" + txt, media_type="text/csv; charset=utf-8",
                    headers={"Content-Disposition": 'attachment; filename="portfreigaben.csv"' if lang != "en" else 'attachment; filename="port-forwards.csv"'})


@router.post("/api/profiles/{pid}/portforwards/ack")
def portforwards_ack(pid: int, body: dict = Body(default={}), user=Depends(require_user)):
    from . import portforwards
    with db() as c:
        profile_access(c, user, pid, "edit")
        keys = body.get("keys")
        portforwards.ack(c, pid, [str(k) for k in keys] if isinstance(keys, list) else None)
        touch(c, pid, user)
        return portforwards.state(c, pid)


@router.put("/api/profiles/{pid}/portforwards/note")
def portforwards_note(pid: int, body: dict = Body(...), user=Depends(require_user)):
    from . import portforwards
    with db() as c:
        profile_access(c, user, pid, "edit")
        try:
            portforwards.set_note(c, pid, str(body.get("key") or ""), body.get("note"))
        except portforwards.PortError as ex:
            raise HTTPException(400, str(ex))
        touch(c, pid, user)
        return portforwards.state(c, pid)


@router.post("/api/profiles/{pid}/integrations/test")
def test(pid: int, body: dict = Body(...), user=Depends(require_user)):
    """Verbindung prüfen, ohne zu speichern (Passwort-Platzhalter nimmt das gespeicherte)."""
    with db() as c:
        profile_access(c, user, pid, "edit")
        old = _get(c, pid, int(body["id"])) if body.get("id") else None
        v = _body(body, old)
    conf = {**v["_options"], **v["_secrets"], "host": v["host"], "port": v["port"], "username": v["username"]}
    if v["driver"] == "shelly":
        with db() as c:
            conf["targets"] = integrations.smart_targets(c, pid, conf)
    try:
        return dict(ok=True, result=DRIVERS[v["driver"]].test(conf))
    except ERRORS as ex:
        raise HTTPException(400, str(ex))
    except Exception as ex:
        raise HTTPException(400, f"{type(ex).__name__}: {ex}")


@router.post("/api/profiles/{pid}/integrations/diagnose")
def diagnose(pid: int, body: dict = Body(...), user=Depends(require_user)):
    """Schrittweise Fehlersuche (bisher für SNMP): Netzweg, Erreichbarkeit, SNMP-Dienst, Anmeldung."""
    import ipaddress
    with db() as c:
        profile_access(c, user, pid, "edit")
        old = _get(c, pid, int(body["id"])) if body.get("id") else None
        v = _body(body, old)
        drv = DRIVERS[v["driver"]]
        if not hasattr(drv, "diagnose"):
            raise HTTPException(400, "Für diese Integration gibt es keine Diagnose")
        # Router zwischen díktyo und Gerät: ein Gerät mit Adressen in díktyos Netz und im Netz des Ziels
        hint = None
        try:
            from .scan import netinfo
            tgt = ipaddress.ip_network(f'{v["host"]}/24', strict=False)
            local = [ipaddress.ip_network(i["cidr"]) for i in netinfo.interfaces()]
            by_dev = {}
            for r in c.execute("""SELECT a.device_id, a.address, d.name, d.type FROM ip_addresses a JOIN devices d ON d.id=a.device_id
                                  WHERE a.profile_id=? AND d.type IN ('router','mesh','firewall')""", (pid,)):
                by_dev.setdefault(r["device_id"], []).append(r)
            for rows in by_dev.values():
                ips = [ipaddress.ip_address(r["address"]) for r in rows]
                wan = next((ip for ip in ips if ip in tgt and str(ip) != v["host"]), None)
                if wan and any(ip in n for ip in ips for n in local):
                    hint = (str(wan), rows[0]["name"])
                    break
        except ValueError:
            pass
        expected = None
        if old and old["device_id"] and v["driver"] == "snmp":
            expected = c.execute("SELECT COUNT(*) FROM interfaces WHERE device_id=? AND port_no IS NOT NULL", (old["device_id"],)).fetchone()[0] or None
    conf = {**v["_options"], **v["_secrets"], "host": v["host"], "port": v["port"], "username": v["username"], "expected_ports": expected}
    try:
        return drv.diagnose(conf, hint)
    except ERRORS as ex:
        raise HTTPException(400, str(ex))


@router.post("/api/profiles/{pid}/integrations/{iid}/poll")
def poll_now(pid: int, iid: int, user=Depends(require_user)):
    with db() as c:
        profile_access(c, user, pid, "edit")
        _get(c, pid, iid)
    try:
        integrations.poll(iid, by="web")
    except integrations.Busy:
        raise HTTPException(409, "Diese Integration wird gerade abgefragt – bitte kurz warten")
    with db() as c:
        return _out(_get(c, pid, iid))


@router.put("/api/profiles/{pid}/monitor")
def monitor_put(pid: int, body: dict = Body(...), user=Depends(require_user)):
    with db() as c:
        p, _ = profile_access(c, user, pid, "edit")
        st = json.loads(p["settings"] or "{}")
        m = monitor.settings(p)
        if "enabled" in body:
            m["enabled"] = bool(body["enabled"])
        if int(body.get("interval_s") or 0) in monitor.INTERVALS:
            m["interval_s"] = int(body["interval_s"])
        st["monitor"] = m
        c.execute("UPDATE profiles SET settings=? WHERE id=?", (json.dumps(st, ensure_ascii=False), pid))
        touch(c, pid, user)
        return m


@router.get("/api/profiles/{pid}/metrics")
def metrics_get(pid: int, keys: str, since: int = 7200, points: int = 240, user=Depends(require_user)):
    with db() as c:
        profile_access(c, user, pid)
        return metrics.query(c, pid, [k for k in keys.split(",") if k][:20], since, points=max(20, min(points, 400)))


@router.put("/api/settings/metrics")
def metrics_days_put(body: dict = Body(...), admin=Depends(require_admin)):
    try:
        days = max(1, min(int(body.get("days") or metrics.DEFAULT_DAYS), metrics.MAX_DAYS))
    except ValueError:
        raise HTTPException(400, "Ungültige Angabe")
    with db() as c:
        set_setting(c, "metrics_days", days)
    return dict(days=days)


@router.get("/api/profiles/{pid}/events")
def events_list(pid: int, limit: int = 30, user=Depends(require_user)):
    with db() as c:
        profile_access(c, user, pid)
        rows = c.execute("SELECT * FROM events WHERE profile_id=? ORDER BY id DESC LIMIT ?", (pid, max(1, min(limit, 200)))).fetchall()
        return dict(events=[dict(id=r["id"], ts=r["ts"], kind=r["kind"], device_id=r["device_id"], data=json.loads(r["data"] or "{}"),
                                 delivered=r["delivered"]) for r in rows])


# ------------------------------------------------------------ Konfigurations-Backups
@router.post("/api/profiles/{pid}/integrations/{iid}/config-backup")
def config_backup_now(pid: int, iid: int, body: dict = Body(default={}), user=Depends(require_user)):
    import re
    totp = str(body.get("totp") or "").replace(" ", "")
    if totp and not re.fullmatch(r"\d{6,8}", totp):
        raise HTTPException(400, "Der Code aus der App hat 6 Ziffern")
    with db() as c:
        profile_access(c, user, pid, "edit")
        _get(c, pid, iid)
    res = configbackup.run(iid, interactive=True, totp=totp or None)
    if res["status"] == "error":
        raise HTTPException(400, res["message"])
    return res


def _sf(pid, iid, user, action):
    from .drivers import DRIVERS, ERRORS
    with db() as c:
        profile_access(c, user, pid, "edit")
        row = _get(c, pid, iid)
    drv = DRIVERS[row["driver"]]
    if not hasattr(drv, "second_factor_state"):
        raise HTTPException(400, "Diese Integration kennt keinen zweiten Faktor")
    state = json.loads(row["state"] or "{}")
    try:
        if action == "state":
            out = dict(state=drv.second_factor_state(integrations.conf_of(row), state))
        else:
            drv.second_factor_stop(integrations.conf_of(row), state)
            out = dict(state="stopped")
    except ERRORS as ex:
        raise HTTPException(400, str(ex))
    with db() as c:
        st = json.loads(c.execute("SELECT state FROM integrations WHERE id=?", (iid,)).fetchone()["state"] or "{}")
        if "sf_token" not in state:
            st.pop("sf_token", None)
        c.execute("UPDATE integrations SET state=? WHERE id=?", (json.dumps(st, ensure_ascii=False), iid))
    return out


@router.get("/api/profiles/{pid}/integrations/{iid}/second-factor")
def second_factor_state(pid: int, iid: int, user=Depends(require_user)):
    return _sf(pid, iid, user, "state")


@router.delete("/api/profiles/{pid}/integrations/{iid}/second-factor")
def second_factor_stop(pid: int, iid: int, user=Depends(require_user)):
    return _sf(pid, iid, user, "stop")


@router.get("/api/profiles/{pid}/configs")
def configs_list(pid: int, device_id: int = 0, user=Depends(require_user)):
    with db() as c:
        profile_access(c, user, pid)
        return dict(configs=configbackup.listing(c, pid, device_id or None))


def _cfg(c, pid, cid):
    r = c.execute("SELECT * FROM config_backups WHERE id=? AND profile_id=?", (cid, pid)).fetchone()
    if not r:
        raise HTTPException(404, "Konfigurations-Backup nicht gefunden")
    return r


@router.get("/api/profiles/{pid}/configs/{cid}/download")
def config_download(pid: int, cid: int, text: int = 0, user=Depends(require_user)):
    with db() as c:
        profile_access(c, user, pid)
        r = _cfg(c, pid, cid)
        audit(c, "config.download", user["id"], pid, dict(id=cid, text=bool(text)))
    if text and not r["is_text"]:  # lesbare Fassung (z. B. entschlüsselte ASUS-CFG, Geheimnisse maskiert)
        body = configbackup.text_of(r)
        if body is None:
            raise HTTPException(400, "Diese Datei lässt sich nicht lesbar machen")
        stem = r["filename"].rsplit(".", 1)[0]
        return Response(body, media_type="text/plain; charset=utf-8", headers={"Content-Disposition": f'attachment; filename="{stem}.txt"'})
    data = configbackup.read(cid)
    return Response(data, media_type="text/plain; charset=utf-8" if r["is_text"] else "application/octet-stream",
                    headers={"Content-Disposition": f'attachment; filename="{r["filename"]}"'})


@router.get("/api/profiles/{pid}/configs/{cid}/diff")
def config_diff(pid: int, cid: int, other: int, user=Depends(require_user)):
    with db() as c:
        profile_access(c, user, pid)
        d = configbackup.diff(c, pid, cid, other)
    if d is None:
        raise HTTPException(400, "Diese Konfigurationen lassen sich nicht vergleichen")
    return d


@router.delete("/api/profiles/{pid}/configs/{cid}")
def config_delete(pid: int, cid: int, user=Depends(require_user)):
    with db() as c:
        profile_access(c, user, pid, "edit")
        _cfg(c, pid, cid)
        c.execute("DELETE FROM config_backups WHERE id=?", (cid,))
    configbackup.path(cid).unlink(missing_ok=True)
    return dict(ok=True)
