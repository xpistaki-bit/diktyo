"""Funknetze über MQTT (Zigbee2MQTT, Z-Wave JS UI): Auswertung von bridge/devices, Verfügbarkeit, Zustand (LQI) und Netzkarte,
Z-Wave-Knoten; MQTT-Ablauf nachgebildet; Übernahme als Geräte ohne IP, Verbindungsart „radio“, Topologie-Gruppe, Online-Status."""
import json

from app import integrations, topology
from app.db import db, now
from app.drivers import radio
from app.drivers.controller import DriverError
from tests.test_m6 import H, login

COORD, PLUG, SENSOR, LAMP = "0x00124b0000000001", "0x00158d0000000002", "0x00158d0000000003", "0x00178801000000a4"
DEVICES = [
    {"ieee_address": COORD, "type": "Coordinator", "friendly_name": "Coordinator"},
    {"ieee_address": PLUG, "type": "Router", "friendly_name": "Steckdose Flur", "power_source": "Mains (single phase)",
     "definition": {"vendor": "IKEA", "model": "E1603", "description": "TRADFRI control outlet", "exposes": [{"type": "switch"}]}},
    {"ieee_address": SENSOR, "type": "EndDevice", "friendly_name": "keller/Wasser", "power_source": "Battery",
     "definition": {"vendor": "Aqara", "model": "SJCGQ11LM", "description": "Water leak sensor", "exposes": [{"type": "binary", "name": "water_leak"}]}},
    {"ieee_address": LAMP, "type": "Router", "friendly_name": "Lampe Wohnzimmer",
     "definition": {"vendor": "Philips", "model": "9290022166", "description": "Hue white and color ambiance E26/E27", "exposes": [{"type": "light"}]}},
]
NETMAP = {"status": "ok", "data": {"type": "raw", "value": {
    "nodes": [{"ieeeAddr": COORD, "depth": 0}, {"ieeeAddr": PLUG, "depth": 1}, {"ieeeAddr": SENSOR, "depth": 2}, {"ieeeAddr": LAMP, "depth": 1}],
    "links": [{"sourceIeeeAddr": PLUG, "targetIeeeAddr": COORD, "linkquality": 180, "relationship": 1},
              {"sourceIeeeAddr": SENSOR, "targetIeeeAddr": PLUG, "linkquality": 72, "relationship": 1},
              {"sourceIeeeAddr": SENSOR, "targetIeeeAddr": LAMP, "linkquality": 40, "relationship": 2},
              {"sourceIeeeAddr": LAMP, "targetIeeeAddr": COORD, "linkquality": 150, "relationship": 1}]}}}


def test_parse_zigbee_and_zwave():
    info, nodes = radio.parse_zigbee(DEVICES, {"version": "2.1.0", "coordinator": {"type": "zStack3x0"}},
                                     {"Steckdose Flur": "online", "keller/Wasser": {"state": "offline"}}, {"Lampe Wohnzimmer": {"linkquality": 120}}, NETMAP)
    by = {n["key"]: n for n in nodes}
    assert info == dict(kind="zigbee2mqtt", version="2.1.0", coordinator="zStack3x0", devices=4, online=2, mapped=True)
    assert by[COORD]["role"] == "coordinator" and by[COORD]["type"] == "hub" and by[COORD]["name"] == "Zigbee-Koordinator"
    assert by[PLUG]["type"] == "plug" and by[PLUG]["parent"] == COORD and by[PLUG]["lqi"] == 180 and by[PLUG]["online"] is True
    assert by[SENSOR]["type"] == "sensor" and by[SENSOR]["parent"] == PLUG and by[SENSOR]["lqi"] == 72 and by[SENSOR]["online"] is False
    assert by[LAMP]["type"] == "light" and by[LAMP]["lqi"] == 120 and by[LAMP]["online"] is None
    # ohne Netzkarte: alle am Koordinator; mit gemerkter Zuordnung: wie zuletzt
    _, plain = radio.parse_zigbee(DEVICES, {}, {}, {})
    assert {n["parent"] for n in plain if n["role"] != "coordinator"} == {COORD}
    _, again = radio.parse_zigbee(DEVICES, {}, {}, {}, None, {SENSOR: [PLUG, 72]})
    assert next(n for n in again if n["key"] == SENSOR)["parent"] == PLUG
    # Ring in der gemerkten Zuordnung -> an den Koordinator
    _, ring = radio.parse_zigbee(DEVICES, {}, {}, {}, None, {PLUG: [LAMP, 1], LAMP: [PLUG, 1]})
    assert {n["key"]: n["parent"] for n in ring}[PLUG] in (COORD, LAMP) and not all(n["parent"] != COORD for n in ring if n["role"] != "coordinator")

    info, nodes = radio.parse_zwave([
        {"id": 1, "isControllerNode": True, "productLabel": "ZST10-700", "manufacturer": "Zooz", "status": "Alive"},
        {"id": 5, "name": "Thermostat Bad", "productDescription": "Radiator thermostat", "productLabel": "Spirit", "manufacturer": "Eurotronic",
         "status": "Asleep", "isListening": False},
        {"id": 7, "name": "Zwischenstecker", "productDescription": "Smart Plug", "status": "Dead", "isListening": True, "isRouting": True}])
    by = {n["key"]: n for n in nodes}
    assert info["coordinator"] == "ZST10-700" and by["zwave-1"]["role"] == "coordinator"
    assert by["zwave-5"]["type"] == "thermostat" and by["zwave-5"]["online"] is True and by["zwave-5"]["power"] == "Batterie"
    assert by["zwave-7"]["type"] == "plug" and by["zwave-7"]["online"] is False and by["zwave-7"]["parent"] == "zwave-1"


