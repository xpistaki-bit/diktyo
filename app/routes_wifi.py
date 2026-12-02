"""WLAN-Kanäle und Nachbarnetze eines Profils (aus FRITZ!Box, ASUS …)."""
from fastapi import APIRouter, Depends

from . import wifichan
from .auth import profile_access, require_user
from .db import db

router = APIRouter(prefix="/api/profiles/{pid}")


@router.get("/wifi")
def wifi_get(pid: int, user=Depends(require_user)):
    with db() as c:
        profile_access(c, user, pid)
        return wifichan.report(c, pid)
