"""M4: Topologie-Baum (Gruppen, Ports, ohne Verbindung), Schnell-Ping, Topologie im PDF."""
import io

from fastapi.testclient import TestClient
from pypdf import PdfReader

from app import main, users
from app.db import db, now

H = {"X-Requested-With": "diktyo"}


def setup_net():
    with db() as c:
        if not users.by_email(c, "m4@x.de"):
            users.create(c, "m4@x.de", "passwort123", is_admin=True)
    cl = TestClient(main.app)
    cl.post("/api/auth/login", json={"email": "m4@x.de", "password": "passwort123"}, headers=H)
    pid = cl.post("/api/profiles", json={"name": "Topo"}, headers=H).json()["profile"]["id"]
    P = f"/api/profiles/{pid}"
    cat = {m["model"]: m for m in cl.get("/api/catalog").json()["models"]}

    def dev(name, typ, model=None, **kw):
        m = cat.get(model)
        r = cl.post(f"{P}/devices", json=dict(name=name, type=typ, model_id=m and m["id"], ports=m["ports"] if m else [], **kw), headers=H)
        assert r.status_code == 200, r.text
        return r.json()

    fb = dev("FRITZ!Box", "router", "FRITZ!Box 6591 Cable", ips=[{"address": "127.0.0.1"}])
    sw = dev("Zyxel", "switch", "XGS1935-28", uplink=dict(device_id=fb["id"], port_id=fb["ports"][2]["id"], medium="lan"))
    ap = dev("EBM68", "mesh", "ExpertWiFi EBM68", uplink=dict(device_id=sw["id"], port_id=sw["ports"][0]["id"], medium="lan"))
    for i in range(6):
        dev(f"Handy {i}", "phone", uplink=dict(device_id=ap["id"], medium="wlan"))
    pve = dev("Proxmox", "hypervisor", uplink=dict(device_id=sw["id"], port_id=sw["ports"][4]["id"], medium="lan"))
    dev("VM 1", "vm", uplink=dict(device_id=pve["id"], medium="virtual"))
    dev("Drucker", "printer", ips=[{"address": "192.0.2.77"}])  # ohne Verbindung
    return cl, pid, P, dict(fb=fb, sw=sw, ap=ap, pve=pve)


def test_topology_tree_and_groups():
    cl, pid, P, d = setup_net()
    t = cl.get(f"{P}/topology").json()
    nodes = {n["id"]: n for n in t["nodes"]}
    assert t["total"] == 12
    # die 6 WLAN-Handys sind zu einer Gruppe zusammengefasst, die eine VM nicht
    groups = [n for n in t["nodes"] if n["kind"] == "group"]
    assert len(groups) == 1 and groups[0]["count"] == 6 and groups[0]["medium"] == "wlan" and groups[0]["parent"] == d["ap"]["id"]
    assert f"d{d['pve']['id']}" in {e["source"] for e in t["edges"]} and any(n.get("name") == "VM 1" for n in t["nodes"])
    # Kanten tragen die Port-Namen der Gegenstelle
    e = next(e for e in t["edges"] if e["target"] == f"d{d['sw']['id']}")
    assert e["source"] == f"d{d['fb']['id']}" and e["label"] == "LAN 3" and e["medium"] == "lan"
    assert next(e for e in t["edges"] if e["target"] == f"d{d['ap']['id']}")["label"] == "1"
    # Spalten = Tiefe, Eltern mittig zu ihren Kindern
    # (Spalte 0 = Internet, ohne FRITZ!Box-Integration mit unbekanntem Status am Router)
    assert nodes["internet"]["x"] == 0 and nodes["internet"]["online"] is None
    assert nodes[f"d{d['fb']['id']}"]["x"] == 390 and nodes[f"d{d['sw']['id']}"]["x"] == 670 and nodes[f"d{d['ap']['id']}"]["x"] == 950
    assert any(e["source"] == "internet" and e["target"] == f"d{d['fb']['id']}" and e["medium"] == "wan" for e in t["edges"])
    # Drucker ohne Verbindung steht unten in eigenem Bereich
    pr = next(n for n in t["nodes"] if n.get("name") == "Drucker")
    assert t["loose_from"] is not None and pr["y"] >= t["loose_from"] - 1
    # Gruppe aufklappen
    t2 = cl.get(f"{P}/topology?expanded={d['ap']['id']}:wlan").json()
    assert not [n for n in t2["nodes"] if n["kind"] == "group"] and sum(1 for n in t2["nodes"] if n.get("type") == "phone") == 6
    # Topologie B: expanded=* klappt alle Gruppen auf, jedes Handy hängt mit WLAN-Kante am Access Point
    t3 = cl.get(f"{P}/topology?expanded=*").json()
    phones = {n["id"] for n in t3["nodes"] if n.get("type") == "phone"}
    assert not [n for n in t3["nodes"] if n["kind"] == "group"] and len(phones) == 6
    assert {e["target"] for e in t3["edges"] if e["source"] == f"d{d['ap']['id']}" and e["medium"] == "wlan"} >= phones


