"""Weltkarte: eigener MMDB-Leser, Laden der DB-IP-Datei, Zählung der Zugriffe auf díktyo, Orte von VPN-Teilnehmern und
ntopng-Gegenstellen. Nur Dokumentations-Adressen, kein Netzverkehr."""
import gzip
import ipaddress
import struct
import types

import httpx

from app import accesslog, geoip, main, worldmap
from app.db import db
from app.drivers import ntopng, overlay
from tests.test_m6 import H, login


# ------------------------------------------------------------ kleine MMDB-Datei bauen (Format wie DB-IP/GeoLite2)
def _ctrl(typ, size):
    ext = b""
    if size >= 29:
        size, ext = 29, bytes([size - 29])
    return (bytes([(typ << 5) | size]) if typ <= 7 else bytes([size, typ - 7])) + ext


def _enc(v):
    if isinstance(v, bool):
        return bytes([int(v), 14 - 7])
    if isinstance(v, str):
        b = v.encode()
        return _ctrl(2, len(b)) + b
    if isinstance(v, float):
        return _ctrl(3, 8) + struct.pack(">d", v)
    if isinstance(v, int):
        b = v.to_bytes(4, "big")
        return _ctrl(6, 4) + b
    if isinstance(v, dict):
        return _ctrl(7, len(v)) + b"".join(_enc(k) + _enc(x) for k, x in v.items())
    if isinstance(v, list):
        return _ctrl(11, len(v)) + b"".join(_enc(x) for x in v)
    raise TypeError(v)


def mmdb(nets, dbtype="Test-City"):
    """nets: {'192.0.2.0/24': {...}} -> Bytes einer IPv6-Datenbank (IPv4 unter ::/96), 24-Bit-Einträge."""
    nodes = [[None, None]]
    data, offs = b"", []
    for net, rec in nets.items():
        n = ipaddress.ip_network(net)
        bits = ([0] * 96 if n.version == 4 else []) + [(int(n.network_address) >> (n.max_prefixlen - 1 - i)) & 1 for i in range(n.prefixlen)]
        offs.append(len(data))
        data += _enc(rec)
        cur = 0
        for b in bits[:-1]:
            if nodes[cur][b] is None:
                nodes.append([None, None])
                nodes[cur][b] = len(nodes) - 1
            cur = nodes[cur][b]
        nodes[cur][bits[-1]] = ("d", offs[-1])
    cnt = len(nodes)
    rec = lambda x: cnt if x is None else (cnt + 16 + x[1] if isinstance(x, tuple) else x)
    tree = b"".join(rec(l).to_bytes(3, "big") + rec(r).to_bytes(3, "big") for l, r in nodes)
    meta = _enc({"node_count": cnt, "record_size": 24, "ip_version": 6, "database_type": dbtype, "binary_format_major_version": 2})
    return tree + b"\0" * 16 + data + geoip.MARKER + meta


NETS = {"192.0.2.0/24": {"country": {"iso_code": "US"}, "location": {"latitude": 37.79, "longitude": -122.4}, "city": {"names": {"en": "San Francisco"}}},
        "198.51.100.0/24": {"country": {"iso_code": "ES"}},
        "2001:db8::/32": {"country": {"iso_code": "JP"}, "location": {"latitude": 35.7, "longitude": 139.7}}}
ASN = {"192.0.2.0/24": {"autonomous_system_number": 399358, "autonomous_system_organization": "Anthropic, PBC"}}


def _geo(tmp_path, monkeypatch):
    d = tmp_path / "geo"
    d.mkdir()
    (d / "test-city.mmdb").write_bytes(mmdb(NETS))
    (d / "test-asn.mmdb").write_bytes(mmdb(ASN, "Test-ASN"))
    monkeypatch.setattr(geoip, "SEARCH", [d])
    monkeypatch.setattr(geoip, "GEO_DIR", d)
    geoip._cache.clear()
    return d


def test_reader_and_lookup(tmp_path, monkeypatch):
    _geo(tmp_path, monkeypatch)
    r = geoip.Reader(tmp_path / "geo" / "test-city.mmdb")
    assert r.get("192.0.2.7")["city"]["names"]["en"] == "San Francisco" and r.get("203.0.113.1") is None
    assert r.get("2001:db8::1")["country"]["iso_code"] == "JP"
    # Dokumentations-Adressen gelten als nicht öffentlich – für den Test direkt über den Leser, sonst über lookup mit „öffentlich“
    monkeypatch.setattr(geoip, "public", lambda ip: True)
    a = geoip.lookup("192.0.2.7")
    assert (a["cc"], a["city"], a["org"], a["asn"]) == ("US", "San Francisco", "Anthropic, PBC", 399358) and "approx" not in a
    b = geoip.lookup("198.51.100.9")
    assert b["cc"] == "ES" and b["approx"] and (b["lat"], b["lon"]) == geoip.CENTROIDS["ES"]
    st = geoip.status()
    assert st["available"] and set(st["files"]) == {"city", "asn"}
    assert geoip.derp("fra")["cc"] == "DE" and geoip.derp("Frankfurt")["city"] == "Frankfurt" and geoip.derp("xyz") is None


