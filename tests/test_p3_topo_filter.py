"""Topologie-Filter: nur Infrastruktur, nur offline, Standort (mit Unter-Standorten), VLAN, eigene Gruppe, Tag – Treffer plus
abgeblendete Uplink-Kette, ohne gespeicherte Positionen; Auswahlwerte; Suche in Gruppen; Netzplan-Export mit Filter."""
from app import actions, integrations
from app.db import db
from tests.test_m6 import H, login
from tests.test_p2_actions import _setup


def _names(t):
    return {n["name"]: n for n in t["nodes"] if n["kind"] == "device"}


def test_topology_filter(monkeypatch):
    monkeypatch.setattr(actions, "_own_addresses", lambda: (set(), set()))
    cl = login()
    pid, P, d = _setup(cl, "Topologie-Filter")
    locs = cl.post(f"{P}/locations", json={"name": "Haus"}, headers=H).json()["locations"]
    haus = next(x["id"] for x in locs if x["name"] == "Haus")
    locs = cl.post(f"{P}/locations", json={"name": "Keller", "parent_id": haus}, headers=H).json()["locations"]
    keller = next(x["id"] for x in locs if x["name"] == "Keller")
    mk = lambda **kw: cl.post(f"{P}/devices", json={"status": "confirmed", **kw}, headers=H).json()["id"]  # noqa: E731
    ap = mk(name="AP Flur", type="ap", ips=[{"address": "192.168.178.30"}])
    cams = [mk(name=f"Kamera {i}", type="camera", ips=[{"address": f"192.168.30.{10 + i}"}], tags=["Kameras"], location_id=keller) for i in range(3)]
    phone = mk(name="Handy", type="phone", ips=[{"address": "192.168.178.61"}], mac="02:00:00:00:00:61")
    nas = mk(name="NAS", type="nas", ips=[{"address": "192.168.178.40"}], location_id=haus)
    with db() as c:
        integrations.set_auto_uplink(c, pid, ap, d["sw"], "lan")
        integrations.set_auto_uplink(c, pid, nas, d["sw"], "lan")
        for x in cams + [phone]:
            integrations.set_auto_uplink(c, pid, x, ap, "wlan")
        c.execute("UPDATE devices SET online=0 WHERE id=?", (phone,))
        c.execute("UPDATE devices SET online=1 WHERE id<>? AND profile_id=?", (phone, pid))
    vid = cl.post(f"{P}/vlans", json={"vid": 30, "name": "Kameras"}, headers=H).json()
    vlan_id = (vid.get("vlan") or {}).get("id") or next(v["id"] for v in cl.get(f"{P}/vlans").json()["vlans"] if v["vid"] == 30)
    cl.post(f"{P}/subnets", json={"cidr": "192.168.30.0/24", "vlan_id": vlan_id}, headers=H)
    gid = cl.post(f"{P}/topology/groups", json={"name": "Wichtig", "members": [nas, phone]}, headers=H).json()["groups"][0]["id"]
    cl.put(f"{P}/topology/positions", json={"positions": {f"d{nas}": [5000, 5000]}}, headers=H)

    full = cl.get(f"{P}/topology").json()
    assert full["filter"] is None and _names(full)["NAS"]["pinned"]
    f = full["filters"]
    assert f["location"] == [{"value": str(haus), "label": "Haus"}, {"value": str(keller), "label": "Haus › Keller"}]
    assert [x["value"] for x in f["vlan"]] == ["30"] and f["tag"] == [{"value": "Kameras", "label": "Kameras"}]
    assert f["group"] == [{"value": str(gid), "label": "Wichtig"}]
    # Suche: Gruppen tragen Namen, IPs und MACs ihrer Mitglieder
    grp = next(n for n in full["nodes"] if n["kind"] == "group")
    assert "kamera 1" in grp["search"] and "192.168.30.12" in grp["search"] and "02:00:00:00:00:61" in grp["search"]

    def flt(q):
        return cl.get(f"{P}/topology", params={"filter": q}).json()

    t = flt("infra:")
    assert set(_names(t)) == {"FRITZ!Box", "Switch", "AP Flur", "NAS"} and t["filter"]["matched"] == 4 and t["filter"]["total"] == 9
    assert not any(n["context"] for n in _names(t).values())
    assert not _names(t)["NAS"].get("pinned")  # mit Filter neue Anordnung
    t = flt("offline:")
    n = _names(t)
    assert set(n) == {"FRITZ!Box", "Switch", "AP Flur", "Handy"} and not n["Handy"]["context"] and n["Switch"]["context"] and n["AP Flur"]["context"]
    assert any(e["source"] == "internet" for e in t["edges"]) or not any(x["kind"] == "internet" for x in t["nodes"])
    # Standort mit Unter-Standort: Haus enthält Keller
    assert set(_names(flt(f"location:{haus}"))) >= {"NAS"} and {"Kamera 0", "Kamera 1", "Kamera 2"} <= set(_names(cl.get(
        f"{P}/topology", params={"filter": f"location:{haus}", "expanded": ",".join(g["id"][1:] for g in flt(f"location:{haus}")["nodes"] if g["kind"] == "group")}).json()))
    assert {x for x in _names(flt(f"location:{keller}")) if not _names(flt(f"location:{keller}"))[x]["context"]} <= {"Kamera 0", "Kamera 1", "Kamera 2"}
    t = flt("vlan:30")
    assert t["filter"]["matched"] == 3 and "NAS" not in _names(t) and "Handy" not in _names(t)
    t = flt(f"group:{gid}")
    assert t["filter"]["matched"] == 2 and {"NAS", "Handy"} <= set(_names(t))
    assert flt("tag:Kameras")["filter"]["matched"] == 3
    assert flt("tag:gibtsnicht")["filter"]["matched"] == 0
    assert flt("quatsch:1")["filter"] is None  # unbekannte Art: kein Filter
    # Netzplan mit Filter: nur der Ausschnitt
    svg_all = cl.get(f"{P}/export/netplan.svg").text
    svg = cl.get(f"{P}/export/netplan.svg", params={"filter": "infra:"}).text
    assert "Fernseher" in svg_all and "Fernseher" not in svg and "NAS" in svg
    # danach ohne Filter wieder alles (kein Rest des Filters)
    assert "Fernseher" in cl.get(f"{P}/export/netplan.svg").text
