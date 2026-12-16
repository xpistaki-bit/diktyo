"""Hilfe-Suche: Der Index (app/static/helpindex.json) passt zur Anleitung, jede Integration hat ihren Abschnitt, Anker wie bei GitHub."""
import importlib.util
import json
import pathlib

ROOT = pathlib.Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("bhi", ROOT / "tools/docs/build-help-index.py")
bhi = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bhi)


def test_index_is_current():
    cur = (ROOT / "app/static/helpindex.json").read_text(encoding="utf-8")
    assert cur == bhi.render(), "Index veraltet: .venv/bin/python tools/docs/build-help-index.py ausführen"


def test_index_content():
    d = json.loads((ROOT / "app/static/helpindex.json").read_text(encoding="utf-8"))
    from app.drivers import DRIVERS
    assert {x["key"] for x in d["drivers"]} == set(DRIVERS)
    assert all(x["de"] for x in d["drivers"]), [x["key"] for x in d["drivers"] if not x["de"]]
    nt = next(x for x in d["drivers"] if x["key"] == "ntopng")
    assert nt["de"] == "ntopng-verkehr-je-gerät-alarme" and nt["en"] == "ntopng"
    sec = {(s["doc"], s["anchor"]): s for s in d["sections"]}
    assert sec[("de", nt["de"])]["route"] == "add:ntopng" and "Token" in sec[("de", nt["de"])]["text"]
    assert sec[("de", "sicherheits-check")]["route"] == "tab:sicherheit"
    assert all(s["route"].split(":")[0] in ("", "tab", "page", "add") for s in d["sections"])


def test_github_slugs():
    seen = {}
    assert bhi.slug("ntopng (Verkehr je Gerät, Alarme)", seen) == "ntopng-verkehr-je-gerät-alarme"
    assert bhi.slug("4. Integrationen", seen) == "4-integrationen"
    assert bhi.slug("Docker", seen) == "docker" and bhi.slug("Docker", seen) == "docker-1"
    assert bhi.slug("Pi-hole / AdGuard Home", seen) == "pi-hole--adguard-home"
