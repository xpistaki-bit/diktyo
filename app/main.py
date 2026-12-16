"""díktyo – Web-App (FastAPI + SQLite)."""
import pathlib
import re
import threading
import time

from fastapi import Body, Depends, FastAPI, HTTPException, Request, Response
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from . import catalog, mailer, msg_en, oidc, selfupdate, twofa, routes_actions, routes_backup, routes_catalog, routes_integrations, routes_inventory, routes_scan, routes_speed, routes_cabling, routes_locplan, routes_vlans, routes_prometheus, routes_oidc, routes_tokens, routes_security, routes_report, routes_checks, routes_netq, routes_dhcp, routes_devrules, routes_wifi, routes_anomaly, security, users, isp
from . import accesslog, ntopalerts, worldmap
from .scan import ident
from .auth import (COOKIE, ROLES, bearer, client_ip, current_user, lang_of, profile_access, rate_limit, require_admin, require_user,
                   start_session, text, touch)
from .db import audit, db, get_setting, migrate, now, set_setting
from .version import REPO_URL, VERSION

BASE = pathlib.Path(__file__).resolve().parent
CSRF_HEADER = "diktyo"  # Wert des Headers X-Requested-With bei ändernden API-Aufrufen

migrate()
with db() as _c:
    catalog.merge_seed(_c)
    ident.merge_seed(_c)
app = FastAPI(title="díktyo", version=VERSION, docs_url="/api/docs", redoc_url=None)


def _openapi():
    """OpenAPI mit API-Token (Bearer) – in der Swagger-Oberfläche unter /api/docs über „Authorize“ eintragen."""
    if app.openapi_schema:
        return app.openapi_schema
    from fastapi.openapi.utils import get_openapi
    s = get_openapi(title="díktyo", version=VERSION, routes=app.routes, description=(
        "REST-API von díktyo. Anmeldung mit einem API-Token aus *Mein Konto → API-Tokens*: "
        "`Authorization: Bearer dk_…`. Ein Token hat höchstens die Rechte seines Kontos; „nur lesen“ erlaubt nur GET. "
        "Konto, Benutzer, Einstellungen, Sicherung und Tokens gehen nur mit Anmeldung im Browser."))
    s.setdefault("components", {})["securitySchemes"] = {"token": {"type": "http", "scheme": "bearer", "description": "API-Token (dk_…)"}}
    s["security"] = [{"token": []}]
    app.openapi_schema = s
    return s


app.openapi = _openapi
app.include_router(routes_inventory.router)
app.include_router(routes_catalog.router)
app.include_router(routes_catalog.rules_router)
app.include_router(routes_backup.router)
app.include_router(routes_scan.router)
app.include_router(routes_integrations.router)
app.include_router(routes_actions.router)
app.include_router(routes_speed.router)
app.include_router(routes_cabling.router)
app.include_router(routes_locplan.router)
app.include_router(routes_vlans.router)
app.include_router(routes_prometheus.router)
app.include_router(routes_oidc.router)
app.include_router(routes_tokens.router)
app.include_router(routes_security.router)
app.include_router(routes_report.router)
app.include_router(routes_checks.router)
app.include_router(routes_netq.router)
app.include_router(isp.router)
app.include_router(routes_dhcp.router)
app.include_router(routes_devrules.router)
app.include_router(routes_wifi.router)
app.include_router(routes_anomaly.router)
app.include_router(worldmap.router)
app.include_router(ntopalerts.router)


def owner_count(c, pid):
    return c.execute("SELECT COUNT(*) FROM profile_members WHERE profile_id=? AND role='owner'", (pid,)).fetchone()[0]


def members_of(c, pid):
    return [dict(user_id=r["user_id"], email=r["email"], role=r["role"]) for r in c.execute(
        "SELECT m.user_id, m.role, u.email FROM profile_members m JOIN users u ON u.id = m.user_id WHERE m.profile_id=? "
        "ORDER BY CASE m.role WHEN 'owner' THEN 0 WHEN 'edit' THEN 1 ELSE 2 END, u.email", (pid,))]


def profile_out(p, role, member):
    return dict(id=p["id"], name=p["name"], description=p["description"], created=p["created"], updated=p["updated"],
                role=role, member=member, photo=p["photo"] if "photo" in p.keys() else "")


PHOTO_MAX = 600 * 1024
PHOTO_MAGIC = {"image/jpeg": (b"\xff\xd8\xff",), "image/png": (b"\x89PNG\r\n\x1a\n",), "image/webp": (b"RIFF",)}


