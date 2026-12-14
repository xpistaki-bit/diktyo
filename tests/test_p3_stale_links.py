"""Veraltete Port-Belegung aus Integrationen: FRITZ!Box trägt ihren eigenen LAN-Port zum Switch nach, ein Gerät, das nur
kurz an einem Port hing, gibt ihn wieder frei (Übernahme durch ein neues Gerät, Aufräumen nach 7 Tagen), ignorierte Geräte
belegen keine Ports. Von Hand gesetzte Verbindungen bleiben."""
import time

from app import integrations
from app.db import db, now
from app.drivers import fritzbox
from tests.test_m6 import H, login

FB = "1C:ED:6F:00:00:01"
SW, PC, ONX, TV = "02:00:5E:00:10:01", "02:00:5E:00:10:02", "02:00:5E:00:10:03", "02:00:5E:00:10:04"


def test_fritz_ports_follow_reality(monkeypatch):
    cl = login()
    pid = cl.post("/api/profiles", json={"name": "Veraltete Ports"}, headers=H).json()["profile"]["id"]
    P = f"/api/profiles/{pid}"
    with db() as c:
        iid = c.execute("INSERT INTO integrations(profile_id, driver, name, host, created) VALUES(?, 'fritzbox', 'FB', '192.0.2.1', ?)",
                        (pid, now())).lastrowid
    host = lambda ip, mac, name: dict(ip=ip, mac=mac, name=name, interface="Ethernet", active=True)  # noqa: E731
    state = {"mesh": {}, "hosts": [host("192.0.2.2", SW, "XGS1935"), host("192.0.2.3", PC, "PC"), host("192.0.2.4", ONX, "ONX-1")]}
    monkeypatch.setattr(fritzbox, "poll", lambda conf, st: (dict(info=dict(model="FRITZ!Box 6591 Cable"), auth=True, wlan=[],
                                                                 hosts=state["hosts"], mesh=state["mesh"]), {}, st))
    integrations.poll(iid)
    devs = lambda: {d["name"]: d for d in cl.get(f"{P}/devices").json()["devices"]}  # noqa: E731
    d = devs()
    fb, sw = d["FRITZ!Box 6591 Cable"], d["XGS1935"]
    cl.put(f"{P}/devices/{sw['id']}", json={"name": "XGS1935", "type": "switch", "status": "confirmed",
                                             "ports": [{"count": 24, "kind": "rj45", "speed": "1G"}]}, headers=H)
    swp = {p["name"]: p["id"] for p in cl.get(f"{P}/devices/{sw['id']}/ports").json()["ports"]}
    # von Hand: FRITZ!Box hängt an Switch-Port 21, eigener Port unbekannt
    r = cl.put(f"{P}/devices/{fb['id']}", json={"name": fb["name"], "type": "router", "uplink": dict(medium="lan", device_id=sw["id"], port_id=swp["21"])},
               headers=H)
    assert r.status_code == 200
    # FRITZ!Box meldet: Switch (und alles dahinter) an LAN 1, ONX an LAN 3
    state["mesh"] = {SW: dict(node=FB, iface="LAN 1", medium="lan", master=True), PC: dict(node=FB, iface="LAN 1", medium="lan", master=True),
                     ONX: dict(node=FB, iface="LAN 3", medium="lan", master=True)}
    integrations.poll(iid)
    d = devs()
    assert d["FRITZ!Box 6591 Cable"]["uplink"]["local_port_name"] == "LAN 1"  # eigener Port nachgetragen
    assert d["FRITZ!Box 6591 Cable"]["uplink"]["port_name"] == "21"  # Rest der Hand-Eingabe unverändert
    assert d["ONX-1"]["uplink"]["port_name"] == "LAN 3"
    # ONX ist weg, sein Eintrag ist älter als 30 min: ein neues Gerät an LAN 3 übernimmt den Port
    with db() as c:
        c.execute("UPDATE links SET confirmed=? WHERE a_if IN (SELECT id FROM interfaces WHERE device_id=?)", (time.time() - 3600, d["ONX-1"]["id"]))
    state["hosts"] = state["hosts"][:2] + [host("192.0.2.5", TV, "TV")]
    state["mesh"] = {SW: state["mesh"][SW], TV: dict(node=FB, iface="LAN 3", medium="lan", master=True)}
    integrations.poll(iid)
    d = devs()
    assert d["TV"]["uplink"]["port_name"] == "LAN 3"
    assert d["ONX-1"]["uplink"]["device_id"] == d["FRITZ!Box 6591 Cable"]["id"] and d["ONX-1"]["uplink"]["port_name"] == ""
    # Aufräumen: nach 7 Tagen ohne Meldung wird auch ein Port frei, den niemand neu beansprucht
    with db() as c:
        c.execute("UPDATE links SET confirmed=? WHERE a_if IN (SELECT id FROM interfaces WHERE device_id=?)", (time.time() - 8 * 86400, d["TV"]["id"]))
        assert integrations.release_stale_links(c) >= 1
    d = devs()
    assert d["TV"]["uplink"]["port_name"] == "" and d["FRITZ!Box 6591 Cable"]["uplink"]["local_port_name"] == "LAN 1"
    # Ignorieren im Posteingang: automatisch gesetzte Verbindungen des Geräts verschwinden
    cl.post(f"{P}/inbox", json={"action": "ignore", "ids": [d["ONX-1"]["id"]]}, headers=H)
    assert devs()["ONX-1"]["uplink"] is None
    integrations.poll(iid)  # wird es wieder gemeldet, bekommt es keine neue Verbindung
    assert devs()["ONX-1"]["uplink"] is None



