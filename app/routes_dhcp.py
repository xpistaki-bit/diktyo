"""Passive DHCP-Erkennung: Zustand des Lauschers, gesehene Anfragen je Profil, Ein/Aus (Administratoren)."""
from fastapi import APIRouter, Body, Depends

from . import dhcpwatch
from .auth import profile_access, require_admin, require_user
from .db import audit, db, set_setting

router = APIRouter()


@router.get("/api/profiles/{pid}/dhcp")
def dhcp_get(pid: int, user=Depends(require_user)):
    with db() as c:
        profile_access(c, user, pid)
        return dict(status=dhcpwatch.status(c), seen=dhcpwatch.listing(c, pid), admin=bool(user.get("is_admin")))


@router.put("/api/dhcp/settings")
def dhcp_settings(body: dict = Body(...), user=Depends(require_admin)):
    with db() as c:
        set_setting(c, "dhcp_listen", bool(body.get("enabled")))
        audit(c, "dhcp.settings", user["id"], None, dict(enabled=bool(body.get("enabled"))))
        return dhcpwatch.status(c)
