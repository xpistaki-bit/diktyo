"""Verbindungsqualität: Ziele, Messwerte, Einstellungen, Traceroute."""
from fastapi import APIRouter, Body, Depends, HTTPException

from . import netquality
from .auth import profile_access, require_user
from .db import audit, db

router = APIRouter(prefix="/api/profiles/{pid}/netq")


@router.get("")
def netq_get(pid: int, hours: int = 24, user=Depends(require_user)):
    with db() as c:
        profile_access(c, user, pid)
        return dict(netquality.overview(c, pid, max(1, min(hours, 336))), defaults=netquality.defaults(c, pid), intervals=list(netquality.INTERVALS))


@router.put("")
def netq_put(pid: int, body: dict = Body(...), user=Depends(require_user)):
    with db() as c:
        profile_access(c, user, pid, "edit")
        try:
            s = netquality.save(c, pid, body)
        except netquality.NetqError as ex:
            raise HTTPException(400, str(ex))
        audit(c, "netq.settings", user["id"], pid, s)
        return s


@router.post("/run")
def netq_run(pid: int, user=Depends(require_user)):
    with db() as c:
        profile_access(c, user, pid, "edit")
    netquality.run(pid)
    with db() as c:
        return netquality.overview(c, pid)


@router.post("/traceroute")
def netq_trace(pid: int, body: dict = Body(...), user=Depends(require_user)):
    with db() as c:
        profile_access(c, user, pid)
    try:
        res = netquality.traceroute(body.get("host"))
    except netquality.NetqError as ex:
        raise HTTPException(400, str(ex))
    with db() as c:
        return netquality.name_hops(c, pid, res)
