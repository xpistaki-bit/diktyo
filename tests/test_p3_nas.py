"""NAS-Integration (Synology DSM, TrueNAS, Unraid) gegen nachgebildete Schnittstellen: Werte, Probleme, Meldung einmal,
Gerät, Firmware, Fehlermeldungen; Prometheus."""
import json

import httpx

from app import integrations, prometheus
from app.db import db, now
from app.drivers import nas
from app.drivers.controller import DriverError
from tests.test_m6 import H, login

STATE = {"vol_status": "normal", "logged_out": False, "temp": 38}


def syno_handler(req):
    form = dict(x.split("=", 1) for x in req.content.decode().split("&")) if req.content else {}
    api, method = form.get("api"), form.get("method")
    if api == "SYNO.API.Auth" and method == "login":
        if form.get("passwd") != "geheim":
            return httpx.Response(200, json={"success": False, "error": {"code": 400}})
        return httpx.Response(200, json={"success": True, "data": {"sid": "SID1"}})
    if api == "SYNO.API.Auth" and method == "logout":
        STATE["logged_out"] = True
        return httpx.Response(200, json={"success": True})
    assert form.get("_sid") == "SID1"
    data = {
        "SYNO.DSM.Info": {"model": "DS920+", "version_string": "DSM 7.2.2-72806 Update 3", "hostname": "nas", "uptime": 864000, "temperature": 41},
        "SYNO.Core.System.Utilization": {"cpu": {"user_load": 7, "system_load": 3}, "memory": {"real_usage": 42}},
        "SYNO.Storage.CGI.Storage": {"volumes": [{"id": "volume_1", "display_name": "Volume 1", "status": STATE["vol_status"],
                                                  "size": {"total": "1000", "used": "950"}}],
                                     "disks": [{"id": "sata1", "name": "Laufwerk 1", "model": "WD40EFRX ", "temp": STATE["temp"], "status": "normal",
                                                "smart_status": "normal", "size_total": "4000787030016", "serial": "WD-1"},
                                               {"id": "sata2", "name": "Laufwerk 2", "model": "WD40EFRX", "temp": 39, "status": "normal",
                                                "smart_status": "failing", "size_total": "4000787030016", "serial": "WD-2"}]},
        "SYNO.Core.Upgrade.Server": {"update": {"available": True, "version": "DSM 7.2.2-72806 Update 4"}},
    }.get(api)
    return httpx.Response(200, json={"success": True, "data": data})


REAL_CLIENT = httpx.Client


def _client_factory(handler):
    def make(*a, **kw):
        kw.pop("verify", None)
        return REAL_CLIENT(*a, transport=httpx.MockTransport(handler), **kw)
    return make


def test_synology_poll_problems_and_apply(monkeypatch):
    monkeypatch.setattr(nas.httpx, "Client", _client_factory(syno_handler))
    try:
        nas.poll(dict(kind="synology", host="192.0.2.20", username="diktyo", password="falsch"), {})
        raise AssertionError
    except DriverError as ex:
        assert "Benutzer oder Passwort falsch" in str(ex)
    res, metrics, _ = nas.poll(dict(kind="synology", host="192.0.2.20", username="diktyo", password="geheim"), {})
    assert STATE["logged_out"]
    assert res["info"]["model"] == "DS920+" and res["info"]["cpu"] == 10 and res["info"]["mem"] == 42
    assert res["volumes"] == [dict(name="Volume 1", status="normal", healthy=True, total=1000.0, used=950.0)]
    assert res["disks"][1]["healthy"] is False and "SMART failing" in res["disks"][1]["status"]
    assert res["firmware"]["update"] and res["firmware"]["latest"].endswith("Update 4")
    assert {p["key"] for p in res["problems"]} == {"full:Volume 1", "disk:Laufwerk 2:normal/SMART failing"}
    assert metrics == {"vol:Volume 1:pct": 95.0, "disk_temp_max": 39.0}

    cl = login("nas@x.de")
    pid = cl.post("/api/profiles", json={"name": "NAS"}, headers=H).json()["profile"]["id"]
    with db() as c:
        iid = c.execute("""INSERT INTO integrations(profile_id, driver, name, host, username, secret, options, created) VALUES(?,?,?,?,?,?,?,?)""",
                        (pid, "nas", "Synology", "192.0.2.20", "diktyo", integrations.security.encrypt(json.dumps({"password": "geheim"})),
                         json.dumps({"kind": "synology"}), now())).lastrowid
    s = integrations.poll(iid)
    assert s["volumes"] == 1 and s["disks"] == 2 and s["problems"] == 2 and s["device_id"]
    d = cl.get(f"/api/profiles/{pid}/devices/{s['device_id']}").json()
    assert d["type"] == "nas" and d["name"] == "nas"
    with db() as c:
        dev = json.loads(c.execute("SELECT data FROM devices WHERE id=?", (s["device_id"],)).fetchone()["data"])
        ev = c.execute("SELECT COUNT(*) FROM events WHERE profile_id=? AND kind='nas_problem'", (pid,)).fetchone()[0]
    assert dev["firmware"]["update"] and len(dev["nas"]["problems"]) == 2
    assert ev == 0  # erster Lauf: Bestand
    # neues Problem: Volume beschädigt, Laufwerk heiß -> genau diese beiden melden
    STATE.update(vol_status="degraded", temp=58)
    integrations.poll(iid)
    with db() as c:
        texts = [json.loads(r["data"])["text"] for r in c.execute("SELECT data FROM events WHERE profile_id=? AND kind='nas_problem'", (pid,))]
    assert sorted(texts) == ["Laufwerk Laufwerk 1 ist 58 °C warm", "Volume „Volume 1“: degraded"]
    integrations.poll(iid)
    with db() as c:
        assert c.execute("SELECT COUNT(*) FROM events WHERE profile_id=? AND kind='nas_problem'", (pid,)).fetchone()[0] == 2
    dash = cl.get(f"/api/profiles/{pid}/dashboard").json()["nas"]
    assert any(x["text"].startswith("Volume „Volume 1“: degraded") for x in dash)
    with db() as c:
        txt = prometheus.render(c, pid)
    assert 'diktyo_nas_volume_used_ratio{id="%d",device="nas",volume="Volume 1"} 0.95' % s["device_id"] in txt
    assert "diktyo_nas_volume_healthy" in txt and "diktyo_nas_problems" in txt