def test_fritz_port_to_switch_without_switch_in_mesh(monkeypatch):
    """Typisch: Die FRITZ!Box meldet alle Geräte hinter dem Switch an „LAN 1“, den Switch selbst aber nicht."""
    cl = login()
    pid = cl.post("/api/profiles", json={"name": "Switch unsichtbar"}, headers=H).json()["profile"]["id"]
    P = f"/api/profiles/{pid}"
    with db() as c:
        iid = c.execute("INSERT INTO integrations(profile_id, driver, name, host, created) VALUES(?, 'fritzbox', 'FB', '192.0.2.1', ?)",
                        (pid, now())).lastrowid
    host = lambda ip, mac, name: dict(ip=ip, mac=mac, name=name, interface="Ethernet", active=True)  # noqa: E731
    hosts = [host("192.0.2.3", PC, "PC"), host("192.0.2.4", ONX, "EBM68")]
    mesh = {}
    monkeypatch.setattr(fritzbox, "poll", lambda conf, st: (dict(info=dict(model="FRITZ!Box 6591 Cable"), auth=True, wlan=[], hosts=hosts, mesh=mesh), {}, st))
    integrations.poll(iid)
    mk = lambda **kw: cl.post(f"{P}/devices", json={"status": "confirmed", **kw}, headers=H).json()["id"]  # noqa: E731
    sw = mk(name="XGS1935", type="switch", mac=SW, ports=[{"count": 24, "kind": "rj45", "speed": "1G"}])
    devs = lambda: {d["name"]: d for d in cl.get(f"{P}/devices").json()["devices"]}  # noqa: E731
    d = devs()
    fb, pc, ebm = d["FRITZ!Box 6591 Cable"]["id"], d["PC"]["id"], d["EBM68"]["id"]
    cl.put(f"{P}/devices/{ebm}", json={"name": "EBM68", "type": "mesh", "status": "confirmed"}, headers=H)
    swp = {p["name"]: p["id"] for p in cl.get(f"{P}/devices/{sw}/ports").json()["ports"]}
    with db() as c:  # so hat es SNMP erkannt: PC an Port 3, EBM68 an Port 2, FRITZ!Box an Port 21 (eigener Port unbekannt)
        integrations.set_auto_uplink(c, pid, pc, sw, "lan", port_id=swp["3"], source="snmp")
        integrations.set_auto_uplink(c, pid, ebm, sw, "lan", port_id=swp["2"], source="snmp")
        integrations.set_auto_uplink(c, pid, fb, sw, "lan", port_id=swp["21"], source="snmp")
    mesh.update({PC: dict(node=FB, iface="LAN 1", medium="lan", master=True), ONX: dict(node=FB, iface="LAN 1", medium="lan", master=True)})
    summary = integrations.poll(iid)
    d = devs()
    assert summary["upstream_port"] == "LAN 1"
    assert d["FRITZ!Box 6591 Cable"]["uplink"]["local_port_name"] == "LAN 1" and d["FRITZ!Box 6591 Cable"]["uplink"]["port_name"] == "21"
    assert d["EBM68"]["uplink"]["device_id"] == sw and d["EBM68"]["uplink"]["port_name"] == "2"  # bleibt am Switch
    fbp = {p["name"]: p["peer"] for p in cl.get(f"{P}/devices/{fb}/ports").json()["ports"]}
    assert fbp["LAN 1"]["device_id"] == sw
