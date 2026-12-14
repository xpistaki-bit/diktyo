"""API: Schaltaktionen (nur Besitzer des Profils)."""
from fastapi import APIRouter, Body, Depends, HTTPException

from . import actions, quarantine, rules, schedules
from .auth import profile_access, require_user
from .db import audit, db, now

router = APIRouter(prefix="/api/profiles/{pid}")


@router.get("/devices/{did}/actions")
def device_actions(pid: int, did: int, port: int = 0, user=Depends(require_user)):
    with db() as c:
        _, role = profile_access(c, user, pid)
        if role != "owner":
            return dict(actions=[], allowed=False)
        return dict(actions=actions.available(c, pid, did, port or None), allowed=True,
                    ports=None if port else actions.switch_ports(c, pid, did))


@router.post("/devices/{did}/actions")
def device_action_run(pid: int, did: int, body: dict = Body(...), user=Depends(require_user)):
    with db() as c:
        profile_access(c, user, pid, "owner")
    try:
        res = actions.run(pid, user["id"], did, str(body.get("key") or ""), undo=body.get("undo") or None, port_no=int(body.get("port") or 0) or None)
    except actions.ActionError as ex:
        raise HTTPException(400, str(ex))
    if res["status"] == "error":
        raise HTTPException(400, res["message"])
    return res


@router.get("/actions")
def actions_recent(pid: int, user=Depends(require_user)):
    with db() as c:
        profile_access(c, user, pid)
        return dict(actions=actions.recent(c, pid))


@router.delete("/actions/{aid}/undo")
def action_cancel_undo(pid: int, aid: int, user=Depends(require_user)):
    with db() as c:
        profile_access(c, user, pid, "owner")
        if not actions.cancel_undo(c, pid, aid):
            raise HTTPException(404, "Kein geplantes Zurückschalten")
    return dict(ok=True)


# ------------------------------------------------------------ Zeitpläne
@router.get("/schedules")
def schedules_list(pid: int, device_id: int = 0, user=Depends(require_user)):
    with db() as c:
        profile_access(c, user, pid)
        return dict(schedules=schedules.listing(c, pid, device_id or None))


@router.post("/devices/{did}/schedules")
def schedule_create(pid: int, did: int, body: dict = Body(...), user=Depends(require_user)):
    with db() as c:
        profile_access(c, user, pid, "owner")
        try:
            sid = schedules.create(c, pid, user["id"], did, str(body.get("key") or ""), body.get("days"), body.get("start"), body.get("end"),
                                   int(body.get("port") or 0))
        except schedules.ScheduleError as ex:
            raise HTTPException(400, str(ex))
        audit(c, "schedule.create", user["id"], pid, dict(id=sid, device=did))
        return next(s for s in schedules.listing(c, pid) if s["id"] == sid)


@router.put("/schedules/{sid}")
def schedule_toggle(pid: int, sid: int, body: dict = Body(...), user=Depends(require_user)):
    with db() as c:
        profile_access(c, user, pid, "owner")
        if not c.execute("UPDATE schedules SET enabled=?, last_check=? WHERE id=? AND profile_id=?",
                         (1 if body.get("enabled") else 0, now(), sid, pid)).rowcount:
            raise HTTPException(404, "Zeitplan nicht gefunden")
        return next(s for s in schedules.listing(c, pid) if s["id"] == sid)


@router.delete("/schedules/{sid}")
def schedule_delete(pid: int, sid: int, user=Depends(require_user)):
    with db() as c:
        profile_access(c, user, pid, "owner")
        if not c.execute("DELETE FROM schedules WHERE id=? AND profile_id=?", (sid, pid)).rowcount:
            raise HTTPException(404, "Zeitplan nicht gefunden")
        audit(c, "schedule.delete", user["id"], pid, dict(id=sid))
    return dict(ok=True)


# ------------------------------------------------------------ Quarantäne
@router.get("/quarantine")
def quarantine_get(pid: int, user=Depends(require_user)):
    with db() as c:
        p, role = profile_access(c, user, pid)
        gws = quarantine.gateways(c, pid)
        return dict(settings=quarantine.settings(p), available=bool(gws), gateways=[dict(id=g["id"], name=g["name"], driver=g["driver"]) for g in gws],
                    devices=quarantine.listing(c, pid), owner=role == "owner")


@router.put("/quarantine")
def quarantine_put(pid: int, body: dict = Body(...), user=Depends(require_user)):
    with db() as c:
        profile_access(c, user, pid, "owner")
        if body.get("enabled") and not quarantine.gateways(c, pid):
            raise HTTPException(400, "Für die Quarantäne wird eine FRITZ!Box-, OPNsense- (mit Alias) oder MikroTik-Integration gebraucht")
        q = quarantine.save(c, pid, bool(body.get("enabled")), body.get("random", True) is not False)
        audit(c, "quarantine.settings", user["id"], pid, q)
        return q


