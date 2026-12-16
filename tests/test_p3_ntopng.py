"""ntopng: Schnittstellen und aktive Hosts (REST v2), Token- bzw. Passwort-Anmeldung, Raten aus Byte-Zählern, nur lokale
Hosts, Zuordnung zu Geräten, Live-Raten für Topologie/„Gerade aktiv“, Alarme in der Übersicht, Fehler."""
import json

import httpx

from app import clienttraffic, integrations
from app.db import db, now
from app.drivers import ntopng
from app.drivers.controller import DriverError
from tests.test_m6 import H, login

REAL = httpx.Client
COUNT = {"n": 0}


def alert_api(req):
    """Antworten wie ntopng 7 (Aufbau vom echten Gerät, Adressen aus den Dokumentationsbereichen)."""
    p = req.url.path
    if p.endswith("/flow/alert/list.lua"):
        assert req.url.params["epoch_end"] and req.url.params["length"] == "100"
        return httpx.Response(200, json={"rc": 0, "recordsTotal": 2, "rsp": {"records": [
            {"alert_name": "Susp. DNS Traffic", "msg": {"name": "Susp. DNS Traffic", "description": "Long DNS host name"},
             "severity": {"value": 4, "label": "<i class='fas fa-exclamation-triangle'></i>"}, "score": {"value": 50},
             "tstamp": {"value": 1_700_000_100}, "cli_ip": {"ip": "192.0.2.13", "name": "!cb0cac2fe474f59a-0001", "country": ""},
             "srv_ip": {"ip": "203.0.113.9", "label": "203.0.113.9", "country": "CY", "location": "remote"}, "l7_proto": {"label": "UDP:DNS"},
             "info": {"value": "abc.example"}},
            {"alert_name": "Blacklisted Flow", "msg": {"description": "<a href='x'>html</a>"}, "severity": {"value": 5}, "score": {"value": 100},
             "tstamp": {"value": 1_700_000_200}, "cli_ip": {"ip": "192.0.2.77", "location": "local"}, "srv_ip": {"ip": "198.51.100.5", "name": "bad.example", "country": "RU", "location": "remote"},
             "l7_proto": {"label": "TCP:TLS"}}]}})
    if p.endswith("/flow/active_list.lua"):  # laufende Verbindungen, nach Score sortiert (Aufbau wie ntopng 7)
        assert req.url.params["sort"] == "score"
        return httpx.Response(200, json={"rc": 0, "recordsTotal": 2, "rsp": [
            {"last_seen": 1_700_000_300, "first_seen": 1_700_000_000, "score": 110, "info": "ws.example",
             "alerts": [{"score": 10, "is_predominant": False, "alert_label": "Low Goodput Ratio"},
                        {"score": 100, "is_predominant": True, "alert_label": "TLS Susp. Extension"}],
             "predominant_alert": {"severity_id": 5, "name": "TLS Susp. Extension"},
             "application": {"name": "TLS"}, "l4_proto": {"name": "TCP"},
             "client": {"ip": "192.0.2.1", "localhost": True, "name": "!cb0cac2fe474f59a-0000000000000001", "country": ""},
             "server": {"ip": "203.0.113.40", "remotehost": True, "name": "203.0.113.40", "country": "US"},
             "srv_asn": {"asn": 64500, "name": "Example Cloud"}, "cli_asn": {"asn": 0, "name": "No ASN"}},
            {"last_seen": 1_700_000_250, "score": 0, "alerts": [], "client": {"ip": "192.0.2.13"}, "server": {"ip": "203.0.113.41"}}]})
    if p.endswith("/host/alert/list.lua"):
        return httpx.Response(200, json={"rc": 0, "rsp": {"records": []}})
    if p.endswith("/interface/data.lua"):
        return httpx.Response(200, json={"rc": 0, "rsp": {"num_flows": 461, "alerted_flows_warning": 27, "alerted_flows_error": 22,
                                                          "num_local_hosts_anomalies": 3, "engaged_alerts": 0, "drops": 0}})
    if p.endswith("/interface/l7/stats.lua"):
        return httpx.Response(200, json={"rc": 0, "rsp": [{"label": "Cloudflare", "value": 82_601_382}, {"label": "Other", "value": 5},
                                                          {"label": "TLS", "value": 17_793_437}]})
    return None


