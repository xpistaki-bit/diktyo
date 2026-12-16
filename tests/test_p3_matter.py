"""Matter / Thread über den Matter-Server (python-matter-server): WebSocket-Ablauf gegen einen lokalen Mini-Server,
Auswertung von get_nodes (Feldnummern und Feldnamen), Thread-Eltern über RLOC16, Signal (dBm), WLAN-Matter-Geräte per
MAC zugeordnet; Übernahme als Funkgeräte und Signal in der Topologie."""
import base64
import hashlib
import json
import socket
import struct
import threading

from app import integrations, topology
from app.db import db, now
from app.drivers import radio
from app.drivers.controller import DriverError
from tests.test_m6 import H, login

B64 = lambda b: base64.b64encode(bytes(b)).decode()
NODES = [
    # Thread-Router (Leader), Steckdose; Nachbarn mit Feldnummern (so liefert es der Matter-Server)
    {"node_id": 1, "available": True, "attributes": {
        "0/40/1": "Eve Systems", "0/40/3": "Eve Energy", "0/40/5": "", "0/40/10": "3.5.0", "0/49/65532": 2,
        "1/29/0": [{"0": 266, "1": 1}], "0/53/0": 15, "0/53/1": 6, "0/53/2": "MyHome", "0/53/64": 0x4400,
        "0/53/7": [{"0": 1, "2": 0x4401, "5": 3, "6": -58, "7": -60, "13": True},
                   {"0": 2, "2": 0x8000, "5": 3, "6": -49, "7": -50, "13": False}]}},
    # Thread-Endgerät (schläfrig) an Router 0x4400; Nachbar mit Feldnamen
    {"node_id": 2, "available": True, "attributes": {
        "0/40/1": "Eve Systems", "0/40/3": "Eve Door & Window", "0/40/5": "Fenster Bad", "0/49/65532": 2,
        "0/53/1": 2, "0/53/64": 0x4401, "0/53/7": [{"extAddress": 9, "rloc16": 0x4400, "lqi": 3, "averageRssi": -71, "isChild": False}]}},
    # Thread-Router ohne Matter-Elternteil
    {"node_id": 3, "available": False, "attributes": {
        "0/40/1": "Nanoleaf", "0/40/3": "Essentials A19", "0/40/5": "Lampe Flur", "0/49/65532": 2, "0/53/1": 5, "0/53/64": 0x8000,
        "0/53/7": [{"2": 0x4400, "6": -52, "13": False}]}},
    # Matter über WLAN: MAC und IP aus General Diagnostics (Base64)
    {"node_id": 4, "available": True, "attributes": {
        "0/40/1": "Meross", "0/40/3": "Smart Plug Mini", "0/40/5": "Steckdose Büro", "0/49/65532": 1,
        "0/51/0": [{"0": "WIFI_STA_DEF", "1": True, "4": B64([2, 0, 0x5E, 0, 0x0A, 1]), "5": [B64([192, 0, 2, 61])], "6": [], "7": 1}]}},
]


def test_parse_matter_thread_and_wifi():
    info, nodes = radio.parse_matter(NODES, {"sdk_version": "2025.9.0"})
    by = {n["key"]: n for n in nodes}
    assert info["kind"] == "matter" and info["thread"] == 3 and info["ip"] == 1 and info["network"] == "MyHome" and info["channel"] == 15
    assert by["matter-thread"]["role"] == "coordinator" and by["matter-thread"]["name"] == "Thread-Netz" and by["matter-thread"]["model"] == "MyHome · Kanal 15"
    plug, door, lamp, wifi = by["matter-1"], by["matter-2"], by["matter-3"], by["matter-4"]
    assert plug["role"] == "router" and plug["thread_role"] == "leader" and plug["parent"] == "matter-thread" and plug["rssi"] == -49
    assert plug["name"] == "Eve Systems Eve Energy" and plug["firmware"] == "3.5.0" and plug["type"] == "plug"
    assert door["role"] == "end" and door["parent"] == "matter-1" and door["rssi"] == -71 and door["power"] == "Batterie"
    assert lamp["role"] == "router" and lamp["online"] is False and lamp["parent"] == "matter-thread" and lamp["type"] == "light"
    assert wifi["role"] == "ip" and wifi["transport"] == "wifi" and wifi["mac"] == "02:00:5E:00:0A:01" and wifi["ips"] == ["192.0.2.61"]
    assert radio._mac("aa-bb-cc-dd-ee-ff") == "AA:BB:CC:DD:EE:FF" and radio._mac(B64(range(8))) == ""  # Thread-Adresse (8 Byte) ist keine MAC