@router.post("/quarantine/{qid}/release")
def quarantine_release(pid: int, qid: int, user=Depends(require_user)):
    with db() as c:
        profile_access(c, user, pid, "owner")
    res = quarantine.release(pid, qid)
    if res is None:
        raise HTTPException(404, "Eintrag nicht gefunden")
    if res["status"] == "error":
        raise HTTPException(400, res["message"])
    return res


# ------------------------------------------------------------ Änderungsverlauf
@router.get("/history")
def history(pid: int, device_id: int = 0, days: int = 7, kinds: str = "", q: str = "", user=Depends(require_user)):
    import datetime as dt
    from . import changes
    days = max(1, min(365, days))
    since = (dt.datetime.now().astimezone() - dt.timedelta(days=days)).isoformat(timespec="seconds")
    with db() as c:
        profile_access(c, user, pid)
        items = changes.timeline(c, pid, device_id or None, since, [k for k in kinds.split(",") if k] or None, q[:80], limit=500)
        return dict(items=items, summary=changes.summary(c, pid) if not device_id else None)


@router.delete("/history")
def history_clear(pid: int, kinds: str = "", older_than_days: int = 0, user=Depends(require_user)):
    """Verlauf löschen (nur Besitzer): kinds = change,status,action,quarantine; older_than_days = 0 für alles."""
    import datetime as dt
    from . import changes
    want = [k for k in kinds.split(",") if k in changes.CLEARABLE]
    if not want:
        raise HTTPException(400, "Nichts zum Löschen gewählt")
    if older_than_days < 0 or older_than_days > 3650:
        raise HTTPException(400, "Ungültiger Zeitraum")
    before = (dt.datetime.now().astimezone() - dt.timedelta(days=older_than_days)).isoformat(timespec="seconds") if older_than_days else None
    with db() as c:
        profile_access(c, user, pid, "owner")
        res = changes.clear(c, pid, want, before)
        audit(c, "history.clear", user["id"], pid, dict(res, older_than_days=older_than_days))
        return dict(deleted=res, total=sum(res.values()), kept=changes.kept(c, pid))


@router.get("/history.csv")
def history_csv(pid: int, days: int = 30, kinds: str = "", q: str = "", user=Depends(require_user)):
    import csv
    import datetime as dt
    import io
    from fastapi import Response
    from . import changes
    since = (dt.datetime.now().astimezone() - dt.timedelta(days=max(1, min(365, days)))).isoformat(timespec="seconds")
    with db() as c:
        profile_access(c, user, pid)
        items = changes.timeline(c, pid, None, since, [k for k in kinds.split(",") if k] or None, q[:80], limit=20000)
    buf = io.StringIO()
    w = csv.writer(buf, delimiter=";")
    w.writerow(["Zeit", "Art", "Gerät", "Feld", "Vorher", "Nachher", "Quelle", "Benutzer"])
    for x in items:
        w.writerow([x["ts"], f'{x["cat"]}:{x["kind"]}', x.get("device") or "", x.get("field") or "", x.get("old") or "", x.get("new") or "",
                    x.get("source") or "", x.get("user") or ""])
    return Response("\ufeff" + buf.getvalue(), media_type="text/csv; charset=utf-8",
                    headers={"Content-Disposition": f'attachment; filename="diktyo-verlauf-{pid}-{dt.date.today().isoformat()}.csv"'})


# ------------------------------------------------------------ Erreichbarkeit und Firmware
@router.get("/health")
def health_overview(pid: int, user=Depends(require_user)):
    from . import health
    with db() as c:
        profile_access(c, user, pid)
        return dict(devices=health.overview(c, pid))


@router.get("/devices/{did}/health")
def health_device(pid: int, did: int, user=Depends(require_user)):
    from . import health
    with db() as c:
        profile_access(c, user, pid)
        return health.device(c, pid, did)


# ------------------------------------------------------------ Übersicht
@router.get("/dashboard")
def dashboard_get(pid: int, user=Depends(require_user)):
    from . import dashboard
    with db() as c:
        profile_access(c, user, pid)
        return dashboard.build(c, pid)


@router.get("/stats")
def stats(pid: int, user=Depends(require_user)):
    """Kennzahlen für Startseiten-Dashboards (z. B. gethomepage „customapi“): flache Zahlen, ohne Listen."""
    from . import dashboard
    from .version import VERSION
    with db() as c:
        p, _ = profile_access(c, user, pid)
        d = dashboard.build(c, pid)
    k = d["counts"]
    return dict(profile=p["name"], devices=k["devices"], online=k["online"], offline=k["offline"], inbox=k["inbox"],
                firmware_updates=k["firmware"], port_forwards_new=k["portfw_new"], quarantine=k["quarantine"],
                availability=k["availability"], integrations_failing=len(d["broken"]),
                security_score=(k.get("security") or {}).get("score"), security_high=(k.get("security") or {}).get("high"), version=VERSION)


