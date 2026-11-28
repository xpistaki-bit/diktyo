"""REST-API mit Tokens: anlegen (einmal angezeigt), lesen/schreiben, nur ein Profil, gesperrte Bereiche, Ablauf, Widerruf,
Rollen des Kontos gelten weiter, CSRF-Header nicht nötig, Token hat Vorrang vor der Sitzung."""
import time

from fastapi.testclient import TestClient

from app import main, users
from app.db import db
from tests.test_m6 import H, login


def api(tok):
    """Client ohne Sitzung, nur mit Token (wie ein Skript)."""
    cl = TestClient(main.app)
    cl.headers["Authorization"] = f"Bearer {tok}"
    return cl


def test_tokens_read_write_and_limits():
    cl = login("tok@x.de")
    p1 = cl.post("/api/profiles", json={"name": "Token A"}, headers=H).json()["profile"]["id"]
    p2 = cl.post("/api/profiles", json={"name": "Token B"}, headers=H).json()["profile"]["id"]
    r = cl.post("/api/tokens", json={"name": "Home Assistant", "scope": "read"}, headers=H).json()
    ro = r["token"]
    assert ro.startswith("dk_") and len(ro) > 40
    t = r["tokens"][0]
    assert t["name"] == "Home Assistant" and t["scope"] == "read" and ro.startswith(t["prefix"]) and "token" not in t and "token_hash" not in t
    with db() as c:  # nur der Hash liegt in der Datenbank
        assert c.execute("SELECT COUNT(*) FROM api_tokens WHERE token_hash=?", (ro,)).fetchone()[0] == 0

    # lesen ja, schreiben nein
    a = api(ro)
    names = [p["name"] for p in a.get("/api/profiles").json()["profiles"]]
    assert "Token A" in names and "Token B" in names
    assert a.get(f"/api/profiles/{p1}/devices").status_code == 200
    me = a.get("/api/state").json()["user"]
    assert me["email"] == "tok@x.de" and me["token"]["scope"] == "read"
    res = a.post(f"/api/profiles/{p1}/devices", json={"name": "x"})
    assert res.status_code == 403 and res.json()["error"] == "Dieses API-Token darf nur lesen"
    assert a.post(f"/api/profiles/{p1}/devices", json={"name": "x"}, headers={"X-Lang": "en"}).json()["error"] == "This API token is read-only"

    # schreiben: ohne X-Requested-With (kein Browser), Rechte wie das Konto
    rw = cl.post("/api/tokens", json={"name": "Skript", "scope": "write", "profile_id": p1, "days": 30}, headers=H).json()["token"]
    w = api(rw)
    d = w.post(f"/api/profiles/{p1}/devices", json={"name": "Per API", "type": "server"})
    assert d.status_code == 200 and d.json()["name"] == "Per API"
    assert w.put(f"/api/profiles/{p1}/devices/{d.json()['id']}", json={"name": "Per API 2", "type": "server"}).status_code == 200
    # nur Profil A
    assert [p["id"] for p in w.get("/api/profiles").json()["profiles"]] == [p1]
    res = w.get(f"/api/profiles/{p2}/devices")
    assert res.status_code == 403 and "anderes Profil" in res.json()["error"]
    assert w.post("/api/profiles", json={"name": "neu"}).status_code == 403

    # gesperrte Bereiche – auch mit Schreib-Token
    rw_all = cl.post("/api/tokens", json={"name": "alles", "scope": "write"}, headers=H).json()["token"]
    x = api(rw_all)
    for method, path in [("GET", "/api/tokens"), ("POST", "/api/tokens"), ("POST", "/api/auth/password"), ("GET", "/api/auth/sessions"),
                         ("GET", "/api/users"), ("GET", "/api/backup"), ("GET", "/api/settings"), ("POST", "/api/update/start"),
                         ("DELETE", f"/api/profiles/{p2}"), ("POST", f"/api/profiles/{p2}/members"), ("POST", f"/api/profiles/{p2}/prometheus/token"),
                         ("POST", "/api/catalog")]:
        res = x.request(method, path, json={})
        assert res.status_code == 403, (method, path, res.status_code)
        assert "Browser" in res.json()["error"]
    assert x.get(f"/api/profiles/{p2}").status_code == 200 and x.put(f"/api/profiles/{p2}", json={"name": "Token B2"}).status_code == 200

    # zuletzt benutzt
    toks = {t["name"]: t for t in cl.get("/api/tokens").json()["tokens"]}
    assert toks["Skript"]["last_used"] and toks["Skript"]["profile"] == "Token A" and toks["Skript"]["expires"] > time.time() + 29 * 86400
    assert toks["Home Assistant"]["expires"] is None

    # falsches, abgelaufenes, widerrufenes Token
    assert api("dk_falsch").get("/api/profiles").status_code == 401
    assert api("irgendwas").get("/api/profiles").json()["error"] == "API-Token ungültig oder abgelaufen"
    with db() as c:
        c.execute("UPDATE api_tokens SET expires=? WHERE id=?", (time.time() - 1, toks["Skript"]["id"]))
    assert w.get(f"/api/profiles/{p1}/devices").status_code == 401
    assert next(t for t in cl.get("/api/tokens").json()["tokens"] if t["name"] == "Skript")["expired"]
    assert cl.delete(f"/api/tokens/{toks['Home Assistant']['id']}", headers=H).status_code == 200
    assert a.get("/api/profiles").status_code == 401
    assert cl.delete(f"/api/tokens/{toks['Home Assistant']['id']}", headers=H).status_code == 404

    # Token hat Vorrang: falsches Token + gültige Sitzung = abgelehnt
    assert cl.get("/api/profiles", headers={"Authorization": "Bearer dk_falsch"}).status_code == 401

    # Eingaben prüfen
    assert cl.post("/api/tokens", json={"name": "", "scope": "read"}, headers=H).status_code == 400
    assert cl.post("/api/tokens", json={"name": "x", "scope": "admin"}, headers=H).status_code == 400
    assert cl.post("/api/tokens", json={"name": "x", "days": 7}, headers=H).status_code == 400
    assert cl.post("/api/tokens", json={"name": "x", "profile_id": 999999}, headers=H).status_code == 404
    assert cl.post("/api/tokens", json={"name": "x"}).status_code == 403  # Browser-Aufruf ohne CSRF-Header


