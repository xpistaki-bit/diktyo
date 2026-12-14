"""Auffälligkeiten: Liste, „ist normal“, „nicht mehr melden“, Einstellungen."""
from fastapi import APIRouter, Body, Depends, HTTPException

from . import anomaly
from .auth import profile_access, require_user
from .db import audit, db

router = APIRouter(prefix="/api/profiles/{pid}/anomalies")


@router.get("")
def anomalies_get(pid: int, days: int = 14, user=Depends(require_user)):
    with db() as c:
        profile_access(c, user, pid)
        return anomaly.listing(c, pid, max(1, min(days, 30)))


@router.put("/settings")
def anomalies_settings(pid: int, body: dict = Body(...), user=Depends(require_user)):
    with db() as c:
        profile_access(c, user, pid, "edit")
        s = anomaly.save_settings(c, pid, body)
        audit(c, "anomaly.settings", user["id"], pid, s)
        return anomaly.listing(c, pid)


@router.post("/{aid}/normal")
def anomalies_normal(pid: int, aid: int, user=Depends(require_user)):
    with db() as c:
        profile_access(c, user, pid, "edit")
        if not anomaly.mark_normal(c, pid, aid):
            raise HTTPException(404, "Auffälligkeit nicht gefunden")
        audit(c, "anomaly.normal", user["id"], pid, dict(id=aid))
        return anomaly.listing(c, pid)


@router.post("/{aid}/exclude")
def anomalies_exclude(pid: int, aid: int, user=Depends(require_user)):
    with db() as c:
        profile_access(c, user, pid, "edit")
        k = anomaly.exclude(c, pid, aid)
        if k is None:
            raise HTTPException(404, "Auffälligkeit nicht gefunden")
        audit(c, "anomaly.exclude", user["id"], pid, dict(id=aid, key=k))
        return anomaly.listing(c, pid)