class FakeMatterServer:
    """Minimaler WebSocket-Server: server_info, dann Antwort auf get_nodes (maskierte Client-Frames, große Nachricht)."""

    def __init__(self, nodes):
        self.nodes, self.got = nodes, []
        self.sock = socket.socket()
        self.sock.bind(("127.0.0.1", 0))
        self.sock.listen(1)
        self.port = self.sock.getsockname()[1]
        threading.Thread(target=self.run, daemon=True).start()

    @staticmethod
    def frame(text):
        b = text.encode()
        n = len(b)
        hdr = bytes([0x81]) + (bytes([n]) if n < 126 else bytes([126]) + struct.pack("!H", n) if n < 65536 else bytes([127]) + struct.pack("!Q", n))
        return hdr + b

    def run(self):
        c, _ = self.sock.accept()
        req = b""
        while b"\r\n\r\n" not in req:
            req += c.recv(4096)
        key = next(l.split(b":", 1)[1].strip() for l in req.split(b"\r\n") if l.lower().startswith(b"sec-websocket-key"))
        acc = base64.b64encode(hashlib.sha1(key + b"258EAFA5-E914-47DA-95CA-C5AB0DC85B11").digest()).decode()
        c.sendall(f"HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Accept: {acc}\r\n\r\n".encode())
        c.sendall(self.frame(json.dumps({"fabric_id": 1, "schema_version": 11, "sdk_version": "2025.9.0"})))
        b0, b1 = c.recv(2)
        n = b1 & 0x7F
        n = struct.unpack("!H", c.recv(2))[0] if n == 126 else n
        mask = c.recv(4)
        data = b""
        while len(data) < n:
            data += c.recv(n - len(data))
        msg = json.loads(bytes(x ^ mask[i % 4] for i, x in enumerate(data)))
        self.got.append(msg)
        c.sendall(self.frame(json.dumps({"event": "node_updated", "data": {}})))  # Ereignisse dazwischen werden übersprungen
        c.sendall(self.frame(json.dumps({"message_id": msg["message_id"], "result": self.nodes + [{"node_id": 99, "attributes": {"0/40/5": "x" * 70000}}]})))
        c.recv(64)
        c.close()


def test_matter_websocket_flow():
    srv = FakeMatterServer(NODES)
    res, summ, _ = radio.poll(dict(kind="matter", host="127.0.0.1", port=srv.port), {})
    assert srv.got[0]["command"] == "get_nodes"
    assert res["info"]["version"] == "2025.9.0" and summ["devices"] == 5
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    try:
        radio.poll(dict(kind="matter", host="127.0.0.1", port=port), {})
        assert False
    except DriverError as ex:
        assert "Matter-Server nicht erreichbar" in str(ex)


def test_matter_apply_and_topology(monkeypatch):
    cl = login()
    pid = cl.post("/api/profiles", json={"name": "Matter"}, headers=H).json()["profile"]["id"]
    ha = cl.post(f"/api/profiles/{pid}/devices", json={"name": "Home Assistant", "type": "server", "ips": [{"address": "192.0.2.9"}]}, headers=H).json()["id"]
    known = cl.post(f"/api/profiles/{pid}/devices", json={"name": "Meross", "type": "plug", "mac": "02:00:5E:00:0A:01"}, headers=H).json()["id"]
    info, nodes = radio.parse_matter(NODES, {})
    monkeypatch.setattr(radio, "poll", lambda conf, state: (dict(info=info, nodes=nodes), {}, state))
    with db() as c:
        iid = c.execute("INSERT INTO integrations(profile_id, driver, name, host, secret, options, created) VALUES(?,?,?,?,?,?,?)",
                        (pid, "radio", "Matter", "192.0.2.9", integrations.security.encrypt("{}"), json.dumps({"kind": "matter"}), now())).lastrowid
    s = integrations.poll(iid)
    assert s["devices"] == 5 and s["new"] == 4  # Thread-Netz + 3 Thread-Geräte; das WLAN-Gerät gab es schon
    devs = {d["name"]: d for d in cl.get(f"/api/profiles/{pid}/devices").json()["devices"]}
    assert devs["Thread-Netz"]["uplink"]["device_id"] == ha and devs["Fenster Bad"]["uplink"]["device_name"] == "Eve Systems Eve Energy"
    assert devs["Fenster Bad"]["uplink"]["medium"] == "radio" and devs["Lampe Flur"]["online"] == 0
    assert "Steckdose Büro" not in devs  # per MAC dem vorhandenen Gerät zugeordnet, nicht doppelt
    with db() as c:
        meta = json.loads(c.execute("SELECT data FROM devices WHERE id=?", (known,)).fetchone()["data"])["matter"]
        assert meta["transport"] == "wifi" and meta["model"] == "Smart Plug Mini"
        t = topology.build(c, pid, expanded=["*"])
    door = next(n for n in t["nodes"] if n.get("name") == "Fenster Bad")
    assert door["signal"] == -71 and door["signal_src"] == "Thread"


