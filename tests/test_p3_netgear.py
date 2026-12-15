"""Netgear-Router / Orbi gegen eine nachgebildete SOAP-Schnittstelle: Port-Suche, Anmeldung (neu und alt), Geräteliste
(GetAttachDevice2 und alte „@;“-Liste), Satelliten mit Uplink, Firmware-Hinweis, Signal in der Topologie."""
import json
import re

import httpx

from app import integrations
from app.db import db, now
from app.drivers import netgear
from app.drivers.controller import DriverError
from tests.test_m6 import H, login

REAL_CLIENT = httpx.Client
S = {"old": False, "logged_in": False, "ports": []}


def env(body, code="000"):
    return httpx.Response(200, text=f'<?xml version="1.0"?><soap-env:Envelope xmlns:soap-env="http://schemas.xmlsoap.org/soap/envelope/">'
                                    f'<soap-env:Body><m:Resp>{body}</m:Resp><ResponseCode>{code}</ResponseCode></soap-env:Body></soap-env:Envelope>')


def handler(req):
    S["ports"].append(req.url.port or (443 if req.url.scheme == "https" else 80))
    if req.url.port == 5000:
        raise httpx.ConnectError("refused")
    act = req.headers["SOAPAction"].split("#")[1]
    body = req.content.decode()
    if act == "SOAPLogin":
        if S["old"]:
            return env("", "401")
        ok = "<Password>geheim&amp;1</Password>" in body
        S["logged_in"] = ok
        return env("", "000" if ok else "401")
    if act == "Authenticate":
        ok = "<NewPassword>geheim&amp;1</NewPassword>" in body
        S["logged_in"] = ok
        return env("", "000" if ok else "401")
    if act == "GetInfo":
        return env("<ModelName>RBR750</ModelName><Description>Orbi</Description><SerialNumber>5XY</SerialNumber><Firmwareversion>V7.2.6.21</Firmwareversion>"
                   "<DeviceMode>0</DeviceMode><DeviceName>Orbi &amp; Co</DeviceName>", "000" if S["logged_in"] or True else "401")
    if not S["logged_in"]:
        return env("", "401")
    if act == "GetAttachDevice2":
        if S["old"]:
            return env("", "501")
        return env("<NewAttachDevice>"
                   "<Device><IP>192.0.2.30</IP><Name>Laptop</Name><MAC>aa:bb:cc:00:00:01</MAC><ConnectionType>5GHz</ConnectionType><SSID>Heim</SSID>"
                   "<Linkspeed>866</Linkspeed><SignalStrength>72</SignalStrength><AllowOrBlock>Allow</AllowOrBlock><ConnAPMAC>02:00:00:00:00:51</ConnAPMAC></Device>"
                   "<Device><IP>192.0.2.31</IP><Name>NAS</Name><MAC>AA-BB-CC-00-00-02</MAC><ConnectionType>wired</ConnectionType><SSID></SSID>"
                   "<Linkspeed></Linkspeed><SignalStrength>100</SignalStrength><AllowOrBlock>Allow</AllowOrBlock></Device>"
                   "<Device><IP>192.0.2.32</IP><Name>Gast-Handy</Name><MAC>aa:bb:cc:00:00:03</MAC><ConnectionType>2.4GHz</ConnectionType><SSID>Heim-Gast</SSID>"
                   "<Linkspeed>72</Linkspeed><SignalStrength>40</SignalStrength><AllowOrBlock>Block</AllowOrBlock></Device>"
                   "</NewAttachDevice>")
    if act == "GetAttachDevice":
        return env("<NewAttachDevice>2@1;192.0.2.30;Laptop;AA:BB:CC:00:00:01;wireless;866;72;Allow@2;192.0.2.31;NAS;AA:BB:CC:00:00:02;wired;;;Allow</NewAttachDevice>")
    if act == "GetCurrentSatellites":
        if S["old"]:
            return env("", "501")
        return env("<CurrentSatellites><Satellite><IP>192.0.2.51</IP><MAC>02:00:00:00:00:50</MAC><DeviceName>Orbi Keller</DeviceName><ModelName>RBS750</ModelName>"
                   "<SerialNumber>6AB</SerialNumber><FirmwareVersion>V7.2.6.21</FirmwareVersion><BackhaulConnectionType>wireless</BackhaulConnectionType></Satellite>"
                   "</CurrentSatellites>")
    if act == "CheckNewFirmware":
        return env("<CurrentVersion>V7.2.6.21</CurrentVersion><NewVersion>V7.2.8.2</NewVersion>")
    return env("", "501")


