"""Internetsperre über MikroTik (Adressliste + Block-Regel) und Quarantäne über FRITZ!Box, OPNsense oder MikroTik –
je nachdem, in wessen Netz das neue Gerät liegt (Antworten nachgebildet, nur Dokumentations-/Privatadressen)."""
import json

import httpx
import pytest

from app import actions, integrations, quarantine
from app.db import db, now
from app.drivers import fritzbox, mikrotik, opnsense
from tests.test_m6 import H, login


class FakeROS:
    """REST-Schnittstelle von RouterOS 7: Filterregeln, Adressliste, Interface-Listen."""

    def __init__(self, rules=None, wan=True):
        self.rules = rules if rules is not None else [{".id": "*1", "chain": "forward", "action": "fasttrack-connection"},
                                                      {".id": "*2", "chain": "forward", "action": "accept"}]
        self.lst, self.posted, self.n = [], [], 10
        self.wan = wan

    def __call__(self, req):
        p = req.url.path.removeprefix("/rest/")
        if req.method == "POST":
            body = json.loads(req.content or b"{}")
            self.posted.append((p, body))
            if p == "ip/firewall/filter/add":
                self.rules.insert(0, dict(body, **{".id": "*99"}))
            elif p == "ip/firewall/address-list/add":
                self.n += 1
                self.lst.append(dict(body, **{".id": f"*{self.n:X}"}))
            elif p == "ip/firewall/address-list/remove":
                self.lst = [e for e in self.lst if e[".id"] != body["numbers"]]
            return httpx.Response(200, json=[])
        data = {"ip/firewall/filter": self.rules, "ip/firewall/address-list": self.lst,
                "interface/list": [{"name": "WAN"}, {"name": "LAN"}] if self.wan else [{"name": "LAN"}]}.get(p)
        return httpx.Response(200, json=data) if data is not None else httpx.Response(400, json={"message": "no such command"})


def _mock(monkeypatch, fake):
    monkeypatch.setattr(mikrotik, "_client", lambda conf: mikrotik._Conn(dict(conf, access="https"), http=httpx.Client(
        base_url="https://192.0.2.88/rest", auth=("diktyo", "x"), transport=httpx.MockTransport(fake))))


def test_mikrotik_internet_block(monkeypatch):
    conf = dict(host="192.0.2.88", username="diktyo", password="x", access="https")
    # Regel fehlt, „selbst anlegen“: Fehler mit Befehl, nichts eingetragen
    fake = FakeROS()
    _mock(monkeypatch, fake)
    with pytest.raises(mikrotik.DriverError) as ex:
        mikrotik.action(conf, {}, "internet", dict(ip="192.168.88.20", block=True))
    assert "src-address-list=diktyo-blocked" in str(ex.value) and not fake.lst
    # díktyo legt die Regel an: ganz oben, nur Richtung WAN; danach Eintrag in der Adressliste
    msg = mikrotik.action(dict(conf, block_rule="auto"), {}, "internet", dict(ip="192.168.88.20", block=True))
    assert fake.posted[0] == ("ip/firewall/filter/add", {"chain": "forward", "action": "drop", "src-address-list": "diktyo-blocked",
                                                         "comment": mikrotik.BLOCK_COMMENT, "out-interface-list": "WAN", "place-before": "*1"})
    assert [(e["list"], e["address"]) for e in fake.lst] == [("diktyo-blocked", "192.168.88.20")]
    assert msg.startswith("Internet für 192.168.88.20 gesperrt (Adressliste diktyo-blocked) – Block-Regel angelegt")
    # zweites Sperren: Regel und Eintrag schon da -> nichts doppelt
    mikrotik.action(dict(conf, block_rule="auto"), {}, "internet", dict(ip="192.168.88.20", block=True))
    assert len(fake.posted) == 2 and len(fake.lst) == 1
    # freigeben
    assert mikrotik.action(conf, {}, "internet", dict(ip="192.168.88.20", block=False)) == "Internet für 192.168.88.20 freigegeben (Adressliste diktyo-blocked)"
    assert fake.lst == [] and fake.posted[-1][0] == "ip/firewall/address-list/remove"
    # eigene Adressliste, Regel ohne WAN-Liste
    fake2 = FakeROS(rules=[], wan=False)
    _mock(monkeypatch, fake2)
    msg = mikrotik.action(dict(conf, block_rule="auto", block_list="gesperrt"), {}, "internet", dict(ip="10.0.0.5", block=True))
    assert "out-interface-list" not in fake2.posted[0][1] and "place-before" not in fake2.posted[0][1] and "ohne Interface-Liste" in msg
    assert fake2.lst[0]["list"] == "gesperrt"


