"""VPN-Netze: Tailscale-API, Headscale-API, tailscale status per SSH (direkt/Relay), ZeroTier Central mit lokaler API;
Übernahme (bekannte Rechner bekommen die VPN-Adresse, unbekannte werden Geräte am VPN-Netz), Online, Schlüsselablauf."""
import json
import time
from urllib.parse import urlparse

import httpx

from app import integrations, sshcfg
from app.db import db, now
from app.drivers import overlay
from app.drivers.controller import DriverError
from tests.test_m6 import H, login

NOW = time.time()
ISO = lambda t: time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(t))  # noqa: E731
STATUS = {"Version": "1.78.1-t", "CurrentTailnet": {"Name": "example.org"},
          "Self": {"ID": "n1", "HostName": "pve", "DNSName": "pve.tail1234.ts.net.", "TailscaleIPs": ["100.64.0.1", "fd7a::1"], "OS": "linux", "Online": True},
          "Peer": {"k2": {"ID": "n2", "HostName": "iphone-anna", "DNSName": "iphone-anna.tail1234.ts.net.", "TailscaleIPs": ["100.64.0.2"], "OS": "iOS",
                          "Online": True, "CurAddr": "", "Relay": "fra", "KeyExpiry": ISO(NOW + 5 * 86400)},
                   "k3": {"ID": "n3", "HostName": "nas", "DNSName": "nas.tail1234.ts.net.", "TailscaleIPs": ["100.64.0.3"], "OS": "linux",
                          "Online": True, "CurAddr": "192.0.2.11:41641", "Relay": "fra"},
                   "k4": {"ID": "n4", "HostName": "laptop-alt", "TailscaleIPs": ["100.64.0.4"], "OS": "windows", "Online": False,
                          "LastSeen": ISO(NOW - 86400), "KeyExpiry": ISO(NOW - 3600)}}}


def test_sources(monkeypatch):
    # Tailscale-API
    seen = {}

    def ts_get(url, params=None, headers=None, timeout=None, verify=None):
        seen.update(url=url, params=params, auth=headers.get("Authorization"))
        return httpx.Response(200, json={"devices": [
            {"nodeId": "nA", "name": "pve.tail.ts.net", "hostname": "pve", "addresses": ["100.64.0.1"], "os": "linux", "clientVersion": "1.78.1-t",
             "connectedToControl": True, "lastSeen": ISO(NOW), "keyExpiryDisabled": True, "updateAvailable": True, "user": "anna@"},
            {"nodeId": "nB", "name": "pixel.tail.ts.net", "hostname": "pixel", "addresses": ["100.64.0.5"], "os": "android", "lastSeen": ISO(NOW - 5000),
             "expires": ISO(NOW + 200 * 86400), "clientConnectivity": {"derp": "fra"}}]})
    monkeypatch.setattr(httpx, "get", ts_get)
    res, metrics, _ = overlay.poll(dict(kind="tailscale", password="tskey-api-x", network="-"), {})
    assert seen["url"].endswith("/tailnet/-/devices") and seen["params"] == {"fields": "all"} and seen["auth"] == "Bearer tskey-api-x"
    a, b = res["nodes"]
    assert a["online"] is True and a["key_expiry"] is None and a["update"] and a["version"] == "1.78.1" and a["type"] == "server"
    assert b["online"] is False and b["type"] == "phone" and b["relay"] == "fra"
    assert metrics == {"members": 2, "online": 1}
    monkeypatch.setattr(httpx, "get", lambda *a, **k: httpx.Response(401))
    try:
        overlay.poll(dict(kind="tailscale", password="x"), {})
        raise AssertionError
    except DriverError as ex:
        assert "API-Schlüssel abgelehnt" in str(ex)

    # Headscale: neue API fehlt (404), alte /machine liefert
    def hs_get(url, headers=None, timeout=None, verify=None):
        if url.endswith("/api/v1/node"):
            return httpx.Response(404)
        return httpx.Response(200, json={"machines": [{"id": "7", "name": "rpi", "givenName": "rpi", "ipAddresses": ["100.64.0.7"], "online": True,
                                                       "user": {"name": "chris"}, "expiry": "0001-01-01T00:00:00Z"}]})
    monkeypatch.setattr(httpx, "get", hs_get)
    res, _, _ = overlay.poll(dict(kind="headscale", host="hs.example.org", password="k"), {})
    assert res["nodes"][0]["key"] == "hs-7" and res["nodes"][0]["user"] == "chris" and res["nodes"][0]["key_expiry"] is None

    # tailscale status per SSH
    monkeypatch.setattr(sshcfg, "run", lambda *a, **k: ("Warnung\n" + json.dumps(STATUS), "SHA256:fp"))
    res, _, st = overlay.poll(dict(kind="tailscale_ssh", host="192.0.2.10", username="root", password="x"), {})
    by = {n["hostname"]: n for n in res["nodes"]}
    assert st["ssh_hostkey"] == "SHA256:fp" and res["info"]["network"] == "example.org"
    assert by["iphone-anna"]["direct"] is False and by["iphone-anna"]["relay"] == "fra" and by["nas"]["direct"] is True
    assert by["pve"]["direct"] is None and by["laptop-alt"]["online"] is False and res["info"]["relayed"] == 1 and res["info"]["direct"] == 1

    # ZeroTier Central + lokale API
    def zt_get(url, headers=None, timeout=None, verify=None):
        if urlparse(url).hostname == "api.zerotier.com":
            assert headers["Authorization"] == "token ZT"
            return httpx.Response(200, json=[
                {"nodeId": "aaaaaaaaaa", "name": "office-pc", "config": {"authorized": True, "ipAssignments": ["10.147.17.5"]}, "lastSeen": NOW * 1000,
                 "clientVersion": "1.14.2"},
                {"nodeId": "bbbbbbbbbb", "name": "alt", "config": {"authorized": True, "ipAssignments": ["10.147.17.6"]}, "lastSeen": (NOW - 9999) * 1000},
                {"nodeId": "cccccccccc", "name": "fremd", "config": {"authorized": False}}])
        assert headers["X-ZT1-Auth"] == "LOCAL"
        return httpx.Response(200, json=[{"address": "aaaaaaaaaa", "paths": [{"address": "192.0.2.50/9993", "active": True}]},
                                         {"address": "bbbbbbbbbb", "paths": []}])
    monkeypatch.setattr(httpx, "get", zt_get)
    try:
        overlay.poll(dict(kind="zerotier", network="kurz", password="ZT"), {})
        raise AssertionError
    except DriverError as ex:
        assert "Netz-ID" in str(ex)
    res, _, _ = overlay.poll(dict(kind="zerotier", network="8056c2e21c000001", password="ZT", host="192.0.2.50", zt_local_token="LOCAL"), {})
    by = {n["name"]: n for n in res["nodes"]}
    assert set(by) == {"office-pc", "alt"} and by["office-pc"]["online"] and by["office-pc"]["direct"] is True
    assert by["office-pc"]["endpoint"] == "192.0.2.50/9993" and by["alt"]["online"] is False and by["alt"]["direct"] is False


