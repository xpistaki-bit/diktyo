"""IPAM zeigt nur den produktiven Stand: geplante VLANs und ihre leeren Subnetze bleiben im VLAN-Plan; belegte Subnetze
bleiben sichtbar (ohne geplantes VLAN). Plan verwerfen entfernt die leeren Plan-Subnetze, Abschließen macht alles produktiv.
Migration: VLANs ohne produktiven Port in Profilen mit Plan gelten als geplant."""
import sqlite3

from app import db as dbmod, ipam, vlanplan
from app.db import db
from tests.test_m6 import H, login


def _setup(name):
    cl = login("ipamplan@x.de")
    pid = cl.post("/api/profiles", json={"name": name}, headers=H).json()["profile"]["id"]
    P = f"/api/profiles/{pid}"
    with db() as c:
        vlanplan.plan_start(c, pid)
    cl.post(f"{P}/vlans", json={"vid": 30, "name": "IoT", "planned": True}, headers=H)
    cl.post(f"{P}/vlans", json={"vid": 52, "name": "Gäste", "planned": True}, headers=H)
    vl = {v["vid"]: v["id"] for v in cl.get(f"{P}/vlans").json()["vlans"]}
    cl.post(f"{P}/subnets", json={"cidr": "192.0.2.0/24", "name": "IoT", "vlan_id": vl[30]}, headers=H)
    cl.post(f"{P}/subnets", json={"cidr": "198.51.100.0/24", "name": "Gast", "vlan_id": vl[52]}, headers=H)
    cl.post(f"{P}/devices", json={"name": "Handy", "type": "phone", "ips": [{"address": "198.51.100.35"}]}, headers=H)
    return cl, pid, P


def test_planned_subnets_flag_and_discard():
    cl, pid, P = _setup("Plan verwerfen")
    sn = {s["cidr"]: s for s in cl.get(f"{P}/subnets").json()["subnets"]}
    assert sn["192.0.2.0/24"]["vlan_planned"] and sn["192.0.2.0/24"]["used"] == 0
    assert sn["198.51.100.0/24"]["vlan_planned"] and sn["198.51.100.0/24"]["used"] == 1
    with db() as c:
        vlanplan.plan_discard(c, pid)
        left = {s["cidr"]: s for s in ipam.list_subnets(c, pid)}
    assert set(left) == {"198.51.100.0/24"} and left["198.51.100.0/24"]["vlan_id"] is None


def test_finish_makes_productive():
    cl, pid, P = _setup("Plan abschließen")
    with db() as c:
        vlanplan.plan_finish(c, pid)
    assert not any(s["vlan_planned"] for s in cl.get(f"{P}/subnets").json()["subnets"])
    assert not any(v["planned"] for v in cl.get(f"{P}/vlans").json()["vlans"])


def test_migration_marks_plan_only_vlans():
    sql = next(m for m in dbmod.MIGRATIONS if "VLANs, die nur für die Planung" in m or "AND id NOT IN (SELECT vlan_id FROM port_vlans)" in m)
    con = sqlite3.connect(":memory:")
    con.executescript("""CREATE TABLE profiles(id INTEGER PRIMARY KEY, settings TEXT);
        CREATE TABLE vlans(id INTEGER PRIMARY KEY, profile_id INT, vid INT, description TEXT DEFAULT '', planned INT DEFAULT 0);
        CREATE TABLE port_vlans(interface_id INT, vlan_id INT);
        INSERT INTO profiles VALUES(1, '{"vlan_plan": {"started": "x"}}'), (2, '{}');
        INSERT INTO vlans(id, profile_id, vid, description) VALUES(1,1,1,''),(2,1,30,'geplant'),(3,1,20,''),(4,1,40,'vom Switch gelesen'),(5,2,30,'');
        INSERT INTO port_vlans VALUES(9, 3);""")
    con.executescript(sql)
    assert dict(con.execute("SELECT id, planned FROM vlans").fetchall()) == {1: 0, 2: 1, 3: 0, 4: 0, 5: 0}