def test_internet_node_from_fritzbox():
    import json
    cl, pid, P, d = setup_net()
    with db() as c:
        c.execute("INSERT INTO integrations(profile_id, driver, name, host, secret, options, device_id, state, created, last_ok) VALUES(?,?,?,?,?,?,?,?,?,?)",
                  (pid, "fritzbox", "FRITZ!Box", "192.0.2.1", "", "{}", d["fb"]["id"],
                   json.dumps({"result": {"wan": {"connected": True, "rx_bps": 52_000_000, "tx_bps": 4_000_000, "max_down": 1_000_000_000}}}), now(), now()))
    t = cl.get(f"{P}/topology").json()
    inet = next(n for n in t["nodes"] if n["id"] == "internet")
    e = next(e for e in t["edges"] if e["source"] == "internet")
    assert inet["online"] == 1 and inet["source"] == "FRITZ!Box" and e["connected"] == 1 and e["rx_bps"] == 52_000_000 and e["target"] == f"d{d['fb']['id']}"
    assert cl.get(f"{P}/export/report.pdf?sections=topology").content.startswith(b"%PDF")


def test_quick_ping_and_pdf():
    cl, pid, P, d = setup_net()
    r = cl.post(f"{P}/ping", json={}, headers=H).json()
    assert r["checked"] == 2 and r["results"][str(d["fb"]["id"])] is True and r["online"] == 1
    r = cl.post(f"{P}/ping", json={"device_ids": [d["fb"]["id"]]}, headers=H).json()
    assert r["checked"] == 1
    t = cl.get(f"{P}/topology").json()
    assert next(n for n in t["nodes"] if n.get("device_id") == d["fb"]["id"])["online"] == 1
    pdf = cl.get(f"{P}/export/report.pdf?sections=topology").content
    text = "".join(p.extract_text() for p in PdfReader(io.BytesIO(pdf)).pages)
    assert "Topologie" in text and "Zyxel" in text and "6 WLAN-Geräte" in text and "Ohne Verbindung".upper() in text


def test_topology_positions_saved_and_reset():
    cl, pid, P, d = setup_net()
    sw = f"d{d['sw']['id']}"
    assert cl.put(f"{P}/topology/positions", json={"positions": {sw: [1234.5, 777], "x; DROP": [1, 1], "internet": [10, 300]}}, headers=H).json()["ok"]
    t = cl.get(f"{P}/topology").json()
    n = next(x for x in t["nodes"] if x["id"] == sw)
    assert (n["x"], n["y"], n["pinned"]) == (1234.5, 777, True) and t["pinned"] == 2 and t["width"] >= 1234.5 + 280
    assert next(x for x in t["nodes"] if x["id"] == "internet")["y"] == 300
    # im Backup enthalten und beim Wiederherstellen umgeschlüsselt
    from app import backup as bk
    with db() as c:
        exp = bk.export_data(c)
    assert any(p["node"] == sw for p in exp["topo_positions"])
    # einzelne Position entfernen, dann alles zurücksetzen
    cl.put(f"{P}/topology/positions", json={"positions": {"internet": None}}, headers=H)
    assert cl.get(f"{P}/topology").json()["pinned"] == 1
    assert cl.delete(f"{P}/topology/positions", headers=H).json()["ok"]
    t = cl.get(f"{P}/topology").json()
    assert t["pinned"] == 0 and next(x for x in t["nodes"] if x["id"] == sw)["x"] == 670


