"""Regeln für neue Geräte: Bedingungen (Hersteller, Name, MAC-Präfix, Netz, Art, System, zufällige MAC), erste passende Regel
gilt, Wirkungen (Art, Standort, Tags, Gruppe, übernehmen/ignorieren, Wachliste), Quarantäne nie/immer, Vorschau,
nachträglich auf den Posteingang anwenden, Reihenfolge, Eingabeprüfung."""
import json

from app import actions, devrules, quarantine
from app.db import db, now
from app.drivers import fritzbox
from app.scan import ident, oui, runner
from tests.test_m2 import host
from tests.test_m6 import H, login
from tests.test_p2_actions import _setup


def _merge(pid, hosts):
    with db() as c:
        rules, index = ident.load_rules(c), ident.catalog_index(c)
        for h in hosts:
            h["ident"] = ident.identify(rules, index, h)
        jid = c.execute("INSERT INTO jobs(profile_id, kind, status, created) VALUES(?, 'scan', 'done', ?)", (pid, now())).lastrowid
        runner.merge(c, pid, jid, hosts)


def _dev(cl, P, mac):
    return next(d for d in cl.get(f"{P}/devices").json()["devices"] if d["mac"] == mac)


def test_device_rules(monkeypatch):
    monkeypatch.setattr(actions, "_own_addresses", lambda: (set(), set()))
    calls = []
    monkeypatch.setattr(fritzbox, "action", lambda conf, state, kind, params: calls.append(dict(params)) or "ok")
    cl = login()
    pid, P, d = _setup(cl, "Geräte-Regeln")
    keller = next(x["id"] for x in cl.post(f"{P}/locations", json={"name": "Keller"}, headers=H).json()["locations"] if x["name"] == "Keller")
    gid = cl.post(f"{P}/topology/groups", json={"name": "IoT", "members": []}, headers=H).json()["groups"][0]["id"]
    R = f"{P}/devrules"
    # Eingabeprüfung
    assert cl.post(R, json={"cond": {}, "act": {"type": "iot"}}, headers=H).status_code == 400
    assert cl.post(R, json={"cond": {"vendor": "x"}, "act": {}}, headers=H).status_code == 400
    assert cl.post(R, json={"cond": {"mac": "ZZ:1"}, "act": {"type": "iot"}}, headers=H).status_code == 400
    assert cl.post(R, json={"cond": {"cidr": "300.1.1.0/24"}, "act": {"type": "iot"}}, headers=H).status_code == 400
    assert cl.post(R, json={"cond": {"vendor": "x"}, "act": {"location_id": 999999}}, headers=H).status_code == 400
    # 1) Smart-Home: Hersteller oder MAC-Präfix -> IoT, Keller, Tag, Gruppe, nie Quarantäne
    r = cl.post(R, json={"name": "Smart-Home", "cond": {"vendor": "Espressif|Shelly"},
                         "act": {"type": "iot", "location_id": keller, "tags": "IoT, Funk", "group_id": gid, "quarantine": "never"}}, headers=H).json()
    # 2) Gastnetz: IP-Bereich -> ignorieren (ohne Meldung)
    cl.post(R, json={"cond": {"cidr": "192.168.179.0/24"}, "act": {"status": "ignored"}}, headers=H)
    # 3) Kameras per Name -> übernehmen + Wachliste
    cl.post(R, json={"cond": {"hostname": "cam|kamera"}, "act": {"type": "camera", "status": "confirmed", "watch": True}}, headers=H)
    # 4) zufällige MAC -> immer Quarantäne (auch wenn zufällige MACs sonst ausgenommen sind)
    cl.post(R, json={"cond": {"random": "yes"}, "act": {"quarantine": "always", "tags": ["Privat-MAC"]}}, headers=H)
    lst = cl.get(R).json()["rules"]
    assert [x["position"] for x in lst] == [1, 2, 3, 4] and lst[0]["name"] == "Smart-Home" and lst[0]["location"] == "Keller" and lst[0]["group"] == "IoT"
    assert lst[1]["name"] == "192.168.179.0/24"  # Name aus der Bedingung

    # Vorschau
    assert cl.post(f"{R}/preview", json={"cond": {"vendor": "nichts"}}, headers=H).json() == {"devices": []}
    assert cl.post(f"{R}/preview", json={"cond": {}}, headers=H).json()["error"]

    # Quarantäne an; zufällige MACs eigentlich ausgenommen
    cl.put(f"{P}/quarantine", json={"enabled": True, "random": False}, headers=H)
    monkeypatch.setattr(oui, "vendor", lambda mac: {"24:0A:C4": "Espressif Inc."}.get(mac[:8], ""))
    _merge(pid, [host(ip="192.168.178.80", mac="24:0A:C4:00:00:01", vendor="Espressif Inc.", hostname="esp-steckdose"),
                 host(ip="192.168.179.20", mac="02:11:22:33:44:55", hostname="gast-handy"),
                 host(ip="192.168.178.81", mac="00:11:22:00:00:81", hostname="kamera-hof"),
                 host(ip="192.168.178.82", mac="00:11:22:00:00:82", hostname="laptop"),
                 host(ip="192.168.178.83", mac="02:AA:BB:CC:DD:83", random=True, hostname="iphone")])
    esp, gast, cam, lap, iph = (_dev(cl, P, m) for m in ("24:0A:C4:00:00:01", "02:11:22:33:44:55", "00:11:22:00:00:81", "00:11:22:00:00:82", "02:AA:BB:CC:DD:83"))
    assert esp["type"] == "iot" and esp["location_id"] == keller and esp["tags"] == ["IoT", "Funk"] and esp["status"] == "discovered"
    assert gast["status"] == "ignored" and cam["status"] == "confirmed" and cam["type"] == "camera"
    assert lap["status"] == "discovered" and lap["tags"] == []  # keine Regel trifft
    assert iph["tags"] == ["Privat-MAC"]
    with db() as c:
        assert c.execute("SELECT group_id FROM topo_group_members WHERE device_id=?", (esp["id"],)).fetchone()["group_id"] == gid
        assert c.execute("SELECT 1 FROM watch WHERE device_id=?", (cam["id"],)).fetchone()
        news = [json.loads(x["data"]) for x in c.execute("SELECT data FROM events WHERE profile_id=? AND kind='new_device'", (pid,))]
        hits = {x["id"]: x["hits"] for x in c.execute("SELECT id, hits FROM device_rules WHERE profile_id=?", (pid,))}
    assert "02:11:22:33:44:55" not in {e["mac"] for e in news}  # ignoriert: keine Meldung
    assert next(e for e in news if e["mac"] == "24:0A:C4:00:00:01")["rule"] == "Smart-Home"
    assert hits[r["id"]] == 1
    # Quarantäne: ESP nie, Laptop ja, iPhone trotz zufälliger MAC ja (Regel „immer“), Kamera übernommen -> nein
    quarantine.process(pid, lambda *a: None)
    blocked = {c_["ip"] for c_ in calls if c_["block"]}
    assert blocked == {"192.168.178.82", "192.168.178.83"}

    # Reihenfolge: erste passende Regel gilt
    cl.post(R, json={"name": "Alles mit cam", "cond": {"hostname": "cam"}, "act": {"tags": "zuerst"}}, headers=H)
    new = cl.get(R).json()["rules"][-1]
    for _ in range(4):
        cl.post(f"{R}/{new['id']}/move", json={"direction": "up"}, headers=H)
    assert cl.get(R).json()["rules"][0]["id"] == new["id"]
    _merge(pid, [host(ip="192.168.178.90", mac="00:11:22:00:00:90", hostname="cam-garage")])
    g = _dev(cl, P, "00:11:22:00:00:90")
    assert g["tags"] == ["zuerst"] and g["status"] == "discovered"
    # Regel pausiert -> greift nicht
    cl.put(f"{R}/{new['id']}", json={"name": "Alles mit cam", "cond": {"hostname": "cam"}, "act": {"tags": "zuerst"}, "enabled": False}, headers=H)
    # nachträglich auf den Posteingang anwenden: Laptop bekommt per neuer Regel einen Standort
    cl.post(R, json={"cond": {"hostname": "laptop"}, "act": {"location_id": keller}}, headers=H)
    assert cl.post(f"{R}/preview", json={"cond": {"hostname": "laptop"}}, headers=H).json()["devices"] == [lap["name"]]
    res = cl.post(f"{R}/apply", headers=H).json()
    assert res["applied"] >= 1 and _dev(cl, P, "00:11:22:00:00:82")["location_id"] == keller
    assert cl.post(f"{R}/apply", headers=H).json()["applied"] == 0  # schon eingeordnet
    # löschen
    assert len(cl.delete(f"{R}/{new['id']}", headers=H).json()["rules"]) == 5
    with db() as c:
        assert devrules.export_rows(c)["device_rules"]
