"""Link Aggregation: mehrere Leitungen einer Verbindung (LACP/statisch) speichern, prüfen, beibehalten und auflösen;
Portbelegung, Topologie (auch umgedreht am Gateway), Export, Abschaltsperre, Sicherung, ASUS-Status."""
import json

from app import actions, backup, export, integrations, inventory, topology
from app.db import db, now
from tests.test_m6 import H, login


def _setup(name):
    cl = login("lag@x.de")
    pid = cl.post("/api/profiles", json={"name": name}, headers=H).json()["profile"]["id"]
    P = f"/api/profiles/{pid}"
    mk = lambda **kw: cl.post(f"{P}/devices", json={"status": "confirmed", **kw}, headers=H).json()["id"]  # noqa: E731
    asus = mk(name="ASUS", type="router", ports=[{"count": 4, "kind": "rj45", "speed": "1G", "label": "LAN"}])
    sw = mk(name="Switch", type="switch", ports=[{"count": 8, "kind": "rj45", "speed": "1G"}])
    other = mk(name="NAS", type="nas")
    with db() as c:
        port = {(d, r["port_no"]): r["id"] for d in (asus, sw) for r in c.execute("SELECT id, port_no FROM interfaces WHERE device_id=? AND role='port'", (d,))}
    return cl, pid, P, asus, sw, other, port


def test_lag_save_show_keep_clear():
    cl, pid, P, asus, sw, nas, port = _setup("LAG")
    up = dict(medium="lan", device_id=asus, port_id=port[(asus, 2)], local_port_id=port[(sw, 1)],
              lag=dict(mode="lacp", members=[dict(port_id=port[(asus, 3)], local_port_id=port[(sw, 2)])]))
    assert cl.put(f"{P}/devices/{sw}", json={"name": "Switch", "type": "switch", "uplink": up}, headers=H).status_code == 200
    d = cl.get(f"{P}/devices/{sw}").json()
    u = d["uplink"]
    assert u["lag_mode"] == "lacp" and [(m["port_name"], m["local_port_name"]) for m in u["lag"]] == [("LAN 3", "2")]
    assert (u["port_name"], u["local_port_name"]) == ("LAN 2", "1")
    # Portbelegung auf beiden Seiten: beide Ports belegt und als LAG gekennzeichnet
    ap = {p["name"]: p["peer"] for p in cl.get(f"{P}/devices/{asus}/ports").json()["ports"]}
    assert ap["LAN 2"]["lag"] and ap["LAN 3"]["lag"] and ap["LAN 3"]["device_id"] == sw and ap["LAN 1"] is None
    sp = {p["name"]: p["peer"] for p in cl.get(f"{P}/devices/{sw}/ports").json()["ports"]}
    assert sp["1"]["direction"] == sp["2"]["direction"] == "up" and sp["2"]["lag"]
    # belegter Port kann nicht an ein anderes Gerät
    r = cl.put(f"{P}/devices/{nas}", json={"name": "NAS", "type": "nas", "uplink": dict(medium="lan", device_id=asus, port_id=port[(asus, 3)])}, headers=H)
    assert r.status_code == 400 and "LAN 3" in r.json()["error"]
    # Topologie: eine Kante mit beiden Leitungen, Export-Text
    with db() as c:
        t = topology.build(c, pid)
        devs = {x["id"]: x for x in inventory.list_devices(c, pid)}
    e = next(e for e in t["edges"] if e["target"] == f"d{sw}")
    assert e["lag"] == 2 and e["label"] == "LAN 2+LAN 3" and e["child_label"] == "1+2" and e["lag_speeds"] == ["1G", "1G"]
    assert export._uplink_text(devs[sw], "de") == "ASUS · Port LAN 2+LAN 3 (LAN, LAG 2×)"
    # Speichern ohne „lag“ (z. B. andere Oberfläche): Bündel bleibt; mit leerer Liste: aufgelöst
    cl.put(f"{P}/devices/{sw}", json={"name": "Switch 2", "type": "switch", "uplink": {k: v for k, v in up.items() if k != "lag"}}, headers=H)
    assert len(cl.get(f"{P}/devices/{sw}").json()["uplink"]["lag"]) == 1
    cl.put(f"{P}/devices/{sw}", json={"name": "Switch 2", "type": "switch", "uplink": dict(up, lag=dict(mode="static", members=[]))}, headers=H)
    u = cl.get(f"{P}/devices/{sw}").json()["uplink"]
    assert u["lag"] == [] and u["lag_mode"] == ""
    assert {p["name"]: p["peer"] for p in cl.get(f"{P}/devices/{asus}/ports").json()["ports"]}["LAN 3"] is None
    # Fehler: WLAN, ohne Port oben, ohne Port bei der weiteren Leitung, doppelt
    bad = [dict(up, medium="wlan"), dict(up, port_id=None), dict(up, lag=dict(members=[dict(local_port_id=port[(sw, 2)])])),
           dict(up, lag=dict(members=[dict(port_id=port[(asus, 2)], local_port_id=port[(sw, 3)])]))]
    msgs = [cl.put(f"{P}/devices/{sw}", json={"name": "Switch", "type": "switch", "uplink": b}, headers=H).json()["error"] for b in bad]
    assert msgs[0].startswith("Link Aggregation geht nur") and msgs[1].startswith("Für Link Aggregation")
    assert "braucht einen Port" in msgs[2] and "LAN 2" in msgs[3]
    r = cl.put(f"{P}/devices/{sw}", json={"name": "Switch", "type": "switch", "uplink": dict(up, lag=dict(members=[dict(port_id=port[(asus, 4)])] * 8))},
               headers={**H, "X-Lang": "en"})
    assert r.json()["error"] == "Link aggregation: at most 8 links"