def handler(req):
    assert req.headers.get("authorization") == "Token TOK"
    a = alert_api(req)
    if a is not None:
        return a
    if req.url.path.endswith("interfaces.lua"):
        return httpx.Response(200, json={"rc": 0, "rc_str": "OK", "rsp": [{"ifid": 0, "ifname": "eth0"}]})
    assert req.url.params["ifid"] == "0"
    k = COUNT["n"]
    COUNT["n"] += 1
    return httpx.Response(200, json={"rc": 0, "rsp": {"data": [
        {"ip": "192.0.2.13", "mac": "bb:bb:bb:bb:bb:50", "name": "fernseher", "bytes": {"sent": 1000 + k * 1_000_000, "recvd": 5000 + k * 10_000_000},
         "thpt": {"bps": 800000}, "num_flows": {"total": 12}, "num_alerts": 2, "is_localhost": True},
        {"ip": "192.0.2.77", "mac": "02:00:00:00:00:77", "name": "unbekannt", "bytes": {"sent": 10, "recvd": 20}, "num_alerts": 0, "is_localhost": True},
        {"ip": "1.1.1.1", "mac": "AA:AA:AA:AA:AA:01", "name": "one.one.one.one", "bytes": {"sent": 999, "recvd": 999}, "is_localhost": False}]}})


def _mock(monkeypatch, h=handler):
    monkeypatch.setattr(ntopng.httpx, "Client", lambda *a, **kw: REAL(*a, transport=httpx.MockTransport(h), **{k: v for k, v in kw.items() if k != "verify"}))


