"""pfSense über das REST-API-Paket (pfrest v2) gegen nachgebildete Antworten: Anmeldung (API-Schlüssel, Basic),
Schnittstellen mit Rate, WAN, Gateways, Clients aus Leases und ARP, Portfreigaben, Fehler ohne Paket; Gerät und Portfreigaben."""
import json

import httpx
import pytest

from app import integrations
from app.db import db, now
from app.drivers import pfsense
from app.drivers.controller import DriverError
from tests.test_m6 import H, login

REAL_CLIENT = httpx.Client
P = {"in": 1_000_000, "auth": []}


def ok(data):
    return httpx.Response(200, json={"code": 200, "status": "ok", "response_id": "SUCCESS", "message": "", "data": data})


def handler(req):
    key, basic = req.headers.get("x-api-key"), req.headers.get("authorization")
    P["auth"].append(key or basic)
    if key != "KEY1" and not (basic or "").startswith("Basic "):
        return httpx.Response(401, json={"code": 401, "status": "unauthorized", "message": "Authentication failed", "data": []})
    p = req.url.path.removeprefix("/api/v2/")
    if p == "system/version":
        return ok({"version": "2.8.1-RELEASE", "base": "15.0", "patch": "0"})
    if p == "status/system":
        return ok({"platform": "Netgate 4200", "serial": "NG42", "uptime": "3 Days 04 Hours 10 Minutes", "cpu_usage": 7.4, "mem_usage": 31.2, "temp_c": 48.5})
    if p == "system/hostname":
        return ok({"hostname": "fw", "domain": "home.arpa"})
    if p == "status/interfaces":
        return ok([{"name": "wan", "descr": "WAN", "hwif": "igc0", "macaddr": "02:00:00:00:01:00", "enable": True, "status": "up", "ipaddr": "198.51.100.2",
                    "inbytes": P["in"], "outbytes": 500_000},
                   {"name": "lan", "descr": "LAN", "hwif": "igc1", "macaddr": "02:00:00:00:01:01", "enable": True, "status": "up", "ipaddr": "192.0.2.1",
                    "inbytes": 10, "outbytes": 10},
                   {"name": "opt1", "descr": "IOT", "hwif": "igc2", "macaddr": "02:00:00:00:01:02", "enable": False, "status": "no carrier", "ipaddr": ""}])
    if p == "status/gateways":
        return ok([{"name": "WAN_DHCP", "srcip": "198.51.100.2", "monitorip": "198.51.100.1", "delay": "4.2ms", "stddev": "0.3ms", "loss": "0.0%", "status": "online"},
                   {"name": "WAN_LTE", "monitorip": "203.0.113.1", "delay": "0.0ms", "loss": "100.0%", "status": "down"}])
    if p == "status/dhcp_server/leases":
        return ok([{"ip": "192.0.2.50", "mac": "aa:bb:cc:00:00:10", "hostname": "laptop", "if": "lan", "active_status": "active", "online_status": "active/online"},
                   {"ip": "192.0.2.51", "mac": "aa:bb:cc:00:00:11", "hostname": "alt", "if": "lan", "active_status": "expired", "online_status": "idle/offline"},
                   {"ip": "192.0.2.52", "mac": "aa:bb:cc:00:00:12", "hostname": "drucker", "if": "lan", "active_status": "static", "online_status": "idle/offline"}])
    if p == "diagnostics/arp_table":
        return ok([{"ip_address": "192.0.2.60", "mac_address": "aa:bb:cc:00:00:20", "hostname": "?", "interface": "igc1", "permanent": False},
                   {"ip_address": "192.0.2.1", "mac_address": "02:00:00:00:01:01", "hostname": "fw", "interface": "igc1", "permanent": True},
                   {"ip_address": "192.0.2.52", "mac_address": "aa:bb:cc:00:00:12", "hostname": "drucker.home.arpa", "interface": "igc1", "permanent": False}])
    if p == "firewall/nat/port_forwards":
        return ok([{"interface": "wan", "protocol": "tcp", "source": "any", "destination": "wan:ip", "destination_port": "443", "target": "192.0.2.50",
                    "local_port": "8443", "disabled": False, "descr": "Web"},
                   {"interface": "wan", "protocol": "udp", "source": "any", "destination_port": "51820", "target": "192.0.2.60", "local_port": "51820",
                    "disabled": True, "descr": "WireGuard alt"}])
    return httpx.Response(404, json={"code": 404, "status": "not found", "message": "Endpoint not found", "data": []})


