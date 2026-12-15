"""Kameras über ONVIF gegen nachgebildete Kameras: Digest-Anmeldung in Kamerazeit, Geräteinfo, MAC, Kanäle, Übernahme."""
import base64
import datetime as dt
import hashlib
import json
import re

import httpx
import pytest

from app import integrations
from app.db import db, now
from app.drivers import onvif
from app.drivers.controller import DriverError
from tests.test_m6 import H, login

REAL = httpx.Client
SKEW = dt.timedelta(minutes=-7)   # Kamera-Uhr geht 7 Minuten nach


def env(body):
    return f'<?xml version="1.0"?><SOAP-ENV:Envelope xmlns:SOAP-ENV="http://www.w3.org/2003/05/soap-envelope" xmlns:tds="x" xmlns:tt="y" xmlns:trt="z"><SOAP-ENV:Body>{body}</SOAP-ENV:Body></SOAP-ENV:Envelope>'


def cam(pw="geheim", channels=1, model="RLC-810A", maker="Reolink", mac="ec:71:db:00:00:01"):
    def handler(req):
        body = req.content.decode()
        if "GetSystemDateAndTime" in body:
            t = dt.datetime.now(dt.timezone.utc) + SKEW
            return httpx.Response(200, text=env(f"<tds:GetSystemDateAndTimeResponse><tds:SystemDateAndTime><tt:UTCDateTime><tt:Time><tt:Hour>{t.hour}</tt:Hour>"
                                                f"<tt:Minute>{t.minute}</tt:Minute><tt:Second>{t.second}</tt:Second></tt:Time><tt:Date><tt:Year>{t.year}</tt:Year>"
                                                f"<tt:Month>{t.month}</tt:Month><tt:Day>{t.day}</tt:Day></tt:Date></tt:UTCDateTime></tds:SystemDateAndTime></tds:GetSystemDateAndTimeResponse>"))
        nonce = base64.b64decode(re.search(r"<wsse:Nonce[^>]*>([^<]+)<", body).group(1))
        created = re.search(r"<wsu:Created>([^<]+)<", body).group(1)
        digest = re.search(r"<wsse:Password[^>]*>([^<]+)<", body).group(1)
        want = base64.b64encode(hashlib.sha1(nonce + created.encode() + pw.encode()).digest()).decode()
        ts = dt.datetime.strptime(created, "%Y-%m-%dT%H:%M:%S.000Z").replace(tzinfo=dt.timezone.utc)
        if digest != want or abs((ts - (dt.datetime.now(dt.timezone.utc) + SKEW)).total_seconds()) > 5:
            return httpx.Response(400, text=env("<SOAP-ENV:Fault><SOAP-ENV:Code><SOAP-ENV:Subcode><SOAP-ENV:Value>ter:NotAuthorized</SOAP-ENV:Value></SOAP-ENV:Subcode></SOAP-ENV:Code></SOAP-ENV:Fault>"))
        if "GetDeviceInformation" in body:
            return httpx.Response(200, text=env(f"<tds:GetDeviceInformationResponse><tds:Manufacturer>{maker}</tds:Manufacturer><tds:Model>{model}</tds:Model>"
                                                "<tds:FirmwareVersion>v3.1.0.2368_23062700</tds:FirmwareVersion><tds:SerialNumber>SN0001</tds:SerialNumber>"
                                                "<tds:HardwareId>IPC_523128M8MP</tds:HardwareId></tds:GetDeviceInformationResponse>"))
        if "GetNetworkInterfaces" in body:
            return httpx.Response(200, text=env(f'<tds:GetNetworkInterfacesResponse><tds:NetworkInterfaces token="eth0"><tt:Info><tt:Name>eth0</tt:Name><tt:HwAddress>{mac}</tt:HwAddress></tt:Info></tds:NetworkInterfaces></tds:GetNetworkInterfacesResponse>'))
        if "GetHostname" in body:
            return httpx.Response(200, text=env("<tds:GetHostnameResponse><tds:HostnameInformation><tt:FromDHCP>false</tt:FromDHCP><tt:Name>Einfahrt</tt:Name></tds:HostnameInformation></tds:GetHostnameResponse>"))
        if "GetCapabilities" in body:
            return httpx.Response(200, text=env("<tds:GetCapabilitiesResponse><tds:Capabilities><tt:Media><tt:XAddr>http://10.9.9.9/onvif/Media</tt:XAddr></tt:Media></tds:Capabilities></tds:GetCapabilitiesResponse>"))
        if "GetVideoSources" in body:
            assert req.url.host != "10.9.9.9"  # Adresse aus der Antwort wird auf die bekannte Adresse umgeschrieben
            return httpx.Response(200, text=env("<trt:GetVideoSourcesResponse>" + "".join(f'<trt:VideoSources token="v{i}"><tt:Framerate>25</tt:Framerate></trt:VideoSources>' for i in range(channels)) + "</trt:GetVideoSourcesResponse>"))
        return httpx.Response(500)
    return handler