def test_apply_overlay(monkeypatch):
    cl = login("vpn@x.de")
    pid = cl.post("/api/profiles", json={"name": "VPN"}, headers=H).json()["profile"]["id"]
    P = f"/api/profiles/{pid}"
    fb = cl.post(f"{P}/devices", json={"name": "FRITZ!Box", "type": "router", "ips": [{"address": "192.0.2.1"}]}, headers=H).json()["id"]
    nas = cl.post(f"{P}/devices", json={"name": "NAS", "type": "nas", "hostname": "nas", "ips": [{"address": "192.0.2.11"}]}, headers=H).json()["id"]
    with db() as c:
        c.execute("UPDATE devices SET online=1 WHERE id=?", (nas,))
    info, nodes = overlay.parse_status(STATUS)
    res = dict(info=dict(info, members=4, online=3, direct=1, relayed=1), nodes=nodes)
    monkeypatch.setattr(overlay, "poll", lambda conf, state: (res, {}, state))
    with db() as c:
        iid = c.execute("INSERT INTO integrations(profile_id, driver, name, host, secret, options, created) VALUES(?,?,?,?,?,?,?)",
                        (pid, "overlay", "Tailscale", "192.0.2.10", integrations.security.encrypt("{}"), json.dumps({"kind": "tailscale_ssh"}), now())).lastrowid
    s = integrations.poll(iid)
    assert s["members"] == 4 and s["matched"] == 1 and s["new"] == 3 and s["key_warnings"] == 2
    devs = {d["name"]: d for d in cl.get(f"{P}/devices").json()["devices"]}
    net = devs["Tailscale-Netz"]
    assert net["type"] == "vpn" and net["uplink"]["device_id"] == fb and net["uplink"]["medium"] == "vpn"
    # bekanntes NAS: VPN-Adresse dazu, Verbindung und Online-Status unverändert
    n = cl.get(f"{P}/devices/{nas}").json()
    assert {i["address"] for i in n["ips"]} == {"192.0.2.11", "100.64.0.3"} and n["online"] == 1 and not n.get("uplink")
    # unbekannte Teilnehmer: Geräte am VPN-Netz, Online aus Tailscale
    assert devs["iphone-anna"]["type"] == "phone" and devs["iphone-anna"]["uplink"]["device_id"] == net["id"] and devs["iphone-anna"]["online"] == 1
    assert devs["laptop-alt"]["online"] == 0 and devs["laptop-alt"]["type"] == "computer"
    with db() as c:
        assert c.execute("SELECT COUNT(*) FROM events WHERE profile_id=? AND kind IN ('new_device','vpn_key_expiring')", (pid,)).fetchone()[0] == 0
    dash = cl.get(f"{P}/dashboard").json()["vpn"]
    assert [x["device"] for x in dash] == ["laptop-alt", "iphone-anna"] and dash[0]["days"] == -1
    # zweiter Abruf: nichts doppelt; neuer Ablauf -> Meldung
    STATUS["Peer"]["k3"]["KeyExpiry"] = ISO(NOW + 3 * 86400)
    res["info"], res["nodes"] = overlay.parse_status(STATUS)
    res["info"].update(members=4, online=3, direct=1, relayed=1)
    s = integrations.poll(iid)
    assert s["new"] == 0 and s["matched"] == 1
    with db() as c:
        ev = [json.loads(r["data"]) for r in c.execute("SELECT data FROM events WHERE profile_id=? AND kind='vpn_key_expiring'", (pid,))]
        assert c.execute("SELECT COUNT(*) FROM devices WHERE profile_id=?", (pid,)).fetchone()[0] == 6
    assert len(ev) == 1 and ev[0]["name"] == "nas.tail1234.ts.net" and ev[0]["service"] == "Tailscale"