def test_token_respects_role_and_account_deletion():
    admin = login("tokadmin@x.de")
    pid = admin.post("/api/profiles", json={"name": "Geteilt"}, headers=H).json()["profile"]["id"]
    with db() as c:
        if not users.by_email(c, "tokview@x.de"):
            users.create(c, "tokview@x.de", "passwort123", is_admin=False)
    admin.post(f"/api/profiles/{pid}/members", json=dict(email="tokview@x.de", role="view"), headers=H)
    v = TestClient(main.app)
    v.post("/api/auth/login", json={"email": "tokview@x.de", "password": "passwort123"}, headers=H)
    tok = v.post("/api/tokens", json={"name": "zu viel", "scope": "write"}, headers=H).json()["token"]
    a = api(tok)
    assert a.get(f"/api/profiles/{pid}/devices").status_code == 200
    assert a.post(f"/api/profiles/{pid}/devices", json={"name": "x"}).status_code == 403  # Rolle „lesen“ im Profil
    # Token eines anderen Kontos kann man nicht löschen
    tid = v.get("/api/tokens").json()["tokens"][0]["id"]
    assert admin.delete(f"/api/tokens/{tid}", headers=H).status_code == 404
    # Konto gelöscht -> Token ungültig
    uid = v.get("/api/state").json()["user"]["id"]
    admin.delete(f"/api/users/{uid}", headers=H)
    assert a.get(f"/api/profiles/{pid}/devices").status_code == 401
    with db() as c:
        assert c.execute("SELECT COUNT(*) FROM api_tokens WHERE user_id=?", (uid,)).fetchone()[0] == 0


def test_openapi_docs_and_stats():
    cl = login("tokstats@x.de")
    pid = cl.post("/api/profiles", json={"name": "Statistik"}, headers=H).json()["profile"]["id"]
    cl.post(f"/api/profiles/{pid}/devices", json={"name": "Router", "type": "router"}, headers=H)
    plain = TestClient(main.app)
    assert plain.get("/api/docs").status_code == 200 and "swagger" in plain.get("/api/docs").text.lower()
    spec = plain.get("/openapi.json").json()
    assert spec["components"]["securitySchemes"]["token"]["scheme"] == "bearer" and spec["security"] == [{"token": []}]
    assert f"/api/profiles/{{pid}}/stats" in spec["paths"]
    tok = cl.post("/api/tokens", json={"name": "homepage", "scope": "read", "profile_id": pid}, headers=H).json()["token"]
    st = api(tok).get(f"/api/profiles/{pid}/stats").json()
    assert st["profile"] == "Statistik" and st["devices"] == 1 and set(st) >= {"online", "offline", "inbox", "firmware_updates",
                                                                                 "port_forwards_new", "integrations_failing", "version"}
    assert plain.get(f"/api/profiles/{pid}/stats").status_code == 401