def test_topology_positions_above_origin():
    cl, pid, P, d = setup_net()
    sw = f"d{d['sw']['id']}"
    cl.put(f"{P}/topology/positions", json={"positions": {sw: [-300, -200]}}, headers=H)
    t = cl.get(f"{P}/topology").json()
    n = next(x for x in t["nodes"] if x["id"] == sw)
    assert (n["x"], n["y"]) == (-300, -200) and t["bbox"][0] == -300 and t["bbox"][1] == -200 - t["node_h"] / 2
    pdf = cl.get(f"{P}/export/report.pdf?sections=topology").content
    assert pdf.startswith(b"%PDF")
    from app import export
    with db() as c:
        svg, w, h = export.topology_svg(c, pid)
    assert "-" not in svg.split('x="', 1)[1][:3] and w > 0 and h > 0


def test_wifi_signal_in_topology():
    """WLAN-Signal: Treiber-Werte (rssi, signal, „-62@6Mbps“, Prozent) landen je MAC im Zustand und am Topologie-Knoten."""
    import json
    import time
    from app.integrations import client_signal
    assert client_signal({"clients": [
        dict(mac="02:00:5e:00:09:01", medium="wlan", rssi="-52"),
        dict(mac="02:00:5E:00:09:02", medium="wlan", signal="-71@6Mbps"),
        dict(mac="02:00:5E:00:09:03", medium="wlan", signal="80"),             # Prozent -> -60 dBm
        dict(mac="02:00:5E:00:09:04", medium="lan", signal="-40"),             # kabelgebunden: kein Signal
        dict(mac="02:00:5E:00:09:05", medium="wlan", rssi="-60", online=False),  # offline: veraltet
        dict(mac="02:00:5E:00:09:06", medium="wlan", rssi="")]}) == {"02:00:5E:00:09:01": -52, "02:00:5E:00:09:02": -71, "02:00:5E:00:09:03": -60}
    cl, pid, P, d = setup_net()
    r = cl.post(f"{P}/devices", json=dict(name="Laptop", type="laptop", mac="02:00:5E:00:09:01",
                                         uplink=dict(device_id=d["ap"]["id"], medium="wlan")), headers=H)
    assert r.status_code == 200, r.text
    with db() as c:
        c.execute("INSERT INTO integrations(profile_id, driver, name, host, secret, options, device_id, state, created, last_ok) VALUES(?,?,?,?,?,?,?,?,?,?)",
                  (pid, "asuswrt", "ASUS", "192.0.2.3", "", "{}", d["ap"]["id"],
                   json.dumps({"ts": time.time(), "result": {"signal": {"02:00:5E:00:09:01": -58}}}), now(), now()))
    n = next(n for n in cl.get(f"{P}/topology?expanded=*").json()["nodes"] if n.get("name") == "Laptop")
    assert n["signal"] == -58 and n["signal_src"] == "ASUS"
    # veraltete Werte (Integration seit > 15 min still) werden nicht gezeigt
    with db() as c:
        c.execute("UPDATE integrations SET state=? WHERE profile_id=?", (json.dumps({"ts": time.time() - 3600, "result": {"signal": {"02:00:5E:00:09:01": -58}}}), pid))
    n = next(n for n in cl.get(f"{P}/topology?expanded=*").json()["nodes"] if n.get("name") == "Laptop")
    assert n["signal"] is None