BRIDGE_NODES = [
    # Bridge (Aggregator) über WLAN, Bezeichnung nur Null-Bytes, dahinter ein Türschloss (eigene Seriennummer, keine MAC)
    {"node_id": 7, "available": True, "attributes": {
        "0/40/1": "SwitchBot", "0/40/3": "SwitchBot Hub Mini", "0/40/5": "\x00" * 32, "0/49/65532": 1,
        "0/51/0": [{"1": True, "4": B64([2, 0, 0x5E, 0, 0x0A, 7]), "5": [B64([192, 0, 2, 70])], "7": 1}],
        "1/29/0": [{"0": 14, "1": 1}], "2/29/0": [{"0": 19, "1": 1}, {"0": 10, "1": 2}],
        "2/57/1": "SwitchBot", "2/57/3": "Lock Pro", "2/57/5": "Haustür", "2/57/15": "FB192C6F0EAA", "2/57/17": True}},
    # Tasmota: meldet sich als Bridge, die Endpunkte beschreiben aber nur die Steckdose selbst (gleiche MAC)
    {"node_id": 8, "available": True, "attributes": {
        "0/40/1": "Tasmota", "0/40/3": "Steckdose", "0/40/5": "Steckdose", "0/49/65532": 4,
        "0/51/0": [{"1": True, "4": B64([2, 0, 0x5E, 0, 0x0A, 8]), "5": [B64([192, 0, 2, 71])], "7": 2}],
        "1/29/0": [{"0": 14, "1": 1}], "2/29/0": [{"0": 266, "1": 2}, {"0": 19, "1": 1}], "3/29/0": [{"0": 770, "1": 2}, {"0": 19, "1": 1}],
        "2/57/3": "Steckdose", "2/57/15": "02:00:5E:00:0A:08", "2/57/18": "02:00:5E:00:0A:08", "2/57/17": True,
        "3/57/3": "Steckdose", "3/57/15": "02:00:5E:00:0A:08", "3/57/18": "02:00:5E:00:0A:08", "3/57/17": True}},
]


def test_parse_matter_bridge():
    info, nodes = radio.parse_matter(BRIDGE_NODES, {})
    by = {n["key"]: n for n in nodes}
    assert info["bridged"] == 1 and info["ip"] == 2 and info["thread"] == 0 and not any(n["role"] == "coordinator" for n in nodes)
    hub, plug, lock = by["matter-7"], by["matter-8"], by["matter-7-2"]
    assert hub["name"] == "SwitchBot SwitchBot Hub Mini" and hub["type"] == "hub"  # keine Null-Bytes, nicht „Steckdose“ wegen „Switch…“
    assert plug["type"] == "plug" and not any(k.startswith("matter-8-") for k in by)  # Tasmota-Endpunkte sind kein eigenes Gerät
    assert lock["name"] == "Haustür" and lock["role"] == "bridged" and lock["parent"] == "matter-7" and lock["online"] and lock["model"] == "Lock Pro"


def test_matter_apply_bridge(monkeypatch):
    cl = login()
    pid = cl.post("/api/profiles", json={"name": "Matter-Bridge"}, headers=H).json()["profile"]["id"]
    hub = cl.post(f"/api/profiles/{pid}/devices", json={"name": "Hub Mini", "type": "iot", "mac": "02:00:5E:00:0A:07"}, headers=H).json()["id"]
    info, nodes = radio.parse_matter(BRIDGE_NODES, {})
    monkeypatch.setattr(radio, "poll", lambda conf, state: (dict(info=info, nodes=nodes), {}, state))
    with db() as c:
        iid = c.execute("INSERT INTO integrations(profile_id, driver, name, host, secret, options, created) VALUES(?,?,?,?,?,?,?)",
                        (pid, "radio", "Matter", "192.0.2.9", integrations.security.encrypt("{}"), json.dumps({"kind": "matter"}), now())).lastrowid
    s = integrations.poll(iid)
    assert s["devices"] == 3 and s["new"] == 2  # Schloss neu, Tasmota neu in den Posteingang; Hub per MAC zugeordnet
    assert integrations.poll(iid)["new"] == 0  # zweiter Abruf legt nichts doppelt an
    devs = {d["name"]: d for d in cl.get(f"/api/profiles/{pid}/devices").json()["devices"]}
    assert devs["Haustür"]["uplink"]["device_id"] == hub and devs["Haustür"]["uplink"]["medium"] == "radio"
