"""Regeln für neue Geräte: anlegen, ändern, sortieren, löschen, Vorschau, auf den Posteingang anwenden."""
from fastapi import APIRouter, Body, Depends, HTTPException

from . import devrules
from .auth import profile_access, require_user
from .db import audit, db

router = APIRouter(prefix="/api/profiles/{pid}/devrules")


def _err(fn):
    try:
        return fn()
    except devrules.RuleError as ex:
        raise HTTPException(400, str(ex))


@router.get("")
def devrules_list(pid: int, user=Depends(require_user)):
    with db() as c:
        profile_access(c, user, pid)
        return dict(rules=devrules.listing(c, pid))


@router.post("")
def devrules_create(pid: int, body: dict = Body(...), user=Depends(require_user)):
    with db() as c:
        profile_access(c, user, pid, "edit")
        rid = _err(lambda: devrules.save(c, pid, body))
        audit(c, "devrule.create", user["id"], pid, dict(id=rid))
        return dict(rules=devrules.listing(c, pid), id=rid)


@router.put("/{rid}")
def devrules_update(pid: int, rid: int, body: dict = Body(...), user=Depends(require_user)):
    with db() as c:
        profile_access(c, user, pid, "edit")
        _err(lambda: devrules.save(c, pid, body, rid))
        audit(c, "devrule.update", user["id"], pid, dict(id=rid))
        return dict(rules=devrules.listing(c, pid))


@router.post("/{rid}/move")
def devrules_move(pid: int, rid: int, body: dict = Body(...), user=Depends(require_user)):
    with db() as c:
        profile_access(c, user, pid, "edit")
        _err(lambda: devrules.move(c, pid, rid, body.get("direction")))
        return dict(rules=devrules.listing(c, pid))


@router.delete("/{rid}")
def devrules_delete(pid: int, rid: int, user=Depends(require_user)):
    with db() as c:
        profile_access(c, user, pid, "edit")
        if not c.execute("DELETE FROM device_rules WHERE id=? AND profile_id=?", (rid, pid)).rowcount:
            raise HTTPException(404, "Regel nicht gefunden")
        audit(c, "devrule.delete", user["id"], pid, dict(id=rid))
        return dict(rules=devrules.listing(c, pid))


@router.post("/preview")
def devrules_preview(pid: int, body: dict = Body(...), user=Depends(require_user)):
    with db() as c:
        profile_access(c, user, pid)
        try:
            _, cond, _ = devrules.clean(c, pid, dict(body, act={"watch": True}))
        except devrules.RuleError as ex:
            return dict(devices=[], error=str(ex))
        return dict(devices=devrules.preview(c, pid, cond))


@router.post("/apply")
def devrules_apply(pid: int, user=Depends(require_user)):
    with db() as c:
        profile_access(c, user, pid, "edit")
        n = devrules.apply_inbox(c, pid)
        audit(c, "devrule.apply", user["id"], pid, dict(devices=n))
        return dict(applied=n, rules=devrules.listing(c, pid))
