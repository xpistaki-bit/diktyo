"""Ubiquiti EdgeRouter (EdgeOS-Web-API) und Synology Router (SRM-Web-API) gegen nachgebildete Geräte."""
import json
import urllib.parse

import httpx
import pytest

from app import integrations
from app.db import db, now
from app.drivers import edgeos, srm
from app.drivers.controller import DriverError
from tests.test_m6 import H, login

REAL = httpx.Client


def _edge(monkeypatch, pw="geheim"):
    calls = []

    def handler(req):
        calls.append(req.url.path)
        if req.url.path == "/" and req.method == "POST":
            f = dict(urllib.parse.parse_qsl(req.content.decode()))
            if f.get("password") != pw:
                return httpx.Response(200, text="<html>login</html>", headers={"set-cookie": "PHPSESSID=abc; path=/"})
            return httpx.Response(200, text="<script>EDGE.DeviceModel = 'ER-X';</script>",
                                  headers=[("set-cookie", "PHPSESSID=s3ss; path=/"), ("set-cookie", "beaker.session.id=s3ss; path=/"), ("set-cookie", "X-CSRF-TOKEN=tok; path=/")])
        if req.url.path.startswith("/api/"):
            assert req.headers.get("x-csrf-token") == "tok"
        if req.url.path == "/api/edge/get.json":
            return httpx.Response(200, json={"success": True, "GET": {
                "system": {"host-name": "edge"},
                "interfaces": {"ethernet": {"eth0": {"address": ["dhcp"], "description": "WAN"}, "eth1": {"address": ["192.0.2.1/24"], "description": "LAN"}, "eth10": {}}},
                "service": {"dhcp-server": {"shared-network-name": {"LAN": {"subnet": {"192.0.2.0/24": {"static-mapping": {
                    "nas": {"ip-address": "192.0.2.5", "mac-address": "02:00:00:00:00:05"}, "drucker": {"ip-address": "192.0.2.6", "mac-address": "02:00:00:00:00:06"}}}}}}}}}})
        if req.url.path == "/api/edge/data.json":
            if req.url.params["data"] == "dhcp_leases":
                return httpx.Response(200, json={"success": "1", "output": {"dhcp-server-leases": {"LAN": {
                    "192.0.2.50": {"mac": "02:00:00:00:00:50", "client-hostname": "laptop", "expiration": "2026/12/16 10:00:00"},
                    "192.0.2.5": {"mac": "02:00:00:00:00:05", "client-hostname": "?"}}}}})
            return httpx.Response(200, json={"success": "1", "output": {"sw_ver": "v2.0.9-hotfix.7", "fw-latest": {"state": "can-upgrade", "version": "v2.0.9-hotfix.8"}}})
        if req.url.path == "/logout":
            return httpx.Response(200, text="bye")
        return httpx.Response(404)

    monkeypatch.setattr(edgeos.httpx, "Client", lambda **kw: REAL(transport=httpx.MockTransport(handler), **{k: v for k, v in kw.items() if k != "verify"}))
    return calls


def test_edgeos_poll(monkeypatch):
    calls = _edge(monkeypatch)
    res, m, _ = edgeos.poll({"host": "192.0.2.1", "username": "ubnt", "password": "geheim"}, {})
    assert calls[-1] == "/logout" and res["info"] == {"name": "edge", "model": "ER-X", "vendor": "Ubiquiti", "version": "v2.0.9-hotfix.7"}
    by = {c["mac"]: c for c in res["clients"]}
    assert by["02:00:00:00:00:50"]["name"] == "laptop" and by["02:00:00:00:00:50"]["online"]
    assert by["02:00:00:00:00:05"]["name"] == "" and by["02:00:00:00:00:05"]["online"]          # Lease geht vor fester Zuordnung
    assert by["02:00:00:00:00:06"]["name"] == "drucker" and not by["02:00:00:00:00:06"]["online"]
    assert [p["iface"] for p in res["ports"]] == ["eth0", "eth1", "eth10"] and res["wan"] == {"iface": "eth0"}
    assert res["firmware"] == {"installed": "v2.0.9-hotfix.7", "latest": "v2.0.9-hotfix.8", "update": True} and m == {"clients": 2}


def test_edgeos_wrong_password(monkeypatch):
    _edge(monkeypatch, pw="anders")
    with pytest.raises(DriverError, match="abgelehnt"):
        edgeos.poll({"host": "192.0.2.1", "password": "geheim"}, {})


