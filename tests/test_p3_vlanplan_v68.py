"""VLAN-Plan 0.68: Dosen aus der Verkabelung, VMs/Container in mehreren VLANs, Hinweise in beiden Sprachen, Reihenfolge
der Umstellung (Verwaltung nicht verlieren), Beschreibung bearbeiten, Prompt für eine KI-Prüfung."""
import json

from app import integrations
from app.db import db
from tests.test_m6 import H, login


def _setup(cl):
    pid = cl.post("/api/profiles", json={"name": "VLAN 0.68"}, headers=H).json()["profile"]["id"]
    P = f"/api/profiles/{pid}"
    mk = lambda **kw: cl.post(f"{P}/devices", json={"status": "confirmed", **kw}, headers=H).json()["id"]  # noqa: E731
    rt = mk(name="Router", type="router", ports=[{"count": 4, "kind": "rj45", "speed": "1G"}], ips=[{"address": "192.0.2.1", "kind": "static"}])
    sw = mk(name="Switch", type="switch", ports=[{"count": 8, "kind": "rj45", "speed": "1G"}], ips=[{"address": "192.0.2.2", "kind": "static"}])
    pve = mk(name="pve1", type="hypervisor", ports=[{"count": 1, "kind": "rj45", "speed": "1G"}])
    tv = mk(name="Fernseher", type="tv", ips=[{"address": "192.0.2.50", "kind": "dhcp"}])
    ha = mk(name="homeassistant", type="server")
    with db() as c:
        port = lambda d, no: c.execute("SELECT id FROM interfaces WHERE device_id=? AND port_no=?", (d, no)).fetchone()["id"]  # noqa: E731
        integrations.set_auto_uplink(c, pid, sw, rt, "lan", port_id=port(rt, 1), local_port_id=port(sw, 1))
        integrations.set_auto_uplink(c, pid, pve, sw, "lan", port_id=port(sw, 3))
        integrations.set_auto_uplink(c, pid, ha, pve, "virtual")
        c.execute("UPDATE devices SET data=? WHERE id=?", (json.dumps(dict(proxmox=dict(vmid=100, node="pve1", kind="qemu", bridge="vmbr0", tag="",
                                                                                     nets=[dict(key="net0", bridge="vmbr0", tag="")]))), ha))
        ports = dict(rt1=port(rt, 1), sw1=port(sw, 1), sw3=port(sw, 3), sw5=port(sw, 5))
    sub = cl.post(f"{P}/subnets", json={"cidr": "192.0.2.0/24", "name": "LAN"}, headers=H).json()
    v1 = cl.post(f"{P}/vlans", json={"vid": 1, "name": "LAN"}, headers=H).json()["vlans"][0]["id"]
    cl.put(f"{P}/vlans/{v1}", json={"vid": 1, "name": "LAN", "subnets": [s["id"] for s in sub["subnets"]]}, headers=H)
    cl.put(f"{P}/vlanplan/ports", json={"mode": "prod", "ports": list(ports.values()), "untagged": v1}, headers=H)
    # Kabelweg: Switch-Port 5 -> Dose WZ-2/1 -> Fernseher (im Netz noch nicht verbunden)
    dose = [x for x in cl.post(f"{P}/cabling/panels", json={"kind": "outlet", "name": "Dose WZ-2"}, headers=H).json()["panels"] if x["kind"] == "outlet"][0]
    cl.post(f"{P}/cabling/runs", json=dict(switch_id=sw, switch_port=5, outlet_id=dose["id"], outlet_port=1, device_id=tv), headers=H)
    return pid, P, dict(rt=rt, sw=sw, pve=pve, tv=tv, ha=ha), ports, v1


