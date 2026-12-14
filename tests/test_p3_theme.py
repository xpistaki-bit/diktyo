"""Darstellung (Theme) je Benutzer: speichern, zurück auf Standard, unbekannte Namen ablehnen; Skript und Farben liegen aus."""
import pathlib

from tests.test_m6 import H, login

STATIC = pathlib.Path(__file__).resolve().parent.parent / "app" / "static"


def test_theme_per_user():
    cl = login()
    assert cl.get("/api/state").json()["user"]["theme"] == ""
    r = cl.put("/api/auth/me", json={"theme": "graphit"}, headers=H)
    assert r.status_code == 200 and r.json()["user"]["theme"] == "graphit"
    assert cl.get("/api/state").json()["user"]["theme"] == "graphit"
    r = cl.put("/api/auth/me", json={"theme": "neon"}, headers={**H, "X-Lang": "en"})
    assert r.status_code == 400 and r.json()["error"] == "Unknown theme"
    assert cl.put("/api/auth/me", json={"theme": "hud"}, headers=H).json()["user"]["theme"] == "hud"
    assert cl.put("/api/auth/me", json={"theme": "noc"}, headers=H).json()["user"]["theme"] == ""  # leer = Standard (NOC)
    # Sprache allein ändert das Theme nicht
    cl.put("/api/auth/me", json={"theme": "graphit"}, headers=H)
    assert cl.put("/api/auth/me", json={"lang": "en"}, headers=H).json()["user"]["theme"] == "graphit"
    assert cl.put("/api/auth/me", json={"theme": "graphit"}, headers=H).json()["user"]["theme"] == "graphit"


def test_theme_assets():
    html = (STATIC / "index.html").read_text(encoding="utf-8")
    assert html.index("/theme.js") < html.index("<body>")  # vor dem ersten Zeichnen
    css = (STATIC / "style.css").read_text(encoding="utf-8")
    assert ':root[data-theme="graphit"]' in css and ':root[data-theme="noc"]' in css
    # NOC: Statusfarben nur für Zustände, Datenreihen blau/violett
    noc = css[css.index(':root[data-theme="noc"]'):]
    noc = noc[:noc.index("}")]
    assert "--ok:#10B981" in noc and "--warn:#F59E0B" in noc and "--err:#EF4444" in noc and "--c1:#38BDF8" in noc and "--c2:#A78BFA" in noc
    from app.users import THEMES
    js = (STATIC / "theme.js").read_text(encoding="utf-8")
    assert all(f"id: '{t}'" in js for t in THEMES)