@app.middleware("http")
async def csrf_guard(request: Request, call_next):
    # Browser senden eigene Header nie seitenübergreifend ohne CORS-Preflight, den wir nicht erlauben.
    # Aufrufe mit API-Token (Authorization: Bearer) kommen nicht aus dem Browser – ein Browser setzt diesen Header
    # seitenübergreifend ebenfalls nur nach einem CORS-Preflight.
    if request.url.path.startswith("/api/") and request.method not in ("GET", "HEAD", "OPTIONS") \
            and request.headers.get("x-requested-with") != CSRF_HEADER and bearer(request) is None:
        msg = "Fehlender Request-Header"
        return JSONResponse({"error": msg_en.en(msg) if lang_of(request) == "en" else msg}, status_code=403)
    return await call_next(request)


@app.middleware("http")
async def access_note(request: Request, call_next):
    """Zählt Zugriffe je Absender für die Weltkarte (zusammengefasst, ohne Pfade/Inhalte)."""
    resp = await call_next(request)
    try:
        accesslog.note(request, resp.status_code, bearer(request) is not None)
        if accesslog.due():
            from fastapi.concurrency import run_in_threadpool
            await run_in_threadpool(_access_flush)
    except Exception:  # Zählen darf nie eine Anfrage stören
        pass
    return resp


def _access_flush():
    with db() as c:
        accesslog.flush(c)