def _integ(c, pid, driver, host, options, result):
    return c.execute("""INSERT INTO integrations(profile_id, driver, name, host, username, secret, options, state, created)
                        VALUES(?,?,?,?,?,?,?,?,?)""", (pid, driver, driver, host, "diktyo", integrations.security.encrypt(json.dumps({"password": "x"})),
                                                       json.dumps(dict(options, cfg_schedule="no")), json.dumps(dict(result=result)), now())).lastrowid


def test_quarantine_over_opnsense_and_mikrotik(monkeypatch):
    monkeypatch.setattr(actions, "_own_addresses", lambda: ({"192.168.178.2"}, set()))
    calls = []
    for drv in (fritzbox, opnsense, mikrotik):
        monkeypatch.setattr(drv, "action", lambda conf, state, kind, params, _d=drv.__name__.split(".")[-1]: calls.append((_d, dict(params))) or "ok")
    cl = login()
    pid = cl.post("/api/profiles", json={"name": "Gateways"}, headers=H).json()["profile"]["id"]
    P = f"/api/profiles/{pid}"
    # ohne passende Integration lässt sich die Quarantäne nicht einschalten
    assert cl.put(f"{P}/quarantine", json={"enabled": True}, headers=H).status_code == 400
    with db() as c:
        opn = _integ(c, pid, "opnsense", "10.10.0.1", {}, dict(ports=[dict(iface="lan", addr4="10.10.0.1/24"), dict(iface="wan", addr4="198.51.100.2/30")]))
    assert cl.get(f"{P}/quarantine").json()["available"] is False  # OPNsense ohne Alias reicht nicht
    with db() as c:
        c.execute("UPDATE integrations SET options=? WHERE id=?", (json.dumps(dict(block_alias="diktyo_block", cfg_schedule="no")), opn))
        mt = _integ(c, pid, "mikrotik", "192.168.88.1", dict(access="api"), dict(info=dict(networks=["192.168.88.1/24"])))
        fb = _integ(c, pid, "fritzbox", "192.168.178.1", {}, {})
        # MikroTik als Access Point im FRITZ!Box-Netz: dort sperrt die FRITZ!Box
        c.execute("UPDATE integrations SET state=? WHERE id=?", (json.dumps(dict(result=dict(info=dict(networks=["192.168.88.1/24", "192.168.178.5/24"])))), mt))
    q = cl.get(f"{P}/quarantine").json()
    assert q["available"] and {g["driver"] for g in q["gateways"]} == {"fritzbox", "opnsense", "mikrotik"}
    assert cl.put(f"{P}/quarantine", json={"enabled": True}, headers=H).json()["enabled"]
    mk = lambda name, ip: cl.post(f"{P}/devices", json={"name": name, "type": "phone", "status": "discovered",  # noqa: E731
                                                        "ips": [{"address": ip}]}, headers=H).json()["id"]
    a, b, f, x = mk("Tablet", "10.10.0.50"), mk("Kamera", "192.168.88.30"), mk("Handy", "192.168.178.40"), mk("Fremd", "172.16.5.5")
    quarantine.process(pid, lambda *m: None)
    assert sorted(calls) == sorted([("opnsense", {"ip": "10.10.0.50", "block": True}), ("mikrotik", {"ip": "192.168.88.30", "block": True}),
                                    ("fritzbox", {"ip": "192.168.178.40", "block": True})])
    lst = {d["device"]: d for d in cl.get(f"{P}/quarantine").json()["devices"]}
    assert set(lst) == {"Tablet", "Kamera", "Handy"} and lst["Kamera"]["integration_id"] == mt and lst["Kamera"]["via"] == "mikrotik"
    assert lst["Tablet"]["integration_id"] == opn and lst["Handy"]["integration_id"] == fb
    # IP-Wechsel im MikroTik-Netz: über dieselbe Integration nachziehen
    with db() as c:
        c.execute("UPDATE ip_addresses SET address='192.168.88.31' WHERE device_id=?", (b,))
    quarantine.process(pid, lambda *m: None)
    assert calls[-2:] == [("mikrotik", {"ip": "192.168.88.31", "block": True}), ("mikrotik", {"ip": "192.168.88.30", "block": False})]
    # übernehmen -> über OPNsense freigeben
    cl.post(f"{P}/inbox", json={"action": "confirm", "ids": [a]}, headers=H)
    quarantine.process(pid, lambda *m: None)
    assert calls[-1] == ("opnsense", {"ip": "10.10.0.50", "block": False})
    # Einzelaktion am Gerät im MikroTik-Netz, im FRITZ!Box-Netz keine doppelte MikroTik-Aktion
    acts = [y["label"] for y in cl.get(f"{P}/devices/{b}/actions").json()["actions"]]
    assert "Internetzugang sperren (MikroTik)" in acts and "Internetzugang freigeben (MikroTik)" in acts
    acts_f = [y["label"] for y in cl.get(f"{P}/devices/{f}/actions").json()["actions"]]
    assert "Internetzugang sperren" in acts_f and "Internetzugang sperren (MikroTik)" not in acts_f
    assert x