def _mock(monkeypatch, h=handler):
    monkeypatch.setattr(pfsense.httpx, "Client", lambda *a, **kw: REAL_CLIENT(*a, transport=httpx.MockTransport(h), **{k: v for k, v in kw.items() if k != "verify"}))


def test_pfsense_poll(monkeypatch):
    _mock(monkeypatch)
    with pytest.raises(DriverError, match="API-Schlüssel bzw. Benutzer/Passwort falsch"):
        pfsense.poll(dict(host="192.0.2.1", password="falsch"), {})
    P["in"] = 1_000_000
    res, metrics, st = pfsense.poll(dict(host="192.0.2.1", password="KEY1"), {})
    i = res["info"]
    assert (i["name"], i["model"], i["version"], i["cpu"], i["temp"]) == ("fw.home.arpa", "Netgate 4200", "2.8.1", 7, 48.5)
    assert i["uptime"] == 3 * 86400 + 4 * 3600 + 600 and pfsense.uptime_s("unbekannt") == "unbekannt"
    assert [p["oper"] for p in res["ports"]] == ["up", "up", "down"] and res["ports"][2]["admin"] == "down" and res["ports"][0]["name"] == "WAN (igc0)"
    assert res["wan"]["connected"] and res["wan"]["rx_bps"] is None
    gw = {g["name"]: g for g in res["gateways"]}
    assert gw["WAN_DHCP"]["ok"] and gw["WAN_DHCP"]["delay"] == 4.2 and not gw["WAN_LTE"]["ok"] and gw["WAN_LTE"]["loss"] == 100.0
    cl = {c["mac"]: c for c in res["clients"]}
    assert set(cl) == {"AA:BB:CC:00:00:10", "AA:BB:CC:00:00:12", "AA:BB:CC:00:00:20"}  # abgelaufen und eigene MAC fehlen
    assert cl["AA:BB:CC:00:00:12"]["online"] and cl["AA:BB:CC:00:00:12"]["name"] == "drucker"  # statisch, aber in ARP -> online
    assert cl["AA:BB:CC:00:00:20"]["name"] == ""
    fw = res["forwards"]
    assert len(fw) == 2 and fw[0]["ip"] == "192.0.2.50" and fw[0]["enabled"] and not fw[1]["enabled"]
    assert metrics["gw:WAN_DHCP:ms"] == 4.2
    # zweite Abfrage: Rate aus dem Zählerstand
    P["in"] = 1_000_000 + 125_000
    st["counters"]["wan"] = (1_000_000, 500_000, st["counters"]["wan"][2] - 1)
    res2, m2, _ = pfsense.poll(dict(host="192.0.2.1", password="KEY1"), st)
    assert res2["wan"]["rx_bps"] and m2["wan:rx"] > 0
    # Basic-Auth, wenn ein Benutzer eingetragen ist
    P["auth"].clear()
    pfsense.poll(dict(host="192.0.2.1", username="diktyo", password="pw"), {})
    assert P["auth"][0].startswith("Basic ")


def test_pfsense_without_package(monkeypatch):
    _mock(monkeypatch, lambda r: httpx.Response(404, text="<html>404 Not Found</html>"))
    with pytest.raises(DriverError, match="pfSense-pkg-RESTAPI"):
        pfsense.poll(dict(host="192.0.2.1", password="KEY1"), {})


def test_pfsense_apply(monkeypatch):
    _mock(monkeypatch)
    cl = login("pfsense@x.de")
    pid = cl.post("/api/profiles", json={"name": "pfSense"}, headers=H).json()["profile"]["id"]
    with db() as c:
        iid = c.execute("""INSERT INTO integrations(profile_id, driver, name, host, username, secret, options, created) VALUES(?,?,?,?,?,?,?,?)""",
                        (pid, "pfsense", "pfSense", "192.0.2.1", "", integrations.security.encrypt(json.dumps({"password": "KEY1"})), "{}", now())).lastrowid
    s = integrations.poll(iid)
    assert s["device_id"]
    d = cl.get(f"/api/profiles/{pid}/devices/{s['device_id']}").json()
    assert d["type"] == "firewall"
    pf = cl.get(f"/api/profiles/{pid}/portforwards").json()
    assert {x["ip"] for x in pf["items"]} == {"192.0.2.50", "192.0.2.60"} and pf["sources"][0]["kind"] == "pfSense"
    view = cl.get(f"/api/profiles/{pid}/integrations").json()["integrations"]
    r = next(x for x in view if x["id"] == iid)["result"]
    assert r["gateways"][0]["name"] == "WAN_DHCP" and r["online"] == 3 and len(r["ports"]) == 3