# ------------------------------------------------------------------ MCP-Server für KI-Assistenten (nur lesend, nur mit API-Token)
@app.post("/mcp")
async def mcp_post(request: Request):
    from urllib.parse import urlsplit
    from fastapi.concurrency import run_in_threadpool
    from . import mcp
    origin = request.headers.get("origin")
    if origin and urlsplit(origin).netloc != request.headers.get("host"):  # Schutz vor DNS-Rebinding aus dem Browser
        return JSONResponse({"error": "Origin nicht erlaubt"}, status_code=403)
    if bearer(request) is None:
        return JSONResponse({"error": "API-Token nötig (Authorization: Bearer dk_…)"}, status_code=401, headers={"WWW-Authenticate": "Bearer"})
    user = await run_in_threadpool(current_user, request)
    try:
        body = await request.json()
    except ValueError:
        return JSONResponse({"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "Parse error"}}, status_code=400)
    if isinstance(body, list):
        out = [r for r in [await run_in_threadpool(mcp.handle, user, m) for m in body] if r is not None]
        return JSONResponse(out) if out else Response(status_code=202)
    res = await run_in_threadpool(mcp.handle, user, body)
    return JSONResponse(res) if res is not None else Response(status_code=202)


@app.api_route("/mcp", methods=["GET", "DELETE"])
def mcp_other():
    return Response(status_code=405, headers={"Allow": "POST"})


# ------------------------------------------------------------------ Übersetzung der Server-Meldungen (für gespeicherte Texte)
@app.get("/api/i18n/messages")
def i18n_messages():
    return JSONResponse(msg_en.table(), headers={"Cache-Control": "public, max-age=3600"})


# ------------------------------------------------------------------ Status
@app.get("/api/state")
def state(request: Request):
    with db() as c:
        first = users.count(c) == 0
        user = current_user(request)
        upd = None
        if user and user.get("is_admin"):  # Hinweis in der Kopfzeile, ohne Netzabfrage (prüft der Hintergrunddienst)
            chk = selfupdate.info(c)["check"]
            upd = dict(available=bool(chk.get("available")), latest=chk.get("latest"))
        return dict(version=VERSION, repo=REPO_URL, first_run=first,
                    registration_open=first or bool(get_setting(c, "registration_open", False)),
                    mail_enabled=mailer.enabled(c), min_pw=users.MIN_PW, user=user, oidc=oidc.public(c), update=upd)


# ------------------------------------------------------------------ Anmeldung
@app.post("/api/auth/register")
def register(request: Request, response: Response, body: dict = Body(...)):
    rate_limit(f"reg:{client_ip(request)}", 20)
    with db() as c:
        c.execute("BEGIN IMMEDIATE")  # zwei gleichzeitige Erstanmeldungen dürfen nicht beide Admin werden
        first = users.count(c) == 0
        if not first and not get_setting(c, "registration_open", False):
            raise HTTPException(403, "Die Registrierung ist geschlossen. Bitte einen Administrator um ein Konto bitten.")
        u = users.create(c, body.get("email"), body.get("password"), is_admin=first)
        c.execute("UPDATE users SET lang=? WHERE id=?", (lang_of(request), u["id"]))
        start_session(c, response, u["id"], request)
        return dict(user=users.public(c.execute("SELECT * FROM users WHERE id=?", (u["id"],)).fetchone()))


@app.post("/api/auth/login")
def login(request: Request, response: Response, body: dict = Body(...)):
    rate_limit(f"login:{client_ip(request)}")
    with db() as c:
        u = users.by_email(c, body.get("email"))
        ok = security.check_pw(body.get("password") or "", u["pw_hash"] if u else security.DUMMY_HASH)
        if not u or not ok:
            raise HTTPException(401, "E-Mail-Adresse oder Passwort ist falsch")
        if twofa.enabled(u):  # zweiter Schritt: Code aus der Authenticator-App
            return dict(totp_required=True, ticket=twofa.new_ticket(c, u["id"]))
        start_session(c, response, u["id"], request)
        users.cleanup(c)
        audit(c, "auth.login", u["id"], None, dict(ip=client_ip(request)))
        return dict(user=users.public(u))


@app.post("/api/auth/login/totp")
def login_totp(request: Request, response: Response, body: dict = Body(...)):
    rate_limit(f"totp:{client_ip(request)}", 20)
    err = None
    with db() as c:
        try:
            u, kind = twofa.use_ticket(c, body.get("ticket"), body.get("code"))
        except twofa.TwoFAError as ex:
            err = str(ex)  # Fehlversuch zählt: erst nach dem Speichern melden
        else:
            start_session(c, response, u["id"], request)
            users.cleanup(c)
            audit(c, "auth.login", u["id"], None, dict(ip=client_ip(request), factor=kind))
            left = twofa.recovery_left(c.execute("SELECT * FROM users WHERE id=?", (u["id"],)).fetchone())
            return dict(user=users.public(u), recovery_used=kind == "recovery", recovery_left=left)
    raise HTTPException(401, err)


# ------------------------------------------------------------------ Passkeys (WebAuthn)
@app.post("/api/auth/passkey/options")
def passkey_login_options(request: Request):
    from . import passkeys
    rate_limit(f"pk-opt:{client_ip(request)}", 60)
    with db() as c:
        try:
            return passkeys.login_options(c, request.headers.get("origin"))
        except passkeys.PasskeyError as ex:
            raise HTTPException(400, str(ex))


@app.post("/api/auth/passkey/login")
def passkey_login(request: Request, response: Response, body: dict = Body(...)):
    """Anmeldung mit Passkey: ersetzt Passwort und zweiten Faktor (das Gerät prüft Fingerabdruck, Gesicht oder PIN)."""
    from . import passkeys
    rate_limit(f"login:{client_ip(request)}")
    with db() as c:
        try:
            u, pk = passkeys.login(c, request.headers.get("origin"), body.get("ticket"), body.get("credential"))
        except passkeys.PasskeyError as ex:
            err = str(ex)
        else:
            start_session(c, response, u["id"], request)
            users.cleanup(c)
            audit(c, "auth.login", u["id"], None, dict(ip=client_ip(request), factor="passkey", passkey=pk["name"]))
            return dict(user=users.public(u))
    raise HTTPException(401, err)


@app.get("/api/auth/passkeys")
def passkey_list(user=Depends(require_user)):
    from . import passkeys
    with db() as c:
        return dict(passkeys=passkeys.list_for(c, user["id"]))


@app.post("/api/auth/passkeys/options")
def passkey_register_options(request: Request, body: dict = Body(...), user=Depends(require_user)):
    from . import passkeys
    rate_limit(f"pk-reg:{user['id']}", 20)
    with db() as c:
        _check_pw(_me(c, user), body.get("password"))  # wie beim zweiten Faktor: nur mit Passwort
        try:
            return passkeys.register_options(c, user, request.headers.get("origin"))
        except passkeys.PasskeyError as ex:
            raise HTTPException(400, str(ex))


@app.post("/api/auth/passkeys")
def passkey_register(request: Request, body: dict = Body(...), user=Depends(require_user)):
    from . import passkeys
    with db() as c:
        try:
            pk = passkeys.register(c, user, request.headers.get("origin"), body.get("ticket"), body.get("credential"), text(body, "name", 60))
        except passkeys.PasskeyError as ex:
            err = str(ex)
        else:
            audit(c, "auth.passkey_add", user["id"], None, dict(ip=client_ip(request), name=text(body, "name", 60)))
            return dict(id=pk, passkeys=passkeys.list_for(c, user["id"]))
    raise HTTPException(400, err)


@app.delete("/api/auth/passkeys/{kid}")
def passkey_delete(kid: int, request: Request, user=Depends(require_user)):
    from . import passkeys
    with db() as c:
        r = c.execute("SELECT name FROM passkeys WHERE id=? AND user_id=?", (kid, user["id"])).fetchone()
        if not r:
            raise HTTPException(404, "Passkey nicht gefunden")
        c.execute("DELETE FROM passkeys WHERE id=?", (kid,))
        audit(c, "auth.passkey_del", user["id"], None, dict(ip=client_ip(request), name=r["name"]))
        return dict(passkeys=passkeys.list_for(c, user["id"]))


# ------------------------------------------------------------------ Zweiter Faktor und Sitzungen (eigenes Konto)
def _me(c, user):
    return c.execute("SELECT * FROM users WHERE id=?", (user["id"],)).fetchone()


def _check_pw(row, pw):
    if not security.check_pw(pw or "", row["pw_hash"]):
        raise HTTPException(400, "Das Passwort stimmt nicht")


@app.get("/api/auth/2fa")
def twofa_state(user=Depends(require_user)):
    with db() as c:
        r = _me(c, user)
        return dict(enabled=twofa.enabled(r), recovery_left=twofa.recovery_left(r))


@app.post("/api/auth/2fa/setup")
def twofa_setup(body: dict = Body(...), user=Depends(require_user)):
    with db() as c:
        r = _me(c, user)
        _check_pw(r, body.get("password"))
        if twofa.enabled(r):
            raise HTTPException(400, "Der zweite Faktor ist schon eingeschaltet")
        return twofa.start_setup(c, user["id"], user["email"])


@app.post("/api/auth/2fa/enable")
def twofa_enable(request: Request, body: dict = Body(...), user=Depends(require_user)):
    rate_limit(f"totp-setup:{user['id']}", 10)
    with db() as c:
        try:
            codes = twofa.finish_setup(c, _me(c, user), body.get("code"))
        except twofa.TwoFAError as ex:
            raise HTTPException(400, str(ex))
        audit(c, "auth.2fa_on", user["id"], None, dict(ip=client_ip(request)))
        return dict(enabled=True, recovery=codes)


@app.post("/api/auth/2fa/disable")
def twofa_disable(request: Request, body: dict = Body(...), user=Depends(require_user)):
    rate_limit(f"totp-off:{user['id']}", 10)
    err = None
    with db() as c:
        r = _me(c, user)
        _check_pw(r, body.get("password"))
        if not twofa.verify_user(c, r, body.get("code")):
            err = "Code falsch"
        else:
            twofa.disable(c, user["id"])
            audit(c, "auth.2fa_off", user["id"], None, dict(ip=client_ip(request)))
            return dict(enabled=False)
    raise HTTPException(400, err)


@app.post("/api/auth/2fa/recovery")
def twofa_recovery(body: dict = Body(...), user=Depends(require_user)):
    with db() as c:
        r = _me(c, user)
        _check_pw(r, body.get("password"))
        if not twofa.enabled(r):
            raise HTTPException(400, "Der zweite Faktor ist nicht eingeschaltet")
        return dict(recovery=twofa.regenerate_recovery(c, user["id"]))


@app.get("/api/auth/sessions")
def sessions_list(user=Depends(require_user)):
    with db() as c:
        rows = c.execute("SELECT * FROM sessions WHERE user_id=? AND expires>? ORDER BY last_seen DESC, created DESC", (user["id"], time.time())).fetchall()
    return dict(sessions=[dict(id=r["token_hash"][:16], created=r["created"], last_seen=r["last_seen"] or r["created"], ip=r["ip"],
                               user_agent=r["user_agent"], current=r["token_hash"][:16] == user["sid"]) for r in rows])


@app.delete("/api/auth/sessions/{sid}")
def sessions_delete(sid: str, user=Depends(require_user)):
    """sid = Sitzung abmelden; „others“ = alle außer der aktuellen."""
    with db() as c:
        if sid == "others":
            n = c.execute("DELETE FROM sessions WHERE user_id=? AND substr(token_hash, 1, 16)<>?", (user["id"], user["sid"])).rowcount
        else:
            if len(sid) != 16 or sid == user["sid"]:
                raise HTTPException(400, "Die aktuelle Sitzung bitte über „Abmelden“ beenden")
            n = c.execute("DELETE FROM sessions WHERE user_id=? AND substr(token_hash, 1, 16)=?", (user["id"], sid)).rowcount
        audit(c, "auth.sessions_revoked", user["id"], None, dict(count=n))
    return dict(removed=n)


@app.post("/api/auth/logout")
def logout(request: Request, response: Response):
    tok = request.cookies.get(COOKIE)
    if tok:
        with db() as c:
            c.execute("DELETE FROM sessions WHERE token_hash=?", (security.sha256(tok),))
    response.delete_cookie(COOKIE, path="/")
    return dict(ok=True)


@app.post("/api/auth/forgot")
def forgot(request: Request, body: dict = Body(...)):
    # Antwortet immer gleich, damit niemand ausprobieren kann, welche Adressen ein Konto haben.
    rate_limit(f"forgot:{client_ip(request)}", 5)
    with db() as c:
        cfg = mailer.smtp_config(c)
        enabled = mailer.enabled(c)
        u = users.by_email(c, body.get("email")) if enabled else None
        tok = users.create_reset_token(c, u["id"]) if u else None
    if u:
        base = (cfg.get("app_url") or str(request.base_url)).rstrip("/")
        link = f"{base}/#/reset/{tok}"
        lang = u["lang"] or lang_of(request)

        def _send():
            try:
                mailer.send_reset(cfg, u["email"], link, lang)
            except Exception as ex:
                print("mail: Versand der Reset-Mail fehlgeschlagen:", ex)

        threading.Thread(target=_send, daemon=True).start()
    return dict(mail_enabled=enabled)


@app.post("/api/auth/reset")
def reset(request: Request, body: dict = Body(...)):
    rate_limit(f"reset:{client_ip(request)}")
    with db() as c:
        users.reset_with_token(c, body.get("token"), body.get("password"))
    return dict(ok=True)


@app.post("/api/auth/password")
def change_password(request: Request, response: Response, body: dict = Body(...), user=Depends(require_user)):
    with db() as c:
        r = c.execute("SELECT pw_hash FROM users WHERE id=?", (user["id"],)).fetchone()
        if not security.check_pw(body.get("current") or "", r["pw_hash"]):
            raise HTTPException(400, "Das aktuelle Passwort stimmt nicht")
        users.set_password(c, user["id"], body.get("password"), actor=user["id"])
        start_session(c, response, user["id"], request)  # alle anderen Sitzungen wurden abgemeldet
    return dict(ok=True)


@app.put("/api/auth/me")
def update_me(body: dict = Body(...), user=Depends(require_user)):
    with db() as c:
        if body.get("lang") in ("de", "en"):
            c.execute("UPDATE users SET lang=? WHERE id=?", (body["lang"], user["id"]))
        if "theme" in body:
            if body["theme"] not in users.THEMES:
                raise HTTPException(400, "Unbekanntes Theme")
            c.execute("UPDATE users SET theme=? WHERE id=?", ("" if body["theme"] == "noc" else body["theme"], user["id"]))
        return dict(user=users.public(c.execute("SELECT * FROM users WHERE id=?", (user["id"],)).fetchone()))


# ------------------------------------------------------------------ Benutzerverwaltung (Admin)
def _user_list(c):
    out = []
    for r in c.execute("SELECT u.*, (SELECT COUNT(*) FROM profile_members m WHERE m.user_id=u.id) AS profiles FROM users u ORDER BY u.email"):
        out.append(dict(users.public(r), profiles=r["profiles"]))
    return out


@app.get("/api/users")
def user_list(admin=Depends(require_admin)):
    with db() as c:
        return dict(users=_user_list(c))


@app.post("/api/users")
def user_create(body: dict = Body(...), admin=Depends(require_admin)):
    pw = body.get("password") or security.generate_password()
    with db() as c:
        u = users.create(c, body.get("email"), pw, is_admin=bool(body.get("is_admin")), actor=admin["id"])
    return dict(user=u, password=None if body.get("password") else pw)


@app.put("/api/users/{uid}")
def user_update(uid: int, body: dict = Body(...), admin=Depends(require_admin)):
    pw = None
    with db() as c:
        if not c.execute("SELECT 1 FROM users WHERE id=?", (uid,)).fetchone():
            raise HTTPException(404, "Konto nicht gefunden")
        if "is_admin" in body:
            users.set_admin(c, uid, bool(body["is_admin"]), actor=admin["id"])
        if body.get("new_password"):
            pw = security.generate_password()
            users.set_password(c, uid, pw, actor=admin["id"])
        if body.get("reset_2fa") and uid != admin["id"]:  # ausgesperrt (Handy verloren): zweiten Faktor zurücksetzen
            twofa.disable(c, uid)
            c.execute("DELETE FROM sessions WHERE user_id=?", (uid,))
            audit(c, "auth.2fa_reset", admin["id"], None, dict(user=uid))
        return dict(users=_user_list(c), password=pw)


@app.delete("/api/users/{uid}")
def user_delete(uid: int, admin=Depends(require_admin)):
    if uid == admin["id"]:
        raise HTTPException(400, "Das eigene Konto kann hier nicht gelöscht werden")
    with db() as c:
        users.delete(c, uid, heir_id=admin["id"], actor=admin["id"])
        return dict(users=_user_list(c))


# ------------------------------------------------------------------ Profile (Netz / Standort)
@app.get("/api/profiles")
def profile_list(user=Depends(require_user)):
    with db() as c:
        rows = c.execute(
            """SELECT p.*, m.role AS myrole,
                      (SELECT COUNT(*) FROM profile_members x WHERE x.profile_id = p.id) AS members,
                      (SELECT GROUP_CONCAT(u.email, ', ') FROM profile_members o JOIN users u ON u.id = o.user_id
                        WHERE o.profile_id = p.id AND o.role = 'owner') AS owners
               FROM profiles p LEFT JOIN profile_members m ON m.profile_id = p.id AND m.user_id = ?
               WHERE (m.role IS NOT NULL OR ? = 1) AND (? = 0 OR p.id = ?)
               ORDER BY p.name COLLATE NOCASE""", (user["id"], 1 if user["is_admin"] else 0, *((1, user["token"]["profile_id"])
                                                    if (user.get("token") or {}).get("profile_id") else (0, 0)))).fetchall()
        return dict(profiles=[dict(profile_out(r, r["myrole"] or "owner", r["myrole"] is not None),
                                   members=r["members"], owners=r["owners"] or "") for r in rows])


@app.post("/api/profiles")
def profile_create(body: dict = Body(...), user=Depends(require_user)):
    name = text(body, "name", 120)
    if not name:
        raise HTTPException(400, "Name fehlt")
    with db() as c:
        cur = c.execute("INSERT INTO profiles(name, description, created, updated) VALUES(?,?,?,?)",
                        (name, text(body, "description", 2000), now(), now()))
        pid = cur.lastrowid
        c.execute("INSERT INTO profile_members(profile_id, user_id, role) VALUES(?,?,'owner')", (pid, user["id"]))
        audit(c, "profile.create", user["id"], pid, dict(name=name))
        touch(c, pid, user)
        p, role = profile_access(c, user, pid)
        return dict(profile=profile_out(p, role, True), members=members_of(c, pid))


@app.get("/api/profiles/{pid}")
def profile_get(pid: int, user=Depends(require_user)):
    with db() as c:
        p, role = profile_access(c, user, pid)
        member = c.execute("SELECT 1 FROM profile_members WHERE profile_id=? AND user_id=?", (pid, user["id"])).fetchone() is not None
        inbox = c.execute("SELECT COUNT(*) FROM devices WHERE profile_id=? AND status='discovered'", (pid,)).fetchone()[0]
        return dict(profile=profile_out(p, role, member), members=members_of(c, pid), inbox=inbox)


@app.get("/api/profiles/{pid}/photo")
def profile_photo_get(pid: int, user=Depends(require_user)):
    with db() as c:
        profile_access(c, user, pid)
        r = c.execute("SELECT mime, data FROM profile_photos WHERE profile_id=?", (pid,)).fetchone()
    if not r:
        raise HTTPException(404, "Kein Profilbild")
    # URL trägt den Stand (?v=…), daher darf der Browser lange zwischenspeichern
    return Response(bytes(r["data"]), media_type=r["mime"], headers={"Cache-Control": "private, max-age=2592000",
                                                                    "Content-Security-Policy": "default-src 'none'", "X-Content-Type-Options": "nosniff"})


@app.put("/api/profiles/{pid}/photo")
def profile_photo_put(pid: int, body: dict = Body(...), user=Depends(require_user)):
    """Profilbild als data:-URL (die Oberfläche schneidet quadratisch zu und verkleinert vorher). Nur JPEG/PNG/WebP."""
    import base64
    import binascii
    raw = str(body.get("data") or "")
    head, _, b64 = raw.partition(",")
    mime = head[5:].split(";")[0].strip().lower() if head.startswith("data:") and head.endswith(";base64") else ""
    if mime not in PHOTO_MAGIC:
        raise HTTPException(400, "Nur JPEG, PNG oder WebP")
    try:
        data = base64.b64decode(b64, validate=True)
    except (binascii.Error, ValueError):
        raise HTTPException(400, "Bild nicht lesbar")
    if len(data) > PHOTO_MAX:
        raise HTTPException(400, "Bild zu groß (höchstens 600 KB)")
    if not data.startswith(PHOTO_MAGIC[mime]) or (mime == "image/webp" and data[8:12] != b"WEBP"):
        raise HTTPException(400, "Bild nicht lesbar")
    with db() as c:
        profile_access(c, user, pid, "edit")
        c.execute("INSERT INTO profile_photos(profile_id, mime, data) VALUES(?,?,?) ON CONFLICT(profile_id) DO UPDATE SET mime=excluded.mime, data=excluded.data",
                  (pid, mime, data))
        stamp = str(int(time.time() * 1000))
        c.execute("UPDATE profiles SET photo=? WHERE id=?", (stamp, pid))
        audit(c, "profile.photo", user["id"], pid, dict(bytes=len(data)))
    return dict(ok=True, photo=stamp)


@app.delete("/api/profiles/{pid}/photo")
def profile_photo_delete(pid: int, user=Depends(require_user)):
    with db() as c:
        profile_access(c, user, pid, "edit")
        c.execute("DELETE FROM profile_photos WHERE profile_id=?", (pid,))
        c.execute("UPDATE profiles SET photo='' WHERE id=?", (pid,))
        audit(c, "profile.photo", user["id"], pid, dict(removed=True))
    return dict(ok=True)


@app.put("/api/profiles/{pid}")
def profile_update(pid: int, body: dict = Body(...), user=Depends(require_user)):
    with db() as c:
        p, role = profile_access(c, user, pid, "edit")
        name = text(body, "name", 120) if "name" in body else p["name"]
        if not name:
            raise HTTPException(400, "Name fehlt")
        desc = text(body, "description", 2000) if "description" in body else p["description"]
        c.execute("UPDATE profiles SET name=?, description=?, updated=? WHERE id=?", (name, desc, now(), pid))
        audit(c, "profile.update", user["id"], pid, dict(name=name))
        touch(c, pid, user)
        p, role = profile_access(c, user, pid)
        return dict(profile=profile_out(p, role, True), members=members_of(c, pid))


@app.delete("/api/profiles/{pid}")
def profile_delete(pid: int, user=Depends(require_user)):
    with db() as c:
        p, _ = profile_access(c, user, pid, "owner")
        c.execute("DELETE FROM profiles WHERE id=?", (pid,))
        audit(c, "profile.delete", user["id"], pid, dict(name=p["name"]))
        touch(c)
    return dict(ok=True)


@app.post("/api/profiles/{pid}/members")
def member_add(pid: int, body: dict = Body(...), user=Depends(require_user)):
    role = body.get("role") or "view"
    if role not in ROLES:
        raise HTTPException(400, "Unbekannte Rolle")
    with db() as c:
        profile_access(c, user, pid, "owner")
        u = users.by_email(c, body.get("email"))
        if not u:
            raise HTTPException(404, "Kein Konto mit dieser E-Mail-Adresse")
        old = c.execute("SELECT role FROM profile_members WHERE profile_id=? AND user_id=?", (pid, u["id"])).fetchone()
        c.execute("""INSERT INTO profile_members(profile_id, user_id, role) VALUES(?,?,?)
                     ON CONFLICT(profile_id, user_id) DO UPDATE SET role=excluded.role""", (pid, u["id"], role))
        if old and old["role"] == "owner" and owner_count(c, pid) == 0:
            raise HTTPException(400, "Ein Profil braucht mindestens einen Besitzer")
        audit(c, "profile.share", user["id"], pid, dict(email=u["email"], role=role))
        touch(c, pid, user)
        return dict(members=members_of(c, pid))


@app.put("/api/profiles/{pid}/members/{uid}")
def member_update(pid: int, uid: int, body: dict = Body(...), user=Depends(require_user)):
    role = body.get("role")
    if role not in ROLES:
        raise HTTPException(400, "Unbekannte Rolle")
    with db() as c:
        profile_access(c, user, pid, "owner")
        if not c.execute("UPDATE profile_members SET role=? WHERE profile_id=? AND user_id=?", (role, pid, uid)).rowcount:
            raise HTTPException(404, "Mitglied nicht gefunden")
        if owner_count(c, pid) == 0:
            raise HTTPException(400, "Ein Profil braucht mindestens einen Besitzer")
        audit(c, "profile.role", user["id"], pid, dict(user=uid, role=role))
        touch(c, pid, user)
        return dict(members=members_of(c, pid))


@app.delete("/api/profiles/{pid}/members/{uid}")
def member_remove(pid: int, uid: int, user=Depends(require_user)):
    with db() as c:
        # Besitzer dürfen Mitglieder entfernen, jedes Mitglied darf sich selbst austragen.
        profile_access(c, user, pid, "view" if uid == user["id"] else "owner")
        if not c.execute("DELETE FROM profile_members WHERE profile_id=? AND user_id=?", (pid, uid)).rowcount:
            raise HTTPException(404, "Mitglied nicht gefunden")
        if owner_count(c, pid) == 0:
            raise HTTPException(400, "Ein Profil braucht mindestens einen Besitzer")
        audit(c, "profile.unshare", user["id"], pid, dict(user=uid))
        touch(c, pid, user)
        return dict(members=members_of(c, pid))


# ------------------------------------------------------------------ Einstellungen (Admin)
SMTP_FIELDS = ("host", "port", "security", "user", "sender", "app_url")


def _settings_out(c):
    smtp = dict(mailer.smtp_config(c))
    if smtp.get("password"):
        smtp["password"] = security.MASK
    return dict(registration_open=bool(get_setting(c, "registration_open", False)), smtp=smtp)


@app.get("/api/settings")
def settings_get(admin=Depends(require_admin)):
    with db() as c:
        return _settings_out(c)


@app.put("/api/settings")
def settings_put(body: dict = Body(...), admin=Depends(require_admin)):
    with db() as c:
        if "registration_open" in body:
            set_setting(c, "registration_open", bool(body["registration_open"]))
        if isinstance(body.get("smtp"), dict):
            new, old = body["smtp"], mailer.smtp_config(c)
            smtp = {k: str(new.get(k) or "").strip() for k in SMTP_FIELDS}
            if smtp["security"] not in ("starttls", "ssl", "none"):
                smtp["security"] = "starttls"
            pw = new.get("password") or ""
            if pw == security.MASK:
                smtp["password"] = old.get("password", "")
            elif pw:
                smtp["password"] = security.encrypt(pw)
            set_setting(c, "smtp", smtp)
        audit(c, "settings.update", admin["id"], detail=sorted(k for k in body if k in ("registration_open", "smtp")))
        touch(c)
        return _settings_out(c)


# ------------------------------------------------------------------ Datenbank (Admin): Größe, Tabellen, Aufbewahrung
@app.get("/api/system/db")
def db_info(request: Request, admin=Depends(require_admin)):
    from . import dbinfo
    with db() as c:
        return dbinfo.info(c, lang_of(request))


@app.post("/api/system/db/vacuum")
def db_vacuum(admin=Depends(require_admin)):
    from . import dbinfo
    res = dbinfo.vacuum()
    with db() as c:
        audit(c, "db.vacuum", admin["id"], None, res)
    return res


# ------------------------------------------------------------------ Updates aus der Oberfläche (Admin)
@app.get("/api/update")
def update_get(admin=Depends(require_admin)):
    with db() as c:
        return dict(selfupdate.info(c), log=selfupdate.log_tail())


@app.post("/api/update/check")
def update_check(admin=Depends(require_admin)):
    with db() as c:
        selfupdate.check(c, force=True)
        return dict(selfupdate.info(c), log=selfupdate.log_tail())


@app.post("/api/update/start")
def update_start(admin=Depends(require_admin)):
    with db() as c:
        try:
            selfupdate.request(c, admin)
        except selfupdate.UpdateError as ex:
            raise HTTPException(400, str(ex))
        audit(c, "update.start", admin["id"], detail=dict(from_version=VERSION, to=(selfupdate.info(c)["check"] or {}).get("latest")))
        return dict(selfupdate.info(c), log=selfupdate.log_tail())


@app.post("/api/settings/smtp/test")
def smtp_test(request: Request, admin=Depends(require_admin)):
    with db() as c:
        cfg = mailer.smtp_config(c)
    try:
        mailer.send_test(cfg, admin["email"], admin["lang"] or lang_of(request))
    except Exception as ex:
        raise HTTPException(400, f"Versand fehlgeschlagen: {ex}")
    return dict(ok=True, to=admin["email"])


# ------------------------------------------------------------------ Fehlertexte, Oberfläche
def err_response(request, status, detail):
    if lang_of(request) == "en" and isinstance(detail, str):
        detail = msg_en.en(detail)
    return JSONResponse({"error": detail}, status_code=status)


@app.exception_handler(HTTPException)
async def http_err(request, exc):
    return err_response(request, exc.status_code, exc.detail)


@app.exception_handler(users.UserError)
async def user_err(request, exc):
    return err_response(request, exc.status, exc.msg)


@app.get("/")
def index():
    # Versionsnummer an CSS/JS hängen: nach einem Update lädt der Browser die neuen Dateien statt der zwischengespeicherten.
    html = (BASE / "static" / "index.html").read_text(encoding="utf-8")
    html = re.sub(r'"/([\w.-]+\.(?:js|css))"', lambda m: f'"/{m.group(1)}?v={VERSION}"', html)
    return Response(html, media_type="text/html; charset=utf-8", headers={"Cache-Control": "no-cache"})


routes_backup.start_auto_backup()


class NoCacheStatic(StaticFiles):
    """Statische Dateien: Browser muss vor Verwendung nachfragen (ETag), sonst zeigt er nach Updates alte Dateien."""

    async def get_response(self, path, scope):
        resp = await super().get_response(path, scope)
        resp.headers["Cache-Control"] = "no-cache"
        return resp


app.mount("/", NoCacheStatic(directory=BASE / "static"), name="static")