def test_public_filter():
    assert not geoip.public("192.168.1.10") and not geoip.public("100.64.0.1") and not geoip.public("192.0.2.1") and not geoip.public("fe80::1")
    assert geoip.public("8.8.8.8") and geoip.public("::ffff:8.8.8.8")


def test_download_previous_month(tmp_path, monkeypatch):
    _geo(tmp_path, monkeypatch)
    urls = []

    def fetch(url):
        urls.append(url)
        if "2026-03" in url:
            raise httpx.HTTPError("404")
        return gzip.compress(mmdb(NETS, "DBIP-Country-Lite"))
    r = geoip.download("country", fetch=fetch, now=1772600000)  # März 2026 -> Februar
    assert r["month"] == "2026-02" and len(urls) == 2 and (tmp_path / "geo" / "dbip-country-lite.mmdb").exists()
    assert geoip.status()["files"]["country"]["dbip"]
    bad = lambda url: gzip.compress(b"kein mmdb")
    try:
        geoip.download("country", fetch=bad, now=1772600000)
        assert False
    except geoip.GeoError as ex:
        assert "nicht ladbar" in str(ex)
    try:
        geoip.download("../x")
        assert False
    except geoip.GeoError:
        pass


def _req(peer, headers=None, path="/mcp", method="POST"):
    return types.SimpleNamespace(client=types.SimpleNamespace(host=peer), headers={k.lower(): v for k, v in (headers or {}).items()},
                                 url=types.SimpleNamespace(path=path), method=method)


def test_access_source_and_agent():
    assert accesslog.source(_req("192.0.2.50", {"X-Forwarded-For": "203.0.113.9"})) == ("192.0.2.50", "")  # Absender im Internet: Kopfzeilen nicht glauben
    assert accesslog.source(_req("127.0.0.1", {"CF-Connecting-IP": "203.0.113.9", "CF-IPCountry": "us"})) == ("203.0.113.9", "US")
    assert accesslog.source(_req("10.0.0.2", {"X-Forwarded-For": "garbage, 203.0.113.10"})) == ("203.0.113.10", "")
    assert accesslog.agent("claude-code/2.1 (cli)") == "Claude" and accesslog.agent("Mozilla/5.0 (X11)") == "Browser"
    assert accesslog.agent("HomeAssistant/2026.12 aiohttp") == "Home Assistant" and accesslog.agent("") == "?"
    assert accesslog.kind_of("/api/auth/login", "POST", False, 401) == "login_fail" and accesslog.kind_of("/style.css", "GET", False, 200) is None
    assert accesslog.kind_of("/api/profiles", "GET", True, 200) == "api" and accesslog.kind_of("/mcp", "POST", True, 401) == "mcp"