def test_truenas_and_unraid(monkeypatch):
    seen = {}

    def tn(req):
        seen["auth"] = req.headers.get("authorization")
        p = req.url.path.removeprefix("/api/v2.0")
        data = {"/system/info": {"version": "TrueNAS-SCALE-24.10.2", "hostname": "truenas", "uptime_seconds": 3600, "system_product": "Mini X+"},
                "/pool": [{"name": "tank", "status": "DEGRADED", "healthy": False, "size": 100, "allocated": 40}],
                "/disk": [{"name": "sda", "model": "IronWolf", "serial": "S1", "size": 4000}],
                "/disk/temperatures": {"sda": 33},
                "/alert/list": [{"level": "CRITICAL", "formatted": "Pool tank state is DEGRADED", "dismissed": False, "uuid": "a1"},
                                {"level": "INFO", "formatted": "egal", "dismissed": False, "uuid": "a2"},
                                {"level": "WARNING", "formatted": "quittiert", "dismissed": True, "uuid": "a3"}],
                "/service": [{"service": "cifs", "state": "RUNNING", "enable": True}, {"service": "nfs", "state": "STOPPED", "enable": True},
                             {"service": "ftp", "state": "STOPPED", "enable": False}],
                "/app": [{"name": "plex", "state": "RUNNING"}]}.get(p)
        return httpx.Response(200, json=data) if data is not None else httpx.Response(404)
    monkeypatch.setattr(nas.httpx, "Client", _client_factory(tn))
    res, _, _ = nas.poll(dict(kind="truenas", api="rest", host="192.0.2.21", password="KEY"), {})
    assert seen["auth"] == "Bearer KEY" and res["info"]["version"].startswith("TrueNAS-SCALE")
    assert res["volumes"][0]["healthy"] is False and res["disks"][0]["temp"] == 33
    assert res["services"] == [dict(name="cifs", running=True), dict(name="nfs", running=False), dict(name="App plex", running=True)]
    assert [a["text"] for a in res["alerts"]] == ["Pool tank state is DEGRADED"]
    assert {p["key"] for p in res["problems"]} == {"vol:tank:DEGRADED", "alert:a1"}
    monkeypatch.setattr(nas.httpx, "Client", _client_factory(lambda r: httpx.Response(401)))
    try:
        nas.poll(dict(kind="truenas", api="rest", host="192.0.2.21", password="x"), {})
        raise AssertionError
    except DriverError as ex:
        assert "API-Schlüssel abgelehnt" in str(ex)

    # Unraid: neue Schema-Variante scheitert, alte liefert Daten
    calls = []

    def ur(url, json=None, headers=None, verify=None, timeout=None):
        calls.append(json["query"])
        if "core" in json["query"]:
            return httpx.Response(200, json={"errors": [{"message": "Cannot query field core"}]})
        return httpx.Response(200, json={"data": {
            "info": {"os": {"hostname": "tower", "uptime": "2026-11-30T10:00:00Z"}, "versions": {"unraid": "7.2.0"}},
            "array": {"state": "STARTED", "capacity": {"kilobytes": {"free": "500", "used": "1500", "total": "2000"}},
                      "parities": [{"name": "parity", "device": "sdb", "status": "DISK_OK", "temp": 30, "size": 1000}],
                      "disks": [{"name": "disk1", "device": "sdc", "status": "DISK_DSBL", "temp": 31, "size": 1000}], "caches": []},
            "docker": {"containers": [{"names": ["/homeassistant"], "state": "RUNNING"}]}}}, request=httpx.Request("POST", url))
    monkeypatch.setattr(nas.httpx, "post", ur)
    res, _, _ = nas.poll(dict(kind="unraid", host="192.0.2.22", password="KEY"), {})
    assert len(calls) == 2 and res["info"]["version"] == "7.2.0" and res["info"]["hostname"] == "tower"
    assert res["volumes"][0]["total"] == 2000 * 1024 and res["volumes"][0]["healthy"]
    assert [d["healthy"] for d in res["disks"]] == [True, False]
    assert res["services"] == [dict(name="Docker homeassistant", running=True)]
    assert {p["key"] for p in res["problems"]} == {"disk:disk1:DISK_DSBL"}