def test_lag_flip_protect_backup_asus():
    cl, pid, P, asus, sw, nas, port = _setup("LAG2")
    # Router hängt (laut Erkennung) am Switch: Ports 5+6 am Switch, LAN 1+2 am Router
    up = dict(medium="lan", device_id=sw, port_id=port[(sw, 5)], local_port_id=port[(asus, 1)],
              lag=dict(mode="static", members=[dict(port_id=port[(sw, 6)], local_port_id=port[(asus, 2)])]))
    assert cl.put(f"{P}/devices/{asus}", json={"name": "ASUS", "type": "router", "uplink": up}, headers=H).status_code == 200
    with db() as c:
        c.execute("INSERT INTO integrations(profile_id, driver, name, host, secret, options, device_id, state, created) VALUES(?,?,?,?,?,?,?,?,?)",
                  (pid, "fritzbox", "Gateway", "192.0.2.1", "", "{}", asus, json.dumps({"result": {"wan": {"connected": True}}}), now()))
        t = topology.build(c, pid)
        # Abschaltsperre: der Weg vom Router (Gateway) zum Switch läuft über beide Switch-Ports
        assert actions._lag_ports(c, asus) == {6}
    e = next(e for e in t["edges"] if {e["source"], e["target"]} == {f"d{asus}", f"d{sw}"})
    assert (e["source"], e["label"], e["child_label"], e["lag_mode"]) == (f"d{asus}", "LAN 1+LAN 2", "5+6", "static")
    # Sicherung: Bündel kommt mit neuen IDs zurück
    with db() as c:
        exp = json.loads(json.dumps(backup.export_data(c)))
        uid = c.execute("SELECT id FROM users ORDER BY id LIMIT 1").fetchone()[0]
        backup.import_profiles(c, {**exp, "profiles": [p for p in exp["profiles"] if p["id"] == pid]}, uid)
        new = c.execute("SELECT id FROM profiles WHERE name='LAG2 (importiert)'").fetchone()[0]
        devs = {d["name"]: d for d in inventory.list_devices(c, new)}
    u = devs["ASUS"]["uplink"]
    assert u["lag_mode"] == "static" and [m["port_name"] for m in u["lag"]] == ["6"]
    # Automatische Erkennung überschreibt das von Hand eingetragene Bündel nicht
    with db() as c:
        assert not integrations.set_auto_uplink(c, pid, asus, nas, "lan", source="snmp")
        assert c.execute("SELECT COUNT(*) FROM links WHERE lag_of IS NOT NULL AND profile_id=?", (pid,)).fetchone()[0] == 1
    # Gerät löschen räumt die Leitungen ab
    cl.delete(f"{P}/devices/{asus}", headers=H)
    with db() as c:
        assert c.execute("SELECT COUNT(*) FROM links WHERE profile_id=?", (pid,)).fetchone()[0] == 0


def test_asus_lacp_flag():
    from app.drivers import asuswrt
    assert "lacp_enabled" in asuswrt.FW_HOOK
    assert integrations._slim_view("asuswrt", dict(lacp=True, nodes=[], clients=[]))["lacp"] is True