def test_outlets_guests_steps_prompt():
    cl = login()
    pid, P, d, ports, v1 = _setup(cl)
    st = cl.get(f"{P}/vlanplan").json()
    sw = next(s for s in st["switches"] if s["id"] == d["sw"])
    p5 = next(p for p in sw["ports"] if p["no"] == 5)
    assert p5["outlets"] == ["Dose WZ-2 · 1"] and p5["peers"] == [dict(id=d["tv"], name="Fernseher", type="tv", via="cabling")]
    # Plan: IoT (30) neu; Fernseher-Port (Dose) nach 30, Hypervisor-Port bekommt 30 tagged, Uplink Switch<->Router untagged 30
    cl.post(f"{P}/vlanplan/plan", json={"note": "IoT trennen"}, headers=H)
    v30 = cl.post(f"{P}/vlans", json={"vid": 30, "name": "IoT", "planned": True}, headers=H).json()["vlans"]
    v30 = next(v["id"] for v in v30 if v["vid"] == 30)
    cl.put(f"{P}/vlanplan/ports", json={"mode": "plan", "ports": [ports["sw5"]], "untagged": v30}, headers=H)
    cl.put(f"{P}/vlanplan/ports", json={"mode": "plan", "ports": [ports["sw3"]], "tagged": {str(v30): True}}, headers=H)
    st = cl.put(f"{P}/vlanplan/ports", json={"mode": "plan", "ports": [ports["sw1"], ports["rt1"]], "untagged": v30}, headers=H).json()
    # Home Assistant in zwei VLANs (ohne Tag = Heimnetz, dazu IoT)
    assert cl.put(f"{P}/vlanplan/plan/guests", json={"guests": [d["ha"]], "vids": []}, headers=H).status_code == 400
    st = cl.put(f"{P}/vlanplan/plan/guests", json={"guests": [d["ha"]], "vids": [30, None]}, headers=H).json()
    g = next(s for s in st["switches"] if s["id"] == d["pve"])["guests"][0]
    assert (g["vids"], g["plan_vids"], g["changed"], g["nics"]) == ([None], [None, 30], True, 1)
    assert st["guest_diff"][0]["plan_vids"] == [None, 30]
    # Hinweise in beiden Sprachen; Switch wäre über den Uplink nicht mehr erreichbar (VLAN 1 fehlt dort im Plan)
    w = {x["code"]: x for x in st["warnings"]["plan"]}
    assert "mgmt_lost" in w and "Switch" in w["mgmt_lost"]["text"] and "unreachable" in w["mgmt_lost"]["text_en"]
    assert all(x.get("text_en") for x in st["warnings"]["plan"] + st["warnings"]["prod"])
    # Reihenfolge: Vorbereiten, Trunk dazunehmen (Port 3), Dose (Port 5), VMs, zuletzt Uplink (Verwaltung)
    keys = [s["key"] for s in st["steps"]]
    assert keys == ["prep", "trunk_add", "access", "guests", "trunk_change"]
    step = {s["key"]: s for s in st["steps"]}
    assert [i["port"] for i in step["trunk_add"]["items"]] == ["3"]
    assert step["access"]["items"][0]["outlets"] == "Dose WZ-2 · 1"
    assert {i["port"] for i in step["trunk_change"]["items"]} == {"1"} and all(i["risk"] for i in step["trunk_change"]["items"])
    assert "30" in step["prep"]["items"][-1]["text"]
    # Beschreibung bearbeiten (länger als früher erlaubt)
    note = "VLAN-Umstellung: " + "x" * 600
    assert cl.put(f"{P}/vlanplan/plan", json={"note": note}, headers=H).json()["plan"]["note"] == note
    # Prompt für die KI-Prüfung (DE/EN) – nur Text, keine Anfrage nach außen
    de = cl.get(f"{P}/vlanplan/prompt").json()["prompt"]
    assert "Netzwerk-Ingenieur" in de and "Dose: Dose WZ-2 · 1" in de and "U 1 → U 30" in de and "VLAN-Tags ohne Tag → ohne Tag,30" in de
    en = cl.get(f"{P}/vlanplan/prompt?lang=en").json()["prompt"]
    assert "network engineer" in en and "outlet: Dose WZ-2 · 1" in en and "unreachable" in en
    # PDF-Tabellen: Gäste mit mehreren Tags
    with db() as c:
        from app import vlanplan
        _, chg = vlanplan.pdf_tables(c, pid, "en")
    assert ["homeassistant", "VM 100 (pve1)", "no tag", "no tag, Tag 30"] in chg


def test_proxmox_nets_and_old_plans():
    """Proxmox meldet alle Netzwerkkarten; ein älterer Plan mit einem einzelnen Tag je Gast wird weiter gelesen."""
    from app import vlanplan
    assert vlanplan._vids(dict(tag="20")) == [20]
    assert vlanplan._vids(dict(nets=[dict(tag=""), dict(tag="30"), dict(tag="30")])) == [None, 30]
    cl = login()
    pid, P, d, ports, v1 = _setup(cl)
    cl.post(f"{P}/vlanplan/plan", json={}, headers=H)
    with db() as c:
        st = json.loads(c.execute("SELECT settings FROM profiles WHERE id=?", (pid,)).fetchone()["settings"])
        st["vlan_plan"]["guests"] = {str(d["ha"]): 1}
        c.execute("UPDATE profiles SET settings=? WHERE id=?", (json.dumps(st), pid))
        assert vlanplan.plan_guests(c, pid) == {d["ha"]: [1]}


def test_port_dialog_remove_tag_and_untagged():
    """Port-Dialog: tagged VLAN entfernen (False) und untagged auf „kein Mitglied“ (None) – so schickt es der Dialog."""
    cl = login()
    pid, P, d, ports, v1 = _setup(cl)
    cl.post(f"{P}/vlanplan/plan", json={}, headers=H)
    v30 = next(v["id"] for v in cl.post(f"{P}/vlans", json={"vid": 30, "name": "IoT", "planned": True}, headers=H).json()["vlans"] if v["vid"] == 30)
    port = lambda st: next(p for s in st["switches"] for p in s["ports"] if p["id"] == ports["sw3"])["plan"]  # noqa: E731
    st = cl.put(f"{P}/vlanplan/ports", json={"mode": "plan", "ports": [ports["sw3"]], "untagged": "keep", "tagged": {str(v30): True}}, headers=H).json()
    assert port(st) == dict(u=v1, t=[v30])
    st = cl.put(f"{P}/vlanplan/ports", json={"mode": "plan", "ports": [ports["sw3"]], "untagged": "keep", "tagged": {str(v30): False, str(v1): False}}, headers=H).json()
    assert port(st) == dict(u=v1, t=[])
    st = cl.put(f"{P}/vlanplan/ports", json={"mode": "plan", "ports": [ports["sw3"]], "untagged": None, "tagged": {str(v30): True}}, headers=H).json()
    assert port(st) == dict(u=None, t=[v30])
