"""Verbindungsqualität: Ping-Auswertung, Dauermessung (gegen 127.0.0.1), Meldung bei Verschlechterung, Ziele/Einstellungen,
Traceroute (tracepath/traceroute-Ausgabe, Ersatz über Ping mit TTL), Bufferbloat-Bewertung beim Speedtest."""
import asyncio
import json

from app import netquality, speedtest
from app.db import db
from tests.test_m6 import H, login

PING_OUT = """PING 1.1.1.1 (1.1.1.1) 56(84) bytes of data.

--- 1.1.1.1 ping statistics ---
10 packets transmitted, 9 received, 10% packet loss, time 1810ms
rtt min/avg/max/mdev = 11.204/12.871/15.020/1.144 ms
"""
TRACEPATH_OUT = """ 1?: [LOCALHOST]                      pmtu 1500
 1:  192.0.2.1                                             0.512ms
 1:  192.0.2.1                                             0.430ms
 2:  no reply
 3:  198.51.100.9                                          9.870ms asymm  4
 4:  1.1.1.1                                              12.100ms reached
     Resume: pmtu 1500 hops 4 back 4
"""
TRACEROUTE_OUT = """traceroute to 1.1.1.1 (1.1.1.1), 20 hops max, 60 byte packets
 1  192.0.2.1  0.611 ms
 2  *
 3  1.1.1.1  11.902 ms
"""


def test_parsers_and_grade():
    r = netquality.parse_ping(PING_OUT)
    assert r == dict(sent=10, received=9, loss=10.0, rtt=12.871, jitter=1.144, min=11.204, max=15.02)
    assert netquality.parse_ping("2 packets transmitted, 0 received, 100% packet loss")["loss"] == 100.0
    assert netquality.parse_tracepath(TRACEPATH_OUT) == [dict(hop=1, ip="192.0.2.1", ms=0.43), dict(hop=2, ip=None, ms=None),
                                                         dict(hop=3, ip="198.51.100.9", ms=9.87), dict(hop=4, ip="1.1.1.1", ms=12.1)]
    assert netquality.parse_traceroute(TRACEROUTE_OUT) == [dict(hop=1, ip="192.0.2.1", ms=0.611), dict(hop=2, ip=None, ms=None),
                                                           dict(hop=3, ip="1.1.1.1", ms=11.902)]
    for bad in ("-c 5", "a b", "", "x;rm"):
        try:
            netquality.valid_host(bad)
            raise AssertionError(bad)
        except netquality.NetqError:
            pass
    assert speedtest.bloat_grade(10, 12, 13) == (3.0, "A+")
    assert speedtest.bloat_grade(10, 80, 30) == (70.0, "C")
    assert speedtest.bloat_grade(10, 600, None) == (590.0, "F")
    assert speedtest.bloat_grade(None, 20, 20) == (None, None)