@router.get("/dashboard/layout")
def dashboard_layout_get(pid: int, lang: str = "de", user=Depends(require_user)):
    from . import dashlayout
    with db() as c:
        profile_access(c, user, pid)
        return dict(dashlayout.get(c, pid), candidates=dashlayout.candidates(c, pid, lang), sizes=list(dashlayout.SIZES))


@router.put("/dashboard/layout")
def dashboard_layout_put(pid: int, body: dict = Body(...), user=Depends(require_user)):
    from . import dashlayout
    with db() as c:
        profile_access(c, user, pid, "edit")
        try:
            return dashlayout.save(c, pid, None if body.get("reset") else body.get("items"))
        except dashlayout.LayoutError as ex:
            raise HTTPException(400, str(ex))


@router.post("/dashboard/pins")
def dashboard_pin_add(pid: int, body: dict = Body(...), user=Depends(require_user)):
    from . import dashlayout
    with db() as c:
        profile_access(c, user, pid, "edit")
        try:
            return dashlayout.add_pin(c, pid, body.get("pin"), body.get("size") or 6)
        except dashlayout.LayoutError as ex:
            raise HTTPException(400, str(ex))


# ------------------------------------------------------------ Wachliste
@router.get("/watch")
def watch_get(pid: int, user=Depends(require_user)):
    from . import watch
    with db() as c:
        profile_access(c, user, pid)
        return watch.state(c, pid)


@router.put("/devices/{did}/watch")
def watch_put(pid: int, did: int, body: dict = Body(...), user=Depends(require_user)):
    from . import watch
    with db() as c:
        profile_access(c, user, pid, "edit")
        try:
            if body.get("watch", True):
                watch.add(c, pid, did, body.get("note") or "")
            else:
                watch.remove(c, pid, did)
        except watch.WatchError as ex:
            raise HTTPException(400, str(ex))
        audit(c, "watch.add" if body.get("watch", True) else "watch.remove", user["id"], pid, dict(device_id=did))
        return watch.state(c, pid)


@router.post("/watch/ack")
def watch_ack(pid: int, body: dict = Body(default={}), user=Depends(require_user)):
    from . import watch
    with db() as c:
        profile_access(c, user, pid, "edit")
        watch.ack(c, pid, int(body.get("device_id") or 0) or None)
        return watch.state(c, pid)


# ------------------------------------------------------------ Regeln (Gerät offline / Dienst gestört -> Aktion)
@router.get("/rules")
def rules_list(pid: int, device_id: int = 0, user=Depends(require_user)):
    with db() as c:
        profile_access(c, user, pid)
        return dict(rules=rules.listing(c, pid, device_id or None))


@router.post("/devices/{did}/rules")
def rule_create(pid: int, did: int, body: dict = Body(...), user=Depends(require_user)):
    with db() as c:
        profile_access(c, user, pid, "owner")
        try:
            rid = rules.create(c, pid, user["id"], did, str(body.get("key") or ""), str(body.get("trigger") or "offline"),
                               body.get("delay_min", 3), body.get("cooldown_min", 30), body.get("max_per_day", 3), int(body.get("port") or 0),
                               body.get("check_id"))
        except rules.RuleError as ex:
            raise HTTPException(400, str(ex))
        audit(c, "rule.create", user["id"], pid, dict(id=rid, device=did, trigger=body.get("trigger")))
        return next(r for r in rules.listing(c, pid) if r["id"] == rid)


@router.put("/rules/{rid}")
def rule_toggle(pid: int, rid: int, body: dict = Body(...), user=Depends(require_user)):
    with db() as c:
        profile_access(c, user, pid, "owner")
        if not c.execute("UPDATE rules SET enabled=? WHERE id=? AND profile_id=?", (1 if body.get("enabled") else 0, rid, pid)).rowcount:
            raise HTTPException(404, "Regel nicht gefunden")
        audit(c, "rule.toggle", user["id"], pid, dict(id=rid, enabled=bool(body.get("enabled"))))
        return next(r for r in rules.listing(c, pid) if r["id"] == rid)


@router.delete("/rules/{rid}")
def rule_delete(pid: int, rid: int, user=Depends(require_user)):
    with db() as c:
        profile_access(c, user, pid, "owner")
        if not c.execute("DELETE FROM rules WHERE id=? AND profile_id=?", (rid, pid)).rowcount:
            raise HTTPException(404, "Regel nicht gefunden")
        audit(c, "rule.delete", user["id"], pid, dict(id=rid))
    return dict(ok=True)
