"""WLAN-Kanäle und Nachbarnetze: Auswertung (Überlappung, eigene Geräte, Vorschlag), tolerante Suche in Web-Antworten,
ASUS-chanspec, FRITZ!Box-Nachbarabruf (seltener, mit Hinweis), Bericht aus Integrationszuständen, Übersicht."""
import json

from fastapi.testclient import TestClient

from app import integrations, main, users, wifichan
from app.db import db, now
from app.drivers import asuswrt, fritzbox
from tests.test_m6 import H, login


def test_basics():
    assert wifichan.band_of(6) == "2.4" and wifichan.band_of(36) == "5" and wifichan.band_of(37, "6 GHz") == "6" and wifichan.band_of("x") is None
    assert wifichan.relation("2.4", 1, 3) == "overlap" and wifichan.relation("2.4", 1, 6) == "none" and wifichan.relation("2.4", 6, 6) == "same"
    assert wifichan.relation("5", 36, 44) == "overlap" and wifichan.relation("5", 36, 52) == "none"
    assert wifichan.dbm(-55) == -55 and wifichan.dbm(80) == -60 and wifichan.dbm("x") is None
    assert wifichan.parse_chanspec("36/80") == (36, 80, "") and wifichan.parse_chanspec("6l") == (6, 40, "")
    assert wifichan.parse_chanspec("6g37/160") == (37, 160, "6") and wifichan.parse_chanspec("11") == (11, 20, "")
    assert wifichan.parse_chanspec("0") == (0, 20, "") and wifichan.parse_chanspec("") == (None, None, "")


def test_analyze():
    radios = [dict(device="FRITZ!Box", device_id=1, ssid="Heim", channel=3, band="", bssid="AA:00:00:00:00:01"),
              dict(device="ASUS", device_id=2, ssid="Heim", channel=1, band=""),
              dict(device="FRITZ!Box", device_id=1, ssid="Heim", channel=36, band="")]
    nbs = [dict(ssid="Nachbar1", bssid="BB:00:00:00:00:01", channel=5, signal=-50),
           dict(ssid="Nachbar1", bssid="BB:00:00:00:00:01", channel=5, signal=-70),  # dieselbe BSSID doppelt gesehen
           dict(ssid="Nachbar2", bssid="BB:00:00:00:00:02", channel=11, signal=-80),
           dict(ssid="Heim", bssid="AA:00:00:00:00:01", channel=3, signal=-30)]  # eigenes Netz
    nbs += [dict(ssid=f"N5-{i}", bssid=f"CC:00:00:00:00:0{i}", channel=40, signal=-70) for i in range(4)]
    r = wifichan.analyze(radios, nbs)
    kinds = {w["kind"] for w in r["warnings"]}
    assert {"own_overlap", "odd_channel", "neighbor_overlap", "crowded"} <= kinds
    own = next(w for w in r["warnings"] if w["kind"] == "own_overlap")
    assert own["level"] == "bad" and {own["a"], own["b"]} == {"FRITZ!Box", "ASUS"}
    assert len([n for n in r["neighbors"] if n["ssid"] == "Nachbar1"]) == 1  # doppelte BSSID zusammengefasst
    assert next(n for n in r["neighbors"] if n["ssid"] == "Heim")["own"]
    fb24 = next(x for x in r["radios"] if x["device"] == "FRITZ!Box" and x["band"] == "2.4")
    assert fb24["overlap"] == 1 and fb24["suggest"] and fb24["suggest"]["channel"] in (6, 11, 13)
    fb5 = next(x for x in r["radios"] if x["band"] == "5")
    assert fb5["overlap"] == 4 and fb5["suggest"]["channel"] == 149  # freier Block ohne DFS
    assert r["usage"]["2.4"]["5"] == dict(n=1, strong=1, own=0) and r["usage"]["2.4"]["3"]["own"] >= 1
    # gleicher Kanal zweier eigener Geräte = Warnung (geteilte Sendezeit), gleiches Gerät = keine
    r2 = wifichan.analyze([dict(device="A", device_id=1, channel=6), dict(device="B", device_id=2, channel=6),
                           dict(device="A", device_id=1, channel=11)], [])
    assert [w["kind"] for w in r2["warnings"]] == ["own_same"] and r2["warnings"][0]["level"] == "warn"
    # Vorschläge zweier eigener Geräte kollidieren nicht; 165 (in Europa nicht frei) wird nie vorgeschlagen
    r3 = wifichan.analyze([dict(device="A", device_id=1, channel=3), dict(device="B", device_id=2, channel=4)],
                          [dict(ssid="x", channel=1, signal=-55), dict(ssid="y", channel=6, signal=-55)])
    sg = [x["suggest"]["channel"] if x["suggest"] else x["channel"] for x in r3["radios"]]
    assert wifichan.relation("2.4", sg[0], sg[1]) == "none", sg
    assert wifichan.suggest("5", [dict(channel=c, signal=-50) for c in (36, 52, 100, 116, 132, 149)])["channel"] != 165