def test_access_counting_and_worldmap(tmp_path, monkeypatch):
    _geo(tmp_path, monkeypatch)
    real = geoip.public
    monkeypatch.setattr(geoip, "public", lambda ip: real(ip) or (str(ip).startswith(("192.0.2.", "198.51.100.")) and real("8.8.8.8")))
    cl = login("welt@x.de")
    pid = cl.post("/api/profiles", json={"name": "Welt"}, headers=H).json()["profile"]["id"]
    with db() as c:
        accesslog.flush(c)
        c.execute("DELETE FROM access_sources")
    for _ in range(3):
        accesslog.note(_req("127.0.0.1", {"CF-Connecting-IP": "192.0.2.10", "User-Agent": "Claude-User"}), 200, True)
    accesslog.note(_req("192.0.2.66", {"User-Agent": "python-requests/2"}, "/api/auth/login"), 401, False)
    accesslog.note(_req("192.168.1.20", {"User-Agent": "Mozilla/5.0"}, "/api/state", "GET"), 200, False)
    with db() as c:
        accesslog.flush(c)
        rows = {(r["ip"], r["kind"]): r for r in accesslog.rows(c)}
        assert rows[("192.0.2.10", "mcp")]["hits"] == 3 and rows[("192.0.2.66", "login_fail")]["fails"] == 1
        # VPN: einer mit öffentlicher Adresse, einer nur über Relay, einer ohne beides; ntopng: Gegenstelle mit Land
        nodes = [overlay._node("a", "deco", endpoint="198.51.100.7:41641", online=True, direct=True), overlay._node("b", "handy", relay="fra", online=True),
                 overlay._node("c", "ohne")]
        c.execute("INSERT INTO integrations(profile_id, name, driver, host, enabled, state, created) VALUES(?,?,?,?,?,?,datetime())",
                  (pid, "Tailscale", "overlay", "", 1, '{"result": ' + __import__("json").dumps({"nodes": nodes}) + "}"))
        c.execute("INSERT INTO integrations(profile_id, name, driver, host, enabled, state, created) VALUES(?,?,?,?,?,?,datetime())",
                  (pid, "ntopng", "ntopng", "192.0.2.30", 1, '{"result": {"remote": [{"ip": "192.0.2.80", "name": "alexa.example", "country": "US", "bytes": 5000}]}}'))
    j = cl.get(f"/api/profiles/{pid}/worldmap").json()
    kinds = {}
    for p in j["points"]:
        kinds.setdefault(p["kind"], []).append(p)
    assert {p["label"] for p in kinds["vpn"]} == {"deco", "handy"} and j["unplaced"] >= 1
    deco = next(p for p in kinds["vpn"] if p["label"] == "deco")
    handy = next(p for p in kinds["vpn"] if p["label"] == "handy")
    assert deco["cc"] == "ES" and handy["how"] == "relay" and handy["cc"] == "DE" and handy["approx"]
    t = kinds["traffic"][0]
    assert t["org"] == "Anthropic, PBC" and t["service"] == "Claude (Anthropic)" and t["city"] == "San Francisco"
    acc = {p["what"]: p for p in kinds["access"]}
    assert acc["mcp"]["service"] == "Claude (Anthropic)" and acc["mcp"]["hits"] >= 3 and acc["login_fail"]["fails"] == 1
    assert j["access_local"]["sources"] >= 1 and j["admin"]
    # eigener Standort: von Hand
    assert cl.put(f"/api/profiles/{pid}/worldmap/home", json={"cc": "XX"}, headers=H).status_code == 400
    assert cl.put(f"/api/profiles/{pid}/worldmap/home", json={"cc": "DE"}, headers=H).json()["home"]["src"] == "manual"
    # ausschalten löscht die Liste
    assert cl.put("/api/accesslog", json={"off": True}, headers=H).json()["off"]
    j = cl.get(f"/api/profiles/{pid}/worldmap").json()
    assert j["access_off"] and not [p for p in j["points"] if p["kind"] == "access"]
    cl.put("/api/accesslog", json={"off": False}, headers=H)


def test_non_admin_sees_no_access():
    with db() as c:
        from app import users
        if not users.by_email(c, "gast-welt@x.de"):
            users.create(c, "gast-welt@x.de", "passwort123", is_admin=False)
    cl = __import__("fastapi.testclient", fromlist=["TestClient"]).TestClient(main.app)
    cl.post("/api/auth/login", json={"email": "gast-welt@x.de", "password": "passwort123"}, headers=H)
    pid = cl.post("/api/profiles", json={"name": "Gast"}, headers=H).json()["profile"]["id"]
    j = cl.get(f"/api/profiles/{pid}/worldmap").json()
    assert not j["admin"] and j["access_local"] is None and cl.get("/api/geoip").status_code == 403
    assert cl.put("/api/accesslog", json={"off": True}, headers=H).status_code == 403


def test_tailscale_endpoint_and_ntopng_remote(monkeypatch):
    monkeypatch.setattr(geoip, "public", lambda ip: ip.startswith("203."))
    devs = {"devices": [{"nodeId": "n1", "name": "deco", "addresses": ["100.64.0.1"], "connectedToControl": True,
                         "clientConnectivity": {"endpoints": ["192.168.68.5:41641", "203.0.113.5:41641"],
                                                "latency": {"Frankfurt": {"latencyMs": 20}, "Madrid": {"latencyMs": 9, "preferred": True}}}}]}
    monkeypatch.setattr(overlay.httpx, "get", lambda *a, **kw: httpx.Response(200, json=devs, request=httpx.Request("GET", a[0])))
    _, (n,) = overlay._tailscale({"password": "tskey-api-test"})
    assert n["endpoint"] == "203.0.113.5:41641" and n["relay"] == "Madrid" and worldmap.host_of(n["endpoint"]) == "203.0.113.5"
    assert worldmap.host_of("[2001:db8::1]:41641") == "2001:db8::1" and worldmap.host_of("2001:db8::1") == "2001:db8::1"
    hs = ntopng.parse_hosts([{"ip": "198.51.100.9", "name": "x", "bytes": {"sent": 1, "recvd": 2}, "country": "us", "is_localhost": False}])
    assert hs[0]["country"] == "US" and not hs[0]["local"]
    assert worldmap.service("Amazon.com, Inc.") == "Amazon / AWS" and worldmap.service("Kleiner ISP") == ""
