"""Drucker über die Printer-MIB gegen nachgebildete Drucker: Füllstände, Sonderwerte, Seitenzähler, Meldungen, Übernahme, Ereignis."""
import json

import pytest

from app import integrations
from app.db import db, now
from app.drivers import printer as prn
from app.drivers import snmplib
from app.drivers.controller import DriverError
from tests.test_m6 import H, login

P = prn
LEVEL = {"toner": 1200}


def table(host):
    if host == "192.0.2.39":
        return None
    if host == "192.0.2.38":   # SNMP-Gerät, aber kein Drucker
        return {P.SYS_DESCR: b"Linux nas 5.10", P.SYS_NAME: b"nas"}
    t = {P.SYS_DESCR: b"Brother NC-8300h, Firmware Ver.1.12", P.SYS_NAME: b"BRN30055C000001",
         f"{P.HR_DESCR}.1": b"Brother HL-L2350DW series", f"{P.HR_PRINTER}.1": 3, f"{P.HR_STATUS}.1": 3,
         f"{P.SERIAL}.1": b"E78000A0N000001", f"{P.LIFE}.1.1": 4711,
         f"{P.IF_PHYS}.1": b"", f"{P.IF_PHYS}.2": bytes([0x30, 0x05, 0x5C, 0, 0, 1]),
         f"{P.SUP_DESCR}.1.1": b"Black Toner Cartridge", f"{P.SUP_MAX}.1.1": 12000, f"{P.SUP_LEVEL}.1.1": LEVEL["toner"], f"{P.SUP_CLASS}.1.1": 4,
         f"{P.SUP_DESCR}.1.2": b"Drum Unit", f"{P.SUP_MAX}.1.2": 12000, f"{P.SUP_LEVEL}.1.2": -3, f"{P.SUP_CLASS}.1.2": 4,
         f"{P.SUP_DESCR}.1.3": b"Waste Toner Box", f"{P.SUP_MAX}.1.3": 100, f"{P.SUP_LEVEL}.1.3": 30, f"{P.SUP_CLASS}.1.3": 3,
         f"{P.ALERT}.1.1": b"Toner Low", f"{P.ALERT}.1.2": b"Toner Low"}
    return t


class Fake(snmplib.Client):
    def get(self, *oids):
        t = table(self.host)
        if t is None:
            raise snmplib.SNMPError("Keine Antwort")
        return {o: t[o] for o in oids if o in t}

    def walk(self, base, max_rep=25, limit=20000):
        t = table(self.host) or {}
        return {o: v for o, v in t.items() if o.startswith(base + ".")}


@pytest.fixture(autouse=True)
def fake(monkeypatch):
    monkeypatch.setattr(prn.snmplib, "Client", Fake)
    LEVEL["toner"] = 1200


def test_printer_read():
    p = prn.read("192.0.2.30", {"community": "public"})
    assert p["model"] == "Brother HL-L2350DW series" and p["vendor"] == "Brother" and p["serial"] == "E78000A0N000001"
    assert p["mac"] == "30:05:5C:00:00:01" and p["pages"] == 4711 and p["state"] == "bereit" and p["device_state"] == "Warnung"
    s = {x["name"]: x for x in p["supplies"]}
    assert s["Black Toner Cartridge"]["percent"] == 10 and s["Black Toner Cartridge"]["color"] == "schwarz"
    assert s["Drum Unit"]["percent"] is None and s["Drum Unit"]["note"] == "vorhanden"
    assert s["Waste Toner Box"]["percent"] == 70 and s["Waste Toner Box"]["waste"]   # zu 30 % gefüllt -> 70 % Platz
    assert p["alerts"] == ["Toner Low"] and prn.low(p) == [("Black Toner Cartridge", 10)]
    assert prn.vendor("HP LaserJet Pro M404") == "HP" and prn.vendor("Hewlett-Packard") == "HP" and prn.vendor("EPSON ET-2850") == "Epson"


def test_printer_poll_errors():
    res, m, _ = prn.poll({"host": "192.0.2.30, 192.0.2.38 192.0.2.39"}, {})
    assert m == {"printers": 1, "low": 1}
    errs = {e["ip"]: e["error"] for e in res["errors"]}
    assert "kein Drucker" in errs["192.0.2.38"] and errs["192.0.2.39"].startswith("keine SNMP-Antwort")
    with pytest.raises(DriverError, match="kein Drucker"):
        prn.poll({"host": "192.0.2.38"}, {})


def test_printer_apply_and_event():
    cl = login("printer@x.de")
    pid = cl.post("/api/profiles", json={"name": "Büro"}, headers=H).json()["profile"]["id"]
    with db() as c:
        iid = c.execute("""INSERT INTO integrations(profile_id, driver, name, host, username, secret, options, created) VALUES(?,?,?,?,?,?,?,?)""",
                        (pid, "printer", "Drucker", "192.0.2.30", "", integrations.security.encrypt(json.dumps({})), json.dumps({"community": "public"}), now())).lastrowid
    LEVEL["toner"] = 6000
    s = integrations.poll(iid)
    assert s["printers"] == 1 and s["new"] == 1 and s["low"] == 0
    LEVEL["toner"] = 900     # sinkt auf 8 % -> einmal melden
    integrations.poll(iid)
    integrations.poll(iid)
    with db() as c:
        ev = [json.loads(r["data"]) for r in c.execute("SELECT data FROM events WHERE profile_id=? AND kind='supply_low'", (pid,))]
        dev = c.execute("SELECT * FROM devices WHERE profile_id=? AND type='printer'", (pid,)).fetchall()
    assert len(ev) == 1 and ev[0]["supply"] == "Black Toner Cartridge" and ev[0]["level"] == 8
    assert len(dev) == 1 and dev[0]["manufacturer"] == "Brother" and json.loads(dev[0]["data"])["printer"]["pages"] == 4711
    view = cl.get(f"/api/profiles/{pid}/integrations").json()
    view = view.get("integrations", view) if isinstance(view, dict) else view
    r = next(x for x in view if x["id"] == iid)["result"]
    assert r["printers"][0]["supplies"][0]["percent"] == 8