def test_find_networks():
    j = {"data": {"scanlist": [{"ssid": "Nachbar", "mac": "bb:00:00:00:00:09", "channel": "6", "rssi": 80},
                               {"ssid": "", "mac": "bb:00:00:00:00:0a", "channel": "44/80", "quality": -71}],
                  "other": [{"foo": 1}]}}
    nb = wifichan.find_networks(j)
    assert nb[0] == dict(ssid="Nachbar", bssid="BB:00:00:00:00:09", channel=6, band="", signal=-60, own=False, width=None)
    assert nb[1]["channel"] == 44 and nb[1]["signal"] == -71
    assert wifichan.find_networks({"data": {"x": [1, 2]}}) == []


class Web:
    def __init__(self, j):
        self.j, self.n = j, 0

    def page(self, name, xhr="all"):
        self.n += 1
        if isinstance(self.j, Exception):
            raise self.j
        return self.j


def test_fritzbox_poll_wifi():
    wlan = [dict(index=1, ssid="Heim", channel=6, enabled=True, bssid="AA:00:00:00:00:01"),
            dict(index=2, ssid="Heim", channel=36, enabled=True), dict(index=3, ssid="Gast", channel=0, enabled=True)]
    web = Web({"data": {"scanlist": [{"ssid": "Nachbar", "mac": "bb:00:00:00:00:09", "channel": 6, "rssi": -60}]}})
    st = {}
    radios, nb, ts, hint = fritzbox.poll_wifi(dict(password="x"), st, wlan, web, now=10_000)
    assert [r["channel"] for r in radios] == [6, 36] and len(nb) == 1 and ts == 10_000 and hint is None and web.n == 1
    # innerhalb von 15 Minuten kein neuer Abruf
    _, nb2, ts2, _ = fritzbox.poll_wifi(dict(password="x"), st, wlan, web, now=10_100)
    assert web.n == 1 and nb2 == nb and ts2 == 10_000
    # unbekanntes Format -> Hinweis mit Feldnamen; Fehler -> Hinweis, alte Liste bleibt
    _, nb3, _, hint = fritzbox.poll_wifi(dict(password="x"), {}, wlan, Web({"data": {"band24": {}, "foo": 1}}), now=10_000)
    assert nb3 == [] and "band24" in hint and "chan/all" in hint and "chan/environment" in hint
    st2 = dict(wifi_nb=nb)
    _, nb4, _, hint = fritzbox.poll_wifi(dict(password="x"), st2, wlan, Web(ValueError("x")), now=50_000)
    assert nb4 == nb and hint == "Nachbarnetze nicht lesbar: ValueError"
    # ohne Passwort keine Weboberfläche
    w = Web({})
    fritzbox.poll_wifi({}, {}, wlan, w, now=10_000)
    assert w.n == 0


