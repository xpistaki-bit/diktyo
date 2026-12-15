"""WLAN-Kanäle: Zusatz-SSIDs derselben Hardware gelten als eigen, Bewertung je Funknetz, FRITZ!Box-Nachbarliste an
wechselnden Stellen und Aufbau-Hinweis, wenn sie fehlt."""
from app import wifichan
from app.drivers import fritzbox


def test_same_hardware_and_verdict():
    radios = [dict(device="Mesh", device_id=2, ssid="Heim", channel=13, bssid="E2:AA:BB:CC:DD:10"),
              dict(device="Box", device_id=1, ssid="Box", channel=1)]
    nb = [dict(ssid="Heim-IoT", bssid="92:AA:BB:CC:DD:12", channel=13, signal=-50),   # Zusatz-SSID desselben Geräts
          dict(ssid="Fremd", bssid="10:20:30:40:50:60", channel=13, signal=-70),
          dict(ssid="Fremd2", bssid="92:AA:BB:CC:DD:90", channel=11, signal=-80)]     # gleiche Mitte, aber weit entferntes letztes Byte
    r = wifichan.analyze(radios, nb)
    own = {n["ssid"]: n["own"] for n in r["neighbors"]}
    assert own == {"Heim-IoT": True, "Fremd": False, "Fremd2": False}
    v = {x["device"]: x for x in r["radios"]}
    assert v["Mesh"]["same"] == 1 and v["Mesh"]["strongest"] == -70 and v["Mesh"]["verdict"] in ("ok", "busy")
    assert v["Box"]["verdict"] == "good" and r["neighbor_bands"] == {"2.4": 3}
    # ohne Nachbarn: „unbekannt“ statt „passt“, kein Vorschlag
    r2 = wifichan.analyze(radios, [])
    assert {x["verdict"] for x in r2["radios"]} == {"unknown"} and all(x["suggest"] is None for x in r2["radios"])


class Web:
    def __init__(self, answers):
        self.answers, self.calls = answers, []

    def page(self, name, xhr="all"):
        self.calls.append((name, xhr))
        a = self.answers.get((name, xhr))
        if isinstance(a, Exception):
            raise a
        return a


def test_fritzbox_neighbour_source_probe():
    wlan = [dict(index=1, ssid="Heim", channel=6, enabled=True)]
    lst = {"data": {"environment": {"list": [{"ssid": "N", "mac": "10:20:30:40:50:61", "channel": 1, "rssi": -70}]}}}
    web = Web({("chan", "all"): {"data": {"24ghz": {"channel": 6}}}, ("chan", "environment"): lst})
    st = {}
    _, nb, _, hint = fritzbox.poll_wifi(dict(password="x"), st, wlan, web, now=10_000)
    assert len(nb) == 1 and hint is None and st["wifi_src"] == ["chan", "environment"]
    # nächster Abruf fragt die gefundene Quelle zuerst
    web2 = Web({("chan", "environment"): lst})
    fritzbox.poll_wifi(dict(password="x"), st, wlan, web2, now=20_000)
    assert web2.calls == [("chan", "environment")]
    # nirgends gefunden: Hinweis mit dem Aufbau der Antworten (ohne Werte)
    web3 = Web({("chan", "all"): {"data": {"24ghz": {"channel": 6, "ssid": "geheim"}, "hasAirtime": True}}})
    _, nb3, _, hint = fritzbox.poll_wifi(dict(password="x"), {}, wlan, web3, now=10_000)
    assert nb3 == [] and "data.24ghz{channel,ssid}" in hint and "geheim" not in hint