def _mock(monkeypatch, routes):
    def handler(req):
        h = routes.get((req.url.host, req.url.port or 80))
        if not h:
            raise httpx.ConnectTimeout("timeout", request=req)
        return h(req)
    monkeypatch.setattr(onvif.httpx, "Client", lambda **kw: REAL(transport=httpx.MockTransport(handler), **kw))


def test_targets_and_vals():
    assert onvif.targets("192.0.2.5, 192.0.2.6:8000;192.0.2.5\nhttp://192.0.2.7/") == [("192.0.2.5", 80), ("192.0.2.6", 8000), ("192.0.2.7", 80)]
    assert onvif.vals("<a:X>1</a:X><X attr='y'>2</X><b:XY>3</b:XY>", "X") == ["1", "2"]
    assert onvif.vendor("HIKVISION", "DS-2CD2143G2") == "Hikvision" and onvif.vendor("Acme Cams") == "Acme Cams"


def test_onvif_poll_with_skew_and_nvr(monkeypatch):
    _mock(monkeypatch, {("192.0.2.60", 8000): cam(), ("192.0.2.61", 80): cam(channels=8, model="DS-7608NI", maker="HIKVISION", mac="44:19:b6:00:00:02")})
    res, m, _ = onvif.poll({"host": "192.0.2.60:8000, 192.0.2.61, 192.0.2.62", "username": "admin", "password": "geheim"}, {})
    a, b = res["devices"]
    assert a["vendor"] == "Reolink" and a["model"] == "RLC-810A" and a["mac"] == "EC:71:DB:00:00:01" and a["hostname"] == "Einfahrt" and a["channels"] == 1
    assert a["firmware"]["installed"].startswith("v3.1") and -430 < a["drift_s"] < -410
    assert b["vendor"] == "Hikvision" and b["channels"] == 8
    assert res["errors"] == [{"ip": "192.0.2.62", "port": 80, "error": "nicht erreichbar (ConnectTimeout)"}] and m == {"cameras": 2, "channels": 9}


def test_onvif_wrong_password(monkeypatch):
    _mock(monkeypatch, {("192.0.2.60", 80): cam(pw="anders")})
    with pytest.raises(DriverError, match="Anmeldung abgelehnt"):
        onvif.poll({"host": "192.0.2.60", "password": "geheim"}, {})
    with pytest.raises(DriverError, match="Adresse"):
        onvif.poll({"host": " "}, {})


def test_onvif_apply(monkeypatch):
    _mock(monkeypatch, {("192.0.2.60", 8000): cam()})
    cl = login("onvif@x.de")
    pid = cl.post("/api/profiles", json={"name": "Kameras"}, headers=H).json()["profile"]["id"]
    with db() as c:
        iid = c.execute("""INSERT INTO integrations(profile_id, driver, name, host, username, secret, options, created) VALUES(?,?,?,?,?,?,?,?)""",
                        (pid, "onvif", "Kameras", "192.0.2.60:8000", "admin", integrations.security.encrypt(json.dumps({"password": "geheim"})), json.dumps({}), now())).lastrowid
    s = integrations.poll(iid)
    assert s["cameras"] == 1 and s["new"] == 1
    integrations.poll(iid)   # zweite Abfrage legt nichts doppelt an
    devs = cl.get(f"/api/profiles/{pid}/devices").json()
    devs = devs.get("devices", devs) if isinstance(devs, dict) else devs
    cams = [d for d in devs if d["type"] == "camera"]
    assert len(cams) == 1 and cams[0]["name"] == "Einfahrt" and cams[0]["manufacturer"] == "Reolink"
    with db() as c:
        data = json.loads(c.execute("SELECT data FROM devices WHERE id=?", (cams[0]["id"],)).fetchone()["data"])
    assert data["camera"]["serial"] == "SN0001" and data["firmware"]["installed"].startswith("v3.1")
    view = cl.get(f"/api/profiles/{pid}/integrations").json()
    view = view.get("integrations", view) if isinstance(view, dict) else view
    r = next(x for x in view if x["id"] == iid)["result"]
    assert r["devices"][0]["model"] == "RLC-810A" and r["errors"] == []