def _srm(monkeypatch, code=None):
    def handler(req):
        p = dict(req.url.params)
        if p["api"] == "SYNO.API.Auth":
            if p["method"] == "Logout":
                return httpx.Response(200, json={"success": True})
            if code:
                return httpx.Response(200, json={"success": False, "error": {"code": code}})
            assert p["account"] == "admin" and p["passwd"] == "geheim" and p["format"] == "sid"
            return httpx.Response(200, json={"success": True, "data": {"sid": "S1D"}})
        assert req.headers.get("cookie") == "id=S1D" and req.url.port == 8001
        if p["api"] == "SYNO.Core.Network.NSM.Device":
            return httpx.Response(200, json={"success": True, "data": {"devices": [
                {"mac": "02:00:00:00:00:71", "hostname": "Handy", "ip_addr": "192.0.2.71", "is_online": True, "is_wireless": True, "band": "5G", "signalstrength": 78, "mesh_node_id": 1},
                {"mac": "02:00:00:00:00:72", "hostname": "TV", "ip_addr": "192.0.2.72", "is_online": True, "connection": "ethernet", "mesh_node_id": 0},
                {"mac": "02:00:00:00:00:73", "hostname": "Gast", "ip_addr": "192.0.2.73", "is_online": False, "is_wireless": True, "band": "2.4G", "is_guest": True}]}})
        if p["api"] == "SYNO.Mesh.Node.List":
            return httpx.Response(200, json={"success": True, "data": {"nodes": [
                {"node_id": 0, "name": "Router", "model": "RT6600ax", "mac": "02:00:00:00:01:00", "status": "online", "firmware_ver": "SRM 1.3.1-9346", "role": "root"},
                {"node_id": 1, "name": "Flur", "model": "WRX560", "mac": "02:00:00:00:01:01", "ip": "192.0.2.2", "status": "online", "connected_dev": "wireless"}]}})
        if p["api"] == "SYNO.Mesh.Network.WANStatus":
            return httpx.Response(200, json={"success": True, "data": {"wan_connected": True, "conn_status": "connected"}})
        return httpx.Response(200, json={"success": False, "error": {"code": 102}})

    monkeypatch.setattr(srm.httpx, "Client", lambda **kw: REAL(transport=httpx.MockTransport(handler), **{k: v for k, v in kw.items() if k != "verify"}))


def test_srm_poll(monkeypatch):
    _srm(monkeypatch)
    res, m, _ = srm.poll({"host": "192.0.2.1", "username": "admin", "password": "geheim"}, {})
    assert res["info"]["model"] == "RT6600ax" and res["info"]["vendor"] == "Synology" and res["firmware"]["installed"].startswith("SRM 1.3")
    assert [n["name"] for n in res["nodes"]] == ["Flur"] and res["nodes"][0]["level"] == 1 and not res["nodes"][0]["wired_backhaul"]
    by = {c["name"]: c for c in res["clients"]}
    assert by["Handy"]["band"] == "5 GHz" and by["Handy"]["parent_ap"] == "02:00:00:00:01:01" and by["Handy"]["signal"] == "78 %"
    assert by["TV"]["medium"] == "lan" and by["TV"]["parent_ap"] == "" and by["Gast"]["guest"] and not by["Gast"]["online"]
    assert res["wan"] == {"connected": True} and m == {"clients": 2}


def test_srm_login_errors(monkeypatch):
    _srm(monkeypatch, code=403)
    with pytest.raises(DriverError, match="2-Schritt"):
        srm.poll({"host": "192.0.2.1", "password": "geheim"}, {})
    _srm(monkeypatch, code=400)
    with pytest.raises(DriverError, match="abgelehnt"):
        srm.poll({"host": "192.0.2.1", "password": "x"}, {})


def test_edgeos_and_srm_apply(monkeypatch):
    cl = login("edge@x.de")
    pid = cl.post("/api/profiles", json={"name": "Edge"}, headers=H).json()["profile"]["id"]
    with db() as c:
        ids = [c.execute("""INSERT INTO integrations(profile_id, driver, name, host, username, secret, options, created) VALUES(?,?,?,?,?,?,?,?)""",
                         (pid, d, d, h, u, integrations.security.encrypt(json.dumps({"password": "geheim"})), json.dumps({}), now())).lastrowid
               for d, u, h in (("edgeos", "ubnt", "192.0.2.1"), ("srm", "admin", "192.0.2.3"))]
    _edge(monkeypatch)   # beide Treiber nutzen dasselbe httpx-Modul: Nachbildung je Abfrage setzen
    s1 = integrations.poll(ids[0])
    _srm(monkeypatch)
    s2 = integrations.poll(ids[1])
    assert s1["device_id"] and s1["new"] >= 1 and s2["device_id"] and s2["nodes"] == 1
    devs = cl.get(f"/api/profiles/{pid}/devices").json()
    devs = devs.get("devices", devs) if isinstance(devs, dict) else devs
    by = {d["name"]: d for d in devs}
    assert by["edge"]["manufacturer"] == "Ubiquiti" and by["RT6600ax"]["manufacturer"] == "Synology" and by["Flur"]["type"] == "mesh"
