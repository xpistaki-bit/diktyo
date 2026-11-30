"""Sicherheits-Check: Prüfungen (Portfreigaben, Dienste, Firmware, Netztrennung, Gastnetz, unbekannte Geräte, Zugänge), Punktzahl
mit Deckel je Prüfung, Quittieren, Verlauf, PDF, Meldung neuer Befunde, Übersicht, MCP, Rechte."""
import datetime as dt
import json

from fastapi.testclient import TestClient

from app import main, seccheck, users
from app.db import db, set_setting
from app.drivers import asuswrt
from app.drivers.controller import forward
from tests.test_m6 import H, login


def _data(did, **kw):
    with db() as c:
        r = c.execute("SELECT data FROM devices WHERE id=?", (did,)).fetchone()
        d = json.loads(r["data"] or "{}")
        d.update(kw)
        c.execute("UPDATE devices SET data=? WHERE id=?", (json.dumps(d), did))


def _integration(pid, driver, name, result):
    with db() as c:
        return c.execute("INSERT INTO integrations(profile_id, driver, name, host, options, state, created) VALUES(?,?,?,?,?,?,?)",
                         (pid, driver, name, "192.0.2.1", "{}", json.dumps({"result": result}), "2026-11-01T00:00:00+01:00")).lastrowid


def test_asus_guest_lanaccess():
    g, sdn = asuswrt.guests({"wl0.1_ssid": "Gast", "wl0.1_bss_enabled": "1", "wl0.1_lanaccess": "on",
                             "wl1.1_ssid": "Gast5", "wl1.1_bss_enabled": "1", "wl1.1_lanaccess": "off"})
    assert [(x["ssid"], x["lanaccess"]) for x in g] == [("Gast", True), ("Gast5", False)] and not sdn