def test_asus_radios_and_survey(monkeypatch):
    data = {"wl0_ssid": "Heim", "wl0_chanspec": "0", "wl0_channel": "0", "wl0_nband": "2", "wl0_hwaddr": "aa:00:00:00:00:02",
            "wl1_ssid": "Heim", "wl1_chanspec": "36/80", "wl1_nband": "1", "wl2_ssid": "Aus", "wl2_chanspec": "149", "wl2_radio": "0"}
    r = asuswrt.wifi_radios(data, ["11", "36"])
    assert [(x["channel"], x["band"], x["width"]) for x in r] == [(11, "2.4", 20), (36, "5", 80)] and r[0]["bssid"] == "AA:00:00:00:00:02"
    assert asuswrt.wifi_radios(data)[0]["channel"] == 36  # ohne Steuerkanal fällt Funknetz 0 weg (Kanal 0)
    assert any(f["key"] == "wifi_scan" and f["default"] == "no" for f in asuswrt.FIELDS)

    class R:
        text = 'var aplist = [["Nachbar","6","b/g/n","WPA2","-61","BB:00:00:00:00:0B"],["Na\\"me","44","ac","WPA2"]];'

    class Cl:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def get(self, *a, **kw):
            return R()
    monkeypatch.setattr(asuswrt, "_client", lambda conf: Cl())
    s = asuswrt.site_survey(dict(host="192.0.2.1"), "tok")
    assert s[0] == dict(ssid="Nachbar", channel=6, band="", signal=-61, bssid="BB:00:00:00:00:0B") and s[1]["channel"] == 44


def test_report_route_and_dashboard():
    cl = login("wifi@x.de")
    pid = cl.post("/api/profiles", json={"name": "wifi"}, headers=H).json()["profile"]["id"]
    fb = cl.post(f"/api/profiles/{pid}/devices", json={"name": "FRITZ!Box", "type": "router"}, headers=H).json()["id"]
    asus = cl.post(f"/api/profiles/{pid}/devices", json={"name": "ASUS-AP", "type": "ap"}, headers=H).json()["id"]
    with db() as c:
        for name, drv, dev, res in [
                ("FRITZ!Box", "fritzbox", fb, dict(wifi_radios=[dict(ssid="Heim", channel=6)], wifi_scan_ts=1000,
                                                     wifi_neighbors=[dict(ssid="Nachbar", channel=6, signal=-50, bssid="BB:00:00:00:00:01")])),
                ("ASUS", "asuswrt", asus, dict(wifi_radios=[dict(ssid="Heim", channel=4)], wifi_scan_hint="Nachbarsuche nicht möglich: ConnectTimeout"))]:
            c.execute("INSERT INTO integrations(profile_id, driver, name, host, secret, options, created, device_id, state) VALUES(?,?,?,?,?,?,?,?,?)",
                      (pid, drv, name, "192.0.2.1", integrations.security.encrypt("{}"), "{}", now(), dev, json.dumps({"result": res})))
    r = cl.get(f"/api/profiles/{pid}/wifi").json()
    assert [s["name"] for s in r["sources"]] == ["FRITZ!Box", "ASUS"] and r["sources"][1]["hint"].startswith("Nachbarsuche")
    assert {x["device"] for x in r["radios"]} == {"FRITZ!Box", "ASUS-AP"}
    w = next(w for w in r["warnings"] if w["kind"] == "own_overlap")
    assert w["level"] == "bad" and w["channel_a"] == 6 and w["channel_b"] == 4
    assert r["neighbors"][0]["seen_by"] == "FRITZ!Box"
    d = cl.get(f"/api/profiles/{pid}/dashboard").json()
    assert any(x["kind"] == "own_overlap" for x in d["wifi"])
    # fremdes Profil: kein Zugriff
    with db() as c:
        users.create(c, "wifi2@x.de", "passwort123", is_admin=False)
    other = TestClient(main.app)
    other.post("/api/auth/login", json={"email": "wifi2@x.de", "password": "passwort123"}, headers=H)
    assert other.get(f"/api/profiles/{pid}/wifi").status_code in (403, 404)
    # _slim behält die WLAN-Felder
    out = integrations._slim("fritzbox", dict(wifi_radios=[1], wifi_neighbors=[], wifi_scan_ts=5))
    assert out["wifi_radios"] == [1] and out["wifi_scan_ts"] == 5