def test_netquality_measure_alert_and_api(monkeypatch):
    cl = login("netq@x.de")
    pid = cl.post("/api/profiles", json={"name": "Qualität"}, headers=H).json()["profile"]["id"]
    P = f"/api/profiles/{pid}/netq"
    r = cl.get(P).json()
    assert r["settings"]["enabled"] and not r["settings"]["custom"] and any(x["host"] == "1.1.1.1" for x in r["targets"])
    assert cl.put(P, json={"targets": [{"label": "x", "host": "-f"}]}, headers=H).status_code == 400
    s = cl.put(P, json={"targets": [{"label": "Lokal", "host": "127.0.0.1"}, {"label": "doppelt", "host": "127.0.0.1"}], "interval_s": 30}, headers=H).json()
    assert s["targets"] == [{"label": "Lokal", "host": "127.0.0.1"}] and s["interval_s"] == 30 and s["custom"]
    # echte Messung gegen 127.0.0.1
    r = cl.post(f"{P}/run", headers=H).json()
    t = r["targets"][0]
    assert t["loss"] == 0.0 and t["rtt"] is not None and t["rtt"] < 50 and t["rtt_avg"] is not None
    assert r["chart"]["series"]["q:127.0.0.1:rtt"]
    # Verschlechterung: drei Runden mit Verlust -> eine Meldung, erholt -> wieder meldebereit
    seq = iter([dict(sent=10, received=5, loss=50.0, rtt=30.0, jitter=5.0, min=1, max=60)] * 4 + [dict(sent=10, received=10, loss=0.0, rtt=1.0, jitter=0.1, min=1, max=1)] * 3)

    async def fake(host, count=10):
        return next(seq)
    monkeypatch.setattr(netquality, "measure", fake)
    for _ in range(4):
        netquality.run(pid)
    with db() as c:
        ev = [json.loads(x["data"]) for x in c.execute("SELECT data FROM events WHERE profile_id=? AND kind='net_quality'", (pid,))]
        assert len(ev) == 1 and ev[0]["target"] == "Lokal (127.0.0.1)" and ev[0]["loss"] == "50"
        assert netquality.problems(c, pid)[0]["loss"] == 50.0
    assert cl.get(f"/api/profiles/{pid}/dashboard").json()["netq"][0]["label"] == "Lokal"
    for _ in range(3):
        netquality.run(pid)
    with db() as c:
        assert netquality.problems(c, pid) == []
    # Prometheus
    from app import prometheus
    with db() as c:
        txt = prometheus.render(c, pid)
    assert 'diktyo_netq_loss_ratio{target="Lokal",host="127.0.0.1"}' in txt and "diktyo_netq_rtt_milliseconds" in txt
    # ausgeschaltet: keine Messung
    cl.put(P, json={"enabled": False}, headers=H)
    assert netquality.run(pid) == {}
    # leere Liste = Vorgabe
    assert not cl.put(P, json={"targets": [], "enabled": True}, headers=H).json()["custom"]


def test_traceroute_fallbacks(monkeypatch):
    cl = login("trace@x.de")
    pid = cl.post("/api/profiles", json={"name": "Trace"}, headers=H).json()["profile"]["id"]
    cl.post(f"/api/profiles/{pid}/devices", json={"name": "Ich", "type": "server", "ips": [{"address": "127.0.0.1"}]}, headers=H)
    assert cl.post(f"/api/profiles/{pid}/netq/traceroute", json={"host": "a b"}, headers=H).status_code == 400
    # Ersatzweg ohne tracepath/traceroute: Pings mit steigender TTL (gegen 127.0.0.1 eine Station)
    monkeypatch.setattr(netquality.shutil, "which", lambda name: None)
    r = cl.post(f"/api/profiles/{pid}/netq/traceroute", json={"host": "127.0.0.1"}, headers=H).json()
    assert r["tool"] == "ping" and r["hops"][0]["ip"] == "127.0.0.1" and r["hops"][0]["device"] == "Ich" and len(r["hops"]) == 1
    hop = asyncio.run(netquality._ttl_hop("127.0.0.1", 1))
    assert hop["reached"]


def test_speedtest_reports_bufferbloat(monkeypatch):
    calls = []

    class Fake:
        def __init__(self):
            self.vals = [20.0, 25.0, 30.0]

        def __enter__(self):
            calls.append(1)
            self.m = 25.0 if len(calls) == 1 else 90.0  # Download, dann Upload
            return self

        def __exit__(self, *a):
            pass

        def median(self):
            return self.m
    monkeypatch.setattr(speedtest, "LoadedLatency", Fake)
    monkeypatch.setattr(speedtest, "latency", lambda cl, info=None: (10.0, 1.0))
    monkeypatch.setattr(speedtest, "download", lambda cl, s, sec, lim: (500e6, 1000))
    monkeypatch.setattr(speedtest, "upload", lambda cl, s, sec, lim: (50e6, 100))
    r = speedtest.internet(streams=1, seconds=1)
    d = r["detail"]
    assert (d["latency_down"], d["latency_up"], d["bloat_ms"], d["bloat_grade"]) == (25.0, 90.0, 80.0, "C")