def _mock(monkeypatch):
    def make(*a, **kw):
        kw.pop("verify", None)
        return REAL_CLIENT(*a, transport=httpx.MockTransport(handler), **kw)
    monkeypatch.setattr(netgear.httpx, "Client", make)


def test_netgear_poll(monkeypatch):
    _mock(monkeypatch)
    S.update(old=False, ports=[])
    try:
        netgear.poll(dict(host="192.0.2.1", password="falsch"), {})
        raise AssertionError
    except DriverError as ex:
        assert "Passwort falsch" in str(ex)
    res, metrics, _ = netgear.poll(dict(host="192.0.2.1", password="geheim&1"), {})
    assert S["ports"][0] == 5000 and 80 in S["ports"]  # 5000 verweigert -> 80
    assert res["info"]["model"] == "RBR750" and res["info"]["firmware"] == "7.2.6.21" and res["info"]["name"] == "Orbi & Co"
    assert res["firmware"] == dict(installed="7.2.6.21", latest="7.2.8.2", update=True)
    lap, nas, gast = res["clients"]
    assert lap["mac"] == "AA:BB:CC:00:00:01" and lap["medium"] == "wlan" and lap["band"] == "5 GHz" and lap["parent_ap"] == "02:00:00:00:00:51"
    assert nas["mac"] == "AA:BB:CC:00:00:02" and nas["medium"] == "lan" and nas["signal"] == ""
    assert gast["blocked"] and gast["guest"] and gast["band"] == "2.4 GHz"
    assert res["nodes"][0]["name"] == "Orbi Keller" and not res["nodes"][0]["wired_backhaul"]
    assert metrics == {"clients": 3}
    assert integrations.client_signal(res)["AA:BB:CC:00:00:01"] < 0  # Prozent -> dBm


def test_netgear_old_firmware(monkeypatch):
    _mock(monkeypatch)
    S.update(old=True, ports=[])
    res, _, _ = netgear.poll(dict(host="192.0.2.1", port="80", password="geheim&1"), {})
    assert S["ports"][0] == 80
    assert [c["name"] for c in res["clients"]] == ["Laptop", "NAS"] and res["clients"][0]["medium"] == "wlan" and res["clients"][1]["medium"] == "lan"
    assert res["nodes"] == []


def test_netgear_apply(monkeypatch):
    _mock(monkeypatch)
    S.update(old=False, ports=[])
    cl = login("netgear@x.de")
    pid = cl.post("/api/profiles", json={"name": "Orbi"}, headers=H).json()["profile"]["id"]
    with db() as c:
        iid = c.execute("""INSERT INTO integrations(profile_id, driver, name, host, username, secret, options, created) VALUES(?,?,?,?,?,?,?,?)""",
                        (pid, "netgear", "Orbi", "192.0.2.1", "admin", integrations.security.encrypt(json.dumps({"password": "geheim&1"})),
                         json.dumps({}), now())).lastrowid
    s = integrations.poll(iid)
    assert s["device_id"] and s["nodes"] == 1 and s["new"] >= 3
    devs = cl.get(f"/api/profiles/{pid}/devices").json()
    devs = devs.get("devices", devs) if isinstance(devs, dict) else devs
    by = {d["name"]: d for d in devs}
    assert by["RBR750"]["manufacturer"].upper() == "NETGEAR" and by["Orbi Keller"]["type"] == "mesh"
    with db() as c:
        fw = json.loads(c.execute("SELECT data FROM devices WHERE id=?", (s["device_id"],)).fetchone()["data"]).get("firmware") or {}
        sat = json.loads(c.execute("SELECT data FROM devices WHERE id=?", (by["Orbi Keller"]["id"],)).fetchone()["data"]).get("firmware") or {}
    assert fw.get("update") and sat.get("latest") == "" and sat.get("installed") == "7.2.6.21"  # anderes Modell -> kein Update-Schluss
    view = cl.get(f"/api/profiles/{pid}/integrations").json()
    view = view.get("integrations", view) if isinstance(view, dict) else view
    r = next(x for x in view if x["id"] == iid)["result"]
    assert r["online"] == 3 and r["wlan"] == 2 and r["bands"] == {"2.4 GHz": 1, "5 GHz": 1} and r["blocked"] == 1
    assert re.match(r"^\d", r["info"]["firmware"])
