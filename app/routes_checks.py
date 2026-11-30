"""Dienst-Prüfungen (HTTP, HTTPS, TCP) je Gerät: anlegen, ändern, löschen, sofort prüfen, Liste je Profil."""
from fastapi import APIRouter, Body, Depends, HTTPException

from . import checks
from .auth import profile_access, require_user
from .db import audit, db, now

router = APIRouter(prefix="/api/profiles/{pid}")


def _get(c, pid, cid):
    r = c.execute("SELECT * FROM service_checks WHERE id=? AND profile_id=?", (cid, pid)).fetchone()
    if not r:
        raise HTTPException(404, "Diese Prüfung gibt es nicht")
    return r


@router.get("/checks")
def checks_list(pid: int, user=Depends(require_user)):
    with db() as c:
        profile_access(c, user, pid)
        return dict(checks=checks.listing(c, pid))


@router.get("/devices/{did}/checks")
def checks_device(pid: int, did: int, user=Depends(require_user)):
    with db() as c:
        profile_access(c, user, pid)
        if not c.execute("SELECT 1 FROM devices WHERE id=? AND profile_id=?", (did, pid)).fetchone():
            raise HTTPException(404, "Gerät nicht gefunden")
        return dict(checks=checks.listing(c, pid, did), suggest=checks.suggest(c, did), intervals=list(checks.INTERVALS))


@router.post("/devices/{did}/checks")
def checks_create(pid: int, did: int, body: dict = Body(...), user=Depends(require_user)):
    with db() as c:
        profile_access(c, user, pid, "edit")
        if not c.execute("SELECT 1 FROM devices WHERE id=? AND profile_id=?", (did, pid)).fetchone():
            raise HTTPException(404, "Gerät nicht gefunden")
        if c.execute("SELECT COUNT(*) FROM service_checks WHERE profile_id=?", (pid,)).fetchone()[0] >= 500:
            raise HTTPException(400, "Höchstens 500 Prüfungen je Profil")
        try:
            v = checks.clean(body)
        except checks.CheckError as ex:
            raise HTTPException(400, str(ex))
        cid = c.execute(f"INSERT INTO service_checks(profile_id, device_id, created, {', '.join(checks.FIELDS)}) VALUES(?,?,?,{','.join('?' * len(checks.FIELDS))})",
                        (pid, did, now(), *[v[k] for k in checks.FIELDS])).lastrowid
        audit(c, "check.create", user["id"], pid, dict(id=cid, device_id=did, **v))
    checks.run_due(ids=[cid])
    with db() as c:
        return checks.row_out(c, _get(c, pid, cid))


@router.put("/checks/{cid}")
def checks_update(pid: int, cid: int, body: dict = Body(...), user=Depends(require_user)):
    with db() as c:
        profile_access(c, user, pid, "edit")
        r = _get(c, pid, cid)
        try:
            v = checks.clean(body, dict(r))
        except checks.CheckError as ex:
            raise HTTPException(400, str(ex))
        c.execute(f"UPDATE service_checks SET {', '.join(k + '=?' for k in checks.FIELDS)}, fails=0, last_ts=NULL WHERE id=?",
                  (*[v[k] for k in checks.FIELDS], cid))
        audit(c, "check.update", user["id"], pid, dict(id=cid, **v))
    if v["enabled"]:
        checks.run_due(ids=[cid])
    with db() as c:
        return checks.row_out(c, _get(c, pid, cid))


@router.delete("/checks/{cid}")
def checks_delete(pid: int, cid: int, user=Depends(require_user)):
    with db() as c:
        profile_access(c, user, pid, "edit")
        _get(c, pid, cid)
        c.execute("DELETE FROM service_checks WHERE id=?", (cid,))
        audit(c, "check.delete", user["id"], pid, dict(id=cid))
        return dict(ok=True)


@router.post("/checks/{cid}/run")
def checks_run(pid: int, cid: int, user=Depends(require_user)):
    with db() as c:
        profile_access(c, user, pid)
        _get(c, pid, cid)
    checks.run_due(ids=[cid])
    with db() as c:
        return checks.row_out(c, _get(c, pid, cid))
