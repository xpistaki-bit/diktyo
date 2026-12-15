"""Profilbild: Hochladen als data:-URL (nur JPEG/PNG/WebP, Signatur geprüft, Größe begrenzt), Abruf mit Cache-Stand,
Rechte (nur Bearbeiter), Entfernen, Stand in der Profilliste."""
import base64

from fastapi.testclient import TestClient

from app import main, users
from app.db import db
from tests.test_m6 import H, login

PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64
WEBP = b"RIFF\x10\x00\x00\x00WEBPVP8 " + b"\x00" * 32


def url(mime, data):
    return f"data:{mime};base64," + base64.b64encode(data).decode()


def test_profile_photo():
    cl = login("photo@x.de")
    pid = cl.post("/api/profiles", json={"name": "Ferienhaus"}, headers=H).json()["profile"]["id"]
    P = f"/api/profiles/{pid}/photo"
    assert cl.get(P).status_code == 404
    # nicht erlaubt: SVG (könnte Skript enthalten), falsche Signatur, zu groß, kaputtes Base64
    assert cl.put(P, json={"data": url("image/svg+xml", b"<svg onload=alert(1)>")}, headers=H).status_code == 400
    assert cl.put(P, json={"data": url("image/png", b"GIF89a" + b"\x00" * 20)}, headers=H).status_code == 400
    assert cl.put(P, json={"data": url("image/png", PNG + b"\x00" * 700_000)}, headers=H).status_code == 400
    assert cl.put(P, json={"data": "data:image/png;base64,***"}, headers=H).status_code == 400
    r = cl.put(P, json={"data": url("image/png", PNG)}, headers=H)
    assert r.status_code == 200 and r.json()["photo"]
    g = cl.get(P)
    assert g.status_code == 200 and g.content == PNG and g.headers["content-type"] == "image/png" and "max-age" in g.headers["cache-control"]
    prof = next(p for p in cl.get("/api/profiles").json()["profiles"] if p["id"] == pid)
    assert prof["photo"] == r.json()["photo"]
    # ersetzen durch WebP
    assert cl.put(P, json={"data": url("image/webp", WEBP)}, headers=H).status_code == 200
    assert cl.get(P).headers["content-type"] == "image/webp"
    # andere Konten ohne Zugriff sehen das Bild nicht
    with db() as c:
        if not users.by_email(c, "photo2@x.de"):
            users.create(c, "photo2@x.de", "passwort123", is_admin=False)
    other = TestClient(main.app)
    other.post("/api/auth/login", json={"email": "photo2@x.de", "password": "passwort123"}, headers=H)
    assert other.get(P).status_code in (403, 404)
    assert other.put(P, json={"data": url("image/png", PNG)}, headers=H).status_code in (403, 404)
    # entfernen
    assert cl.delete(P, headers=H).status_code == 200
    assert cl.get(P).status_code == 404
    assert next(p for p in cl.get("/api/profiles").json()["profiles"] if p["id"] == pid)["photo"] == ""
