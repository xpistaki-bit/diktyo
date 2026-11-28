"""API-Tokens des eigenen Kontos verwalten (nur mit Anmeldung im Browser – ein Token kann keine Tokens anlegen)."""
from fastapi import APIRouter, Body, Depends, HTTPException, Request

from . import apitokens
from .auth import client_ip, profile_access, require_user
from .db import audit, db

router = APIRouter(prefix="/api/tokens")


@router.get("")
def token_list(user=Depends(require_user)):
    with db() as c:
        return dict(tokens=apitokens.listing(c, user["id"]))


@router.post("")
def token_create(request: Request, body: dict = Body(...), user=Depends(require_user)):
    pid = body.get("profile_id") or None
    with db() as c:
        if pid:
            try:
                pid = int(pid)
            except (TypeError, ValueError):
                raise HTTPException(400, "Profil nicht gefunden")
            profile_access(c, user, pid)
        try:
            tok, tid = apitokens.create(c, user["id"], body.get("name"), body.get("scope") or "read", pid, body.get("days") or 0)
        except apitokens.TokenError as ex:
            raise HTTPException(400, str(ex))
        audit(c, "token.create", user["id"], pid, dict(id=tid, name=str(body.get("name") or "")[:80], scope=body.get("scope") or "read",
                                                       ip=client_ip(request)))
        return dict(token=tok, tokens=apitokens.listing(c, user["id"]))


@router.delete("/{tid}")
def token_delete(tid: int, user=Depends(require_user)):
    with db() as c:
        if not apitokens.revoke(c, user["id"], tid):
            raise HTTPException(404, "Dieses Token gibt es nicht (mehr)")
        audit(c, "token.revoke", user["id"], None, dict(id=tid))
        return dict(tokens=apitokens.listing(c, user["id"]))