class FakeSession:
    published = []

    def __init__(self, conf):
        import threading
        self.lock = threading.Lock()
        self.msgs = {"zigbee2mqtt/bridge/devices": json.dumps(DEVICES).encode(), "zigbee2mqtt/bridge/info": b'{"version": "2.1.0"}',
                     "zigbee2mqtt/Steckdose Flur/availability": b'{"state": "online"}', "zigbee2mqtt/keller/Wasser/availability": b"offline",
                     "zigbee2mqtt/Lampe Wohnzimmer": b'{"state": "ON", "linkquality": 99}', "zigbee2mqtt/Lampe Wohnzimmer/set": b'{"state": "ON"}'}

    def sub(self, *t):
        pass

    def request(self, topic, payload, response, wait):
        FakeSession.published.append((topic, payload))
        return NETMAP if topic.endswith("networkmap") else {"success": True, "result": []}

    json = radio._Session.json

    def close(self):
        pass


def test_mqtt_flow_and_apply(monkeypatch):
    monkeypatch.setattr(radio, "_Session", FakeSession)
    monkeypatch.setattr(radio, "WAIT_RETAINED", 0)
    res, metrics, st = radio.poll(dict(host="192.0.2.9", map_hours="6"), {})
    assert FakeSession.published[-1][0] == "zigbee2mqtt/bridge/request/networkmap" and st["parents"][SENSOR] == [PLUG, 72] and st["map_ts"]
    assert {n["name"]: n["online"] for n in res["nodes"]}["keller/Wasser"] is False and metrics == {"devices": 4, "online": 2}
    n = len(FakeSession.published)
    radio.poll(dict(host="192.0.2.9", map_hours="6"), st)
    assert len(FakeSession.published) == n  # Netzkarte erst nach 6 Stunden wieder
    # Basisthema falsch -> klare Meldung
    monkeypatch.setattr(FakeSession, "__init__", lambda self, conf: setattr(self, "msgs", {}) or setattr(self, "lock", __import__("threading").Lock()))
    try:
        radio.poll(dict(host="192.0.2.9", topic="z2m"), {})
        raise AssertionError
    except DriverError as ex:
        assert "z2m/bridge/devices" in str(ex)

    # Übernahme
    cl = login("radio@x.de")
    pid = cl.post("/api/profiles", json={"name": "Funk"}, headers=H).json()["profile"]["id"]
    ha = cl.post(f"/api/profiles/{pid}/devices", json={"name": "Home Assistant", "type": "server", "ips": [{"address": "192.0.2.9"}]}, headers=H).json()["id"]
    _, nodes = radio.parse_zigbee(DEVICES, {"coordinator": {"type": "zStack3x0"}}, {"Steckdose Flur": "online", "keller/Wasser": "offline"},
                                  {"Lampe Wohnzimmer": {"linkquality": 120}}, NETMAP)
    payload = {"res": dict(info=dict(kind="zigbee2mqtt", version="2.1.0", coordinator="zStack3x0", devices=4, online=1, mapped=True), nodes=nodes)}
    monkeypatch.setattr(radio, "poll", lambda conf, state: (payload["res"], {}, state))
    with db() as c:
        iid = c.execute("INSERT INTO integrations(profile_id, driver, name, host, secret, options, created) VALUES(?,?,?,?,?,?,?)",
                        (pid, "radio", "Zigbee", "192.0.2.9", integrations.security.encrypt("{}"), json.dumps({"kind": "zigbee2mqtt"}), now())).lastrowid
    s = integrations.poll(iid)
    assert s["devices"] == 4 and s["new"] == 4 and s["links"] == 4
    devs = {d["name"]: d for d in cl.get(f"/api/profiles/{pid}/devices").json()["devices"]}
    assert devs["Zigbee-Koordinator"]["type"] == "hub" and devs["Steckdose Flur"]["status"] == "confirmed" and devs["keller/Wasser"]["online"] == 0
    assert devs["keller/Wasser"]["uplink"]["device_name"] == "Steckdose Flur" and devs["keller/Wasser"]["uplink"]["medium"] == "radio"
    assert devs["Zigbee-Koordinator"]["uplink"]["device_id"] == ha and devs["Zigbee-Koordinator"]["uplink"]["medium"] == "virtual"
    assert devs["Lampe Wohnzimmer"]["manufacturer"] == "Philips"
    with db() as c:
        assert c.execute("SELECT COUNT(*) FROM events WHERE profile_id=? AND kind='new_device'", (pid,)).fetchone()[0] == 0  # erster Abruf
        t = topology.build(c, pid)
    lamp = next(x for x in t["nodes"] if x.get("name") == "Lampe Wohnzimmer")
    assert lamp["lqi"] == 120
    # neues Gerät beim zweiten Abruf -> Meldung; kein doppeltes Anlegen
    payload["res"]["nodes"] = nodes + [dict(nodes[1], key="0x00158d00000000ff", name="Neuer Taster", parent=COORD)]
    s = integrations.poll(iid)
    assert s["new"] == 1
    with db() as c:
        assert c.execute("SELECT COUNT(*) FROM events WHERE profile_id=? AND kind='new_device'", (pid,)).fetchone()[0] == 1
        assert c.execute("SELECT COUNT(*) FROM devices WHERE profile_id=? AND json_extract(data,'$.radio.integration')=?", (pid, iid)).fetchone()[0] == 5