def test_ntopng(monkeypatch):
    _mock(monkeypatch)
    conf = dict(host="192.0.2.30", password="TOK")
    res, metrics, st = ntopng.poll(conf, {})
    assert res["info"] == dict(interfaces=["eth0"], hosts=3, local=2, alerts=2) and metrics == {"hosts": 3, "alerts": 2}
    assert [c_["mac"] for c_ in res["clients"]] == ["BB:BB:BB:BB:BB:50", "02:00:00:00:00:77"] and res["clients"][0]["down_bps"] is None
    st["counters_ts"] -= 10  # zehn Sekunden später
    res, _, _ = ntopng.poll(conf, st)
    tv = res["clients"][0]
    assert 7_900_000 <= tv["down_bps"] <= 8_100_000 and 790_000 <= tv["up_bps"] <= 810_000  # 10 MB bzw. 1 MB in 10 s
    assert res["hosts"][0]["name"] == "fernseher"

    # Übernahme: Zuordnung, Live-Rate, Alarme in der Übersicht; keine neuen Geräte
    cl = login("ntop@x.de")
    pid = cl.post("/api/profiles", json={"name": "ntop"}, headers=H).json()["profile"]["id"]
    tvd = cl.post(f"/api/profiles/{pid}/devices", json={"name": "Fernseher", "type": "tv", "mac": "BB:BB:BB:BB:BB:50",
                                                        "ips": [{"address": "192.0.2.13"}]}, headers=H).json()["id"]
    with db() as c:
        iid = c.execute("INSERT INTO integrations(profile_id, driver, name, host, secret, options, created) VALUES(?,?,?,?,?,?,?)",
                        (pid, "ntopng", "ntopng", "192.0.2.30", integrations.security.encrypt(json.dumps({"password": "TOK"})), "{}", now())).lastrowid
    integrations.poll(iid)
    with db() as c:
        c.execute("UPDATE integrations SET state=json_set(state, '$.counters_ts', json_extract(state, '$.counters_ts') - 10) WHERE id=?", (iid,))
    s = integrations.poll(iid)
    assert s == dict(hosts=3, matched=1, alerts=2)
    with db() as c:
        live, _ = clienttraffic.collect(c, pid)
        n = c.execute("SELECT COUNT(*) FROM devices WHERE profile_id=?", (pid,)).fetchone()[0]
        st = json.loads(c.execute("SELECT state FROM integrations WHERE id=?", (iid,)).fetchone()["state"])
    assert live["BB:BB:BB:BB:BB:50"]["source"] == "ntopng" and live["BB:BB:BB:BB:BB:50"]["down"] > 1e6 and n == 1
    assert st["result"]["hosts"][0]["device"] == "Fernseher"
    # Gegenstellen im Internet überstehen das Speichern (Weltkarte liest sie aus dem gespeicherten Ergebnis)
    assert [x["ip"] for x in st["result"]["remote"]] == ["1.1.1.1"]
    wm = cl.get(f"/api/profiles/{pid}/worldmap").json()
    assert next(s_ for s_ in wm["sources"] if s_["driver"] == "ntopng")["remote"] == 1

    # Warnungen (24 h), Kennzahlen und Anwendungen: im Ergebnis, je Art zusammengefasst mit Geräten, im MCP-Sicherheits-Check
    assert [a["name"] for a in st["result"]["alerts"]] == ["TLS Susp. Extension", "Blacklisted Flow", "Susp. DNS Traffic"]  # neueste zuerst
    lv = st["result"]["alerts"][0]  # laufende Verbindung: Hauptwarnung, Nebenwarnungen als Beschreibung, Betreiber der Gegenstelle
    assert lv["family"] == "live" and lv["sev"] == 5 and lv["descr"] == "Low Goodput Ratio" and lv["app"] == "TCP:TLS"
    assert lv["cli_name"] == "" and lv["srv_org"] == "Example Cloud" and lv["srv_loc"] == "remote" and lv["info"] == "ws.example"
    st["result"]["alerts"] = st["result"]["alerts"][1:]
    dns = st["result"]["alerts"][1]
    assert dns["cli_name"] == "" and dns["srv_cc"] == "CY" and dns["descr"] == "Long DNS host name" and dns["app"] == "UDP:DNS"
    assert st["result"]["alerts"][0]["descr"] == ""  # kein HTML übernehmen
    assert st["result"]["iface"]["alerted_error"] == 22 and [x["name"] for x in st["result"]["apps"]] == ["Cloudflare", "TLS"]
    assert st["result"]["alert_info"]["by_sev"] == {"warning": 1, "error": 2}
    # gleiche IP an einem alten, unbestätigten Eintrag: der bestätigte Fernseher gewinnt; der Router ist als NAT markiert
    with db() as c:
        for name, typ, status, ip in (("Gerät .13", "other", "discovered", "192.0.2.13"), ("Router", "router", "confirmed", "192.0.2.1")):
            d = c.execute("INSERT INTO devices(profile_id, name, type, status, created, updated) VALUES(?,?,?,?,?,?)", (pid, name, typ, status, now(), now())).lastrowid
            c.execute("INSERT INTO ip_addresses(profile_id, device_id, address) VALUES(?,?,?)", (pid, d, ip))
    al = cl.get(f"/api/profiles/{pid}/ntopng/alerts").json()
    assert al["total"] == 3 and al["live"] == 1 and [g["name"] for g in al["groups"]] == ["TLS Susp. Extension", "Blacklisted Flow", "Susp. DNS Traffic"]
    tls = al["groups"].pop(0)
    assert tls["live"] == 1 and tls["nat"] == ["Router"] and tls["descr"] == "" and tls["remotes"] == [dict(name="203.0.113.40", cc="US", org="Example Cloud")]
    g = al["groups"][1]
    assert g["devices"] == [dict(id=tvd, name="Fernseher")] and g["remotes"] == [dict(name="203.0.113.9", cc="CY", org="")] and g["level"] == "warning"
    assert al["groups"][0]["hosts"] == ["192.0.2.77"] and al["groups"][0]["remotes"] == [dict(name="bad.example", cc="RU", org="")]
    assert al["recent"][2]["cli_dev"] == "Fernseher"
    from fastapi.testclient import TestClient
    from app import main
    m = TestClient(main.app)
    m.headers["Authorization"] = "Bearer " + cl.post("/api/tokens", json={"name": "ntop", "scope": "read"}, headers=H).json()["token"]
    out = m.post("/mcp", json={"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "security_check", "arguments": {"profile_id": pid}}}).json()
    ta = json.loads(out["result"]["content"][0]["text"])["traffic_alerts"]
    assert ta["total"] == 3 and ta["live_flows"] == 1 and ta["by_type"][0]["behind_nat"] == ["Router"] and ta["by_type"][2]["devices"] == ["Fernseher"]
    d = cl.get(f"/api/profiles/{pid}/devices/{tvd}").json()
    assert d["live"]["down"] > 1e6 if "live" in d else True
    assert cl.get(f"/api/profiles/{pid}/dashboard").json()["ntop"] == [dict(device_id=tvd, device="Fernseher", alerts=2)]

    # Benutzer/Passwort statt Token, Anmeldung abgelehnt, kein JSON
    seen = {}

    def basic(req):
        seen["auth"] = req.headers.get("authorization", "")
        return httpx.Response(302, headers={"Location": "/lua/login.lua"})
    _mock(monkeypatch, basic)
    try:
        ntopng.poll(dict(host="192.0.2.30", username="admin", password="pw"), {})
        raise AssertionError
    except DriverError as ex:
        assert seen["auth"].startswith("Basic ") and "Anmeldung abgelehnt" in str(ex)  # Umleitung zur Login-Seite
    _mock(monkeypatch, lambda req: httpx.Response(401))
    try:
        ntopng.poll(conf, {})
        raise AssertionError
    except DriverError as ex:
        assert "Anmeldung abgelehnt" in str(ex)
    _mock(monkeypatch, lambda req: httpx.Response(200, text="<html>"))
    try:
        ntopng.poll(conf, {})
        raise AssertionError
    except DriverError as ex:
        assert "keine JSON-Antwort" in str(ex)


def test_ntopng_no_keepalive(monkeypatch):
    """ntopng 7 schließt HTTPS-Verbindungen nach jeder Antwort ohne „Connection: close“ – eine wiederverwendete Verbindung
    endet in „Broken pipe“. Darum jede Anfrage auf eigener Verbindung."""
    seen = {}

    def client(*a, **kw):
        seen.update(kw)
        return REAL(*a, transport=httpx.MockTransport(handler), **{k: v for k, v in kw.items() if k not in ("verify", "limits")})

    monkeypatch.setattr(ntopng.httpx, "Client", client)
    ntopng.poll(dict(host="192.0.2.30", password="TOK", https="yes"), {})
    assert seen["limits"].max_keepalive_connections == 0
    assert seen["headers"]["Connection"] == "close"


def test_ntopng_alerts_refresh(monkeypatch):
    """Warnungen nur alle 5 Minuten – außer bei „Jetzt abfragen“ und nach einem Update (neues Speicherformat)."""
    calls = []

    def h(req):
        if "/alert/list.lua" in req.url.path or "active_list" in req.url.path:
            calls.append(req.url.path)
        return handler(req)
    _mock(monkeypatch, h)
    conf = {"host": "192.0.2.30", "password": "TOK"}
    _, _, st = ntopng.poll(conf, {"alerts_ts": 1e12})  # altes Format (kein alerts_v): sofort neu lesen
    assert calls and st["alerts_v"] == ntopng.ALERTS_V and any(a["family"] == "live" for a in st["alerts"])
    calls.clear()
    st["alerts_ts"] = 1e12
    ntopng.poll(conf, st)
    assert not calls  # innerhalb von 5 Minuten: nicht neu
    ntopng.poll(dict(conf, manual=True), st)
    assert calls  # „Jetzt abfragen“
