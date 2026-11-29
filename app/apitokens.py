"""API-Tokens: Zugriff auf die REST-API ohne Browser-Sitzung („Authorization: Bearer dk_…“).

Ein Token handelt im Namen seines Kontos – nie mit mehr Rechten als das Konto selbst (Rollen je Profil gelten weiter).
Zusätzlich eingeschränkt:
- scope „read“: nur lesende Aufrufe (GET/HEAD);
- optional nur ein Profil;
- nur Profil-Daten (/api/profiles…), Katalog (lesen), Status, Scan-Aufträge und der MCP-Server (/mcp, nur lesend) – Konto, Anmeldung, Benutzer, Einstellungen,
  Sicherung, Updates und weitere Tokens nur mit Anmeldung im Browser;
- auch innerhalb eines Profils nicht: Profil löschen, Mitglieder, Prometheus-Token, Router-Konfigurationen herunterladen.
Gespeichert wird nur der SHA-256-Hash; das Token selbst wird einmal beim Anlegen angezeigt.
"""
import re
import secrets
import time

from fastapi import HTTPException

from . import security, users

PREFIX = "dk_"
MAX_PER_USER = 50
DAYS = (0, 30, 90, 365)  # 0 = unbegrenzt
READ = ("GET", "HEAD")
_DENY = [
    (re.compile(r"^/api/profiles/\d+/?$"), ("DELETE",)),
    (re.compile(r"^/api/profiles/\d+/members(/.*)?$"), None),
    (re.compile(r"^/api/profiles/\d+/prometheus/token$"), None),
    (re.compile(r"^/api/profiles/\d+/configs/\d+/download$"), None),
    (re.compile(r"^/api/profiles/\d+/integrations/\d+/config-backup$"), None),
]
_PROFILE = re.compile(r"^/api/profiles/(\d+)(/|$)")


class TokenError(Exception):
    pass


def new():
    tok = PREFIX + secrets.token_urlsafe(32)
    return tok, security.sha256(tok)


def out(r):
    return dict(id=r["id"], name=r["name"], prefix=r["prefix"], scope=r["scope"], profile_id=r["profile_id"],
                profile=r["pname"] if "pname" in r.keys() else None, created=r["created"], expires=r["expires"],
                last_used=r["last_used"], last_ip=r["last_ip"], expired=bool(r["expires"] and r["expires"] < time.time()))


def listing(c, uid):
    return [out(r) for r in c.execute("""SELECT t.*, p.name AS pname FROM api_tokens t LEFT JOIN profiles p ON p.id = t.profile_id
                                         WHERE t.user_id=? ORDER BY t.created DESC""", (uid,))]


def create(c, uid, name, scope="read", profile_id=None, days=0):
    name = str(name or "").strip()[:80]
    if not name:
        raise TokenError("Bitte einen Namen für das Token angeben")
    if scope not in ("read", "write"):
        raise TokenError("Unbekannte Berechtigung")
    try:
        days = int(days or 0)
    except (TypeError, ValueError):
        days = -1
    if days not in DAYS:
        raise TokenError("Unbekannte Gültigkeit")
    if c.execute("SELECT COUNT(*) FROM api_tokens WHERE user_id=?", (uid,)).fetchone()[0] >= MAX_PER_USER:
        raise TokenError("Zu viele API-Tokens – bitte alte löschen")
    tok, th = new()
    now = time.time()
    cur = c.execute("INSERT INTO api_tokens(user_id, name, token_hash, prefix, scope, profile_id, created, expires) VALUES(?,?,?,?,?,?,?,?)",
                    (uid, name, th, tok[:len(PREFIX) + 6], scope, profile_id or None, now, now + days * 86400 if days else None))
    return tok, cur.lastrowid


def revoke(c, uid, tid):
    return c.execute("DELETE FROM api_tokens WHERE id=? AND user_id=?", (tid, uid)).rowcount


def allowed(method, path, tok):
    """Fehlertext, wenn das Token diesen Aufruf nicht darf, sonst ''."""
    if path == "/mcp":  # MCP-Server: alle Werkzeuge lesen nur (POST ist dort das Protokoll); Profil prüft mcp.py
        return ""
    if tok["scope"] == "read" and method not in READ:
        return "Dieses API-Token darf nur lesen"
    ok = path in ("/api/state", "/api/profiles") or path.startswith(("/api/profiles/", "/api/jobs/")) \
        or (path.startswith("/api/catalog") and method in READ)
    if not ok:
        return "Mit einem API-Token nicht erlaubt – dafür bitte im Browser anmelden"
    for rx, methods in _DENY:
        if rx.match(path) and (methods is None or method in methods):
            return "Mit einem API-Token nicht erlaubt – dafür bitte im Browser anmelden"
    if tok["profile_id"]:
        m = _PROFILE.match(path)
        if (m and int(m.group(1)) != tok["profile_id"]) or (path == "/api/profiles" and method not in READ):
            return "Dieses API-Token gilt nur für ein anderes Profil"
    return ""


def user_for(c, request, raw):
    """Konto zum Token (wie eine Sitzung), sonst HTTPException 401/403."""
    from .auth import client_ip, rate_limit
    r = None
    if raw.startswith(PREFIX) and len(raw) < 200:
        r = c.execute("""SELECT u.*, t.id AS t_id, t.name AS t_name, t.scope AS t_scope, t.profile_id AS t_pid, t.last_used AS t_used
                         FROM api_tokens t JOIN users u ON u.id = t.user_id
                         WHERE t.token_hash=? AND (t.expires IS NULL OR t.expires>?)""", (security.sha256(raw), time.time())).fetchone()
    if not r:
        rate_limit(f"apitoken:{client_ip(request)}", 30)
        raise HTTPException(401, "API-Token ungültig oder abgelaufen")
    tok = dict(id=r["t_id"], name=r["t_name"], scope=r["t_scope"], profile_id=r["t_pid"])
    err = allowed(request.method, request.url.path, tok)
    if err:
        raise HTTPException(403, err)
    if time.time() - (r["t_used"] or 0) > 60:  # „zuletzt benutzt“ höchstens einmal je Minute schreiben
        c.execute("UPDATE api_tokens SET last_used=?, last_ip=? WHERE id=?", (time.time(), client_ip(request), r["t_id"]))
    u = users.public(r)
    u["sid"] = ""
    u["token"] = tok
    return u