def test_security_checks_score_ack_history_pdf():
    cl = login("sec@x.de")
    with db() as c:
        set_setting(c, "registration_open", False)
    pid = cl.post("/api/profiles", json={"name": "Sicherheit"}, headers=H).json()["profile"]["id"]
    P = f"/api/profiles/{pid}"
    cl.post(f"{P}/subnets", json={"cidr": "192.0.2.0/24", "name": "Heimnetz"}, headers=H)
    mk = lambda name, typ, ip, **kw: cl.post(f"{P}/devices", json=dict(name=name, type=typ, ips=[{"address": ip}], **kw), headers=H).json()["id"]  # noqa: E731
    cam = mk("Kamera Hof", "camera", "192.0.2.30")
    plug = mk("Steckdose", "plug", "192.0.2.31")
    nas = mk("NAS", "nas", "192.0.2.40")
    mk("Laptop", "laptop", "192.0.2.41")
    fb = mk("FRITZ!Box", "router", "192.0.2.1")
    odd = mk("Kiste", "other", "192.0.2.50")

    # ohne Daten: Portfreigaben/Firmware nicht prüfbar, kein Abzug
    r = cl.get(f"{P}/security").json()
    chk = {x["id"]: x for x in r["checks"]}
    assert chk["forwards"]["status"] == "skipped" and chk["firmware"]["status"] == "skipped" and chk["services"]["status"] == "skipped"
    assert chk["guest"]["status"] == "skipped" and "ASUS" in chk["guest"]["reason"]["de"]
    vlan = next(f for f in r["findings"] if f["check"] == "vlan")
    assert vlan["sev"] == "high" and "Kameras" in vlan["title"]["de"] and {d["name"] for d in vlan["devices"]} == {"Kamera Hof", "Steckdose"}
    assert any(f["key"] == "unknown:untyped" and f["devices"][0]["id"] == odd for f in r["findings"])
    assert len(r["history"]) == 1 and r["history"][0]["score"] == r["score"]

    # Daten aus Scan und Integrationen
    _data(plug, seen={"ports": [23, 80, 445]})
    _data(nas, seen={"ports": [445, 5000]}, services_scan={"ports": [21, 445]})
    _data(fb, firmware={"installed": "8.20", "latest": "8.25", "update": True})
    _integration(pid, "fritzbox", "FRITZ!Box", {"forwards": [forward("", "TCP", 22, "192.0.2.40", 22, "SSH NAS"),
                                                           forward("upnp", "UDP", 3074, "192.0.2.41", 3074, "Xbox", lease=3600),
                                                           forward("", "TCP", 443, "192.0.2.40", 443, "Web")]})
    _integration(pid, "asuswrt", "ASUS", {"guest": [dict(unit=0, idx=1, band="2,4 GHz", ssid="Gast", enabled=True, lanaccess=True)]})
    with db() as c:
        c.execute("INSERT INTO devices(profile_id, name, type, status, created, updated) VALUES(?,?,?,?,?,?)",
                  (pid, "unbekannt", "other", "discovered", (dt.datetime.now().astimezone() - dt.timedelta(days=10)).isoformat(), "x"))
        set_setting(c, "registration_open", True)
    r = cl.get(f"{P}/security").json()
    keys = {f["key"]: f for f in r["findings"]}
    assert keys[f"services:{plug}:23"]["sev"] == "high" and keys[f"services:{plug}:445"]["sev"] == "medium"
    assert f"services:{nas}:445" not in keys and keys[f"services:{nas}:21"]["sev"] == "medium"  # SMB auf dem NAS ist normal, FTP nicht
    assert keys[f"firmware:{fb}"]["title"]["de"] == "Firmware-Update für FRITZ!Box (8.20 → 8.25)"
    ssh = next(f for f in r["findings"] if f["check"] == "forwards" and f["sev"] == "high")
    assert "SSH (Port 22)" in ssh["title"]["de"] and ssh["devices"][0]["name"] == "NAS"
    assert "forwards:upnp" in keys and keys["forwards:upnp"]["sev"] == "low"
    assert not any("443" in f["title"]["de"] for f in r["findings"] if f["check"] == "forwards")
    assert any(f["check"] == "guest" and f["sev"] == "high" for f in r["findings"])
    assert keys["unknown:inbox"]["sev"] == "low" and keys["accounts:registration"]["sev"] == "medium" and "accounts:2fa" in keys
    chk = {x["id"]: x for x in r["checks"]}
    assert all(x["deduction"] <= seccheck.CAP for x in r["checks"]) and chk["services"]["deduction"] == 15 + 7 + 7
    assert r["score"] == 100 - sum(x["deduction"] for x in r["checks"]) and r["counts"]["high"] >= 4
    assert r["findings"][0]["sev"] == "high"  # hohe zuerst
    assert r["grade"]["de"] in ("schwach", "mittel")

    # Quittieren: zählt nicht mehr, steht unter „quittiert“, lässt sich zurücknehmen
    before = r["score"]
    r = cl.post(f"{P}/security/ack", json={"key": ssh["key"], "note": "nur mit Schlüssel"}, headers=H).json()
    assert r["score"] > before and ssh["key"] not in {f["key"] for f in r["findings"]}
    assert r["accepted"][0]["ack"]["note"] == "nur mit Schlüssel"
    assert cl.post(f"{P}/security/ack", json={"key": "gibt:es:nicht"}, headers=H).status_code == 400
    r = cl.post(f"{P}/security/unack", json={"key": ssh["key"]}, headers=H).json()
    assert r["score"] == before and not r["accepted"]

    # Verlauf: eine Zeile je Tag
    assert len(cl.get(f"{P}/security").json()["history"]) == 1
    # Übersicht und Kennzahlen
    d = cl.get(f"{P}/dashboard").json()["counts"]["security"]
    assert d["score"] == before and d["high"] >= 4
    assert cl.get(f"{P}/stats").json()["security_score"] == before

    # PDF (DE/EN)
    pdf = cl.get(f"{P}/security.pdf?lang=de")
    assert pdf.status_code == 200 and pdf.content[:4] == b"%PDF" and "sicherheit" in pdf.headers["content-disposition"]
    assert "security" in cl.get(f"{P}/security.pdf?lang=en").headers["content-disposition"]

    # Lesen-Recht: sehen ja, quittieren nein
    with db() as c:
        if not users.by_email(c, "sec-view@x.de"):
            users.create(c, "sec-view@x.de", "passwort123", is_admin=False)
    cl.post(f"{P}/members", json=dict(email="sec-view@x.de", role="view"), headers=H)
    ro = TestClient(main.app)
    ro.post("/api/auth/login", json={"email": "sec-view@x.de", "password": "passwort123"}, headers=H)
    assert ro.get(f"{P}/security").status_code == 200
    assert ro.post(f"{P}/security/ack", json={"key": ssh["key"]}, headers=H).status_code == 403

    # MCP-Werkzeug
    tok = cl.post("/api/tokens", json={"name": "sec", "scope": "read"}, headers=H).json()["token"]
    m = TestClient(main.app)
    m.headers["Authorization"] = f"Bearer {tok}"
    out = m.post("/mcp", json={"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "security_check", "arguments": {"profile_id": pid}}}).json()
    sc = json.loads(out["result"]["content"][0]["text"])
    assert sc["score"] == before and any("SSH" in f["title"] for f in sc["findings"])
    with db() as c:
        set_setting(c, "registration_open", False)


def test_security_notify_new_findings():
    cl = login("secnote@x.de")
    pid = cl.post("/api/profiles", json={"name": "Meldungen"}, headers=H).json()["profile"]["id"]
    P = f"/api/profiles/{pid}"
    did = cl.post(f"{P}/devices", json={"name": "Altgerät", "type": "iot", "ips": [{"address": "192.0.2.60"}]}, headers=H).json()["id"]

    def events():
        with db() as c:
            return [json.loads(r["data"]) for r in c.execute("SELECT data FROM events WHERE profile_id=? AND kind='security_finding'", (pid,))]
    _data(did, seen={"ports": [23]})
    seccheck.run_all(lambda *a: None)
    assert events() == []  # erster Lauf: Bestand, keine Meldung
    _data(did, seen={"ports": [23, 2375]})
    seccheck.run_all(lambda *a: None)
    ev = events()
    assert len(ev) == 1 and "Docker" in ev[0]["title_de"] and ev[0]["sev"] == "high"
    seccheck.run_all(lambda *a: None)
    assert len(events()) == 1  # nur einmal
    from app import notify
    assert notify.line("security_finding", ev[0], "en").startswith("Security check: Docker API")
    with db() as c:
        assert c.execute("SELECT COUNT(*) FROM security_scores WHERE profile_id=?", (pid,)).fetchone()[0] == 1
