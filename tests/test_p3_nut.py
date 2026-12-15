"""USV über NUT gegen einen nachgebildeten upsd (lokaler TCP-Server): Protokoll, Anmeldung, Übernahme, Ereignisse."""
import json
import socket
import threading

import time

import pytest

from app import integrations
from app.db import db, now
from app.drivers import nut
from app.drivers.controller import DriverError
from tests.test_m6 import H, login

VARS = {"ups.status": "OL CHRG", "battery.charge": "100", "battery.runtime": "1800", "ups.load": "23", "ups.realpower.nominal": "900",
        "input.voltage": "231.0", "device.mfr": "EATON", "device.model": "Ellipse PRO 1600", "device.serial": "G355K01234", "ups.firmware": "02",
        "battery.date": "2023/05/01"}


class Upsd:
    def __init__(self, need_user=False):
        self.vars, self.need_user, self.seen = dict(VARS), need_user, []
        self.srv = socket.socket()
        self.srv.bind(("127.0.0.1", 0))
        self.srv.listen(4)
        self.port = self.srv.getsockname()[1]
        threading.Thread(target=self.loop, daemon=True).start()

    def loop(self):
        while True:
            try:
                conn, _ = self.srv.accept()
            except OSError:
                return
            threading.Thread(target=self.handle, args=(conn,), daemon=True).start()

    def handle(self, conn):
        f, user = conn.makefile("rwb"), None
        for raw in f:
            ln = raw.decode().strip()
            self.seen.append(ln)
            out = []
            if ln.startswith("USERNAME"):
                user = ln.split(" ", 1)[1]; out = ["OK"]
            elif ln.startswith("PASSWORD"):
                out = ["OK"] if ln.endswith("secret") else ["ERR INVALID-PASSWORD"]
            elif self.need_user and user is None:
                out = ["ERR ACCESS-DENIED"]
            elif ln == "LIST UPS":
                out = ["BEGIN LIST UPS", 'UPS eaton "Eaton \\"Rack\\" USV"', "END LIST UPS"]
            elif ln.startswith("LIST VAR"):
                name = ln.split()[2]
                if name != "eaton":
                    out = ["ERR UNKNOWN-UPS"]
                else:
                    out = [f"BEGIN LIST VAR {name}"] + [f'VAR {name} {k} "{v}"' for k, v in self.vars.items()] + [f"END LIST VAR {name}"]
            elif ln == "LOGOUT":
                f.write(b"OK Goodbye\n"); f.flush(); break
            f.write("".join(x + "\n" for x in out).encode()); f.flush()
        conn.close()


def test_split_quoted():
    assert nut.split_quoted('UPS eaton "Eaton \\"Rack\\" USV"') == ["UPS", "eaton", 'Eaton "Rack" USV']
    assert nut.split_quoted('VAR u x ""') == ["VAR", "u", "x", ""]


def test_poll_and_errors():
    d = Upsd(need_user=True)
    conf = {"host": "127.0.0.1", "port": d.port, "username": "monuser", "password": "secret"}
    res, m, _ = nut.poll(conf, {})
    u = res["ups"][0]
    assert u["name"] == "eaton" and u["desc"] == 'Eaton "Rack" USV' and u["state"] == "am Netz, lädt" and not u["on_battery"]
    assert (u["charge"], u["runtime_s"], u["load"], u["power_w"], u["input_v"]) == (100, 1800, 23, 207, 231)
    assert u["model"] == "Ellipse PRO 1600" and u["battery_date"] == "2023/05/01" and m == {"ups": 1, "on_battery": 0}
    for _ in range(50):  # der Testserver liest LOGOUT in seinem eigenen Thread – kurz warten statt Wettlauf
        if d.seen and d.seen[-1] == "LOGOUT":
            break
        time.sleep(.02)
    assert d.seen[-1] == "LOGOUT"
    with pytest.raises(DriverError, match="Passwort abgelehnt"):
        nut.poll({**conf, "password": "x"}, {})
    with pytest.raises(DriverError, match="Zugriff verweigert"):
        nut.poll({"host": "127.0.0.1", "port": d.port}, {})
    with pytest.raises(DriverError, match="kennt der NUT-Server nicht"):
        nut.poll({**conf, "ups": "apc"}, {})


def test_apply_and_events():
    d = Upsd()
    cl = login("nut@x.de")
    pid = cl.post("/api/profiles", json={"name": "USV"}, headers=H).json()["profile"]["id"]
    with db() as c:
        iid = c.execute("""INSERT INTO integrations(profile_id, driver, name, host, port, username, secret, options, created) VALUES(?,?,?,?,?,?,?,?,?)""",
                        (pid, "nut", "USV", "127.0.0.1", d.port, "", "", json.dumps({}), now())).lastrowid
    s = integrations.poll(iid)
    assert s["ups"] == 1 and s["new"] == 1
    d.vars.update({"ups.status": "OB DISCHRG", "battery.charge": "80", "battery.runtime": "1200"})
    integrations.poll(iid)
    d.vars.update({"ups.status": "OB LB", "battery.charge": "18"})
    integrations.poll(iid)
    d.vars.update({"ups.status": "OL CHRG", "battery.charge": "25"})
    assert integrations.poll(iid)["new"] == 0
    with db() as c:
        dev = c.execute("SELECT * FROM devices WHERE profile_id=? AND type='ups'", (pid,)).fetchall()
        ev = [json.loads(r["data"])["text_de"] for r in c.execute("SELECT data FROM events WHERE profile_id=? AND kind='ups_power' ORDER BY id", (pid,))]
    assert len(dev) == 1 and dev[0]["manufacturer"] == "EATON" and dev[0]["name"] == 'Eaton "Rack" USV'
    assert json.loads(dev[0]["data"])["ups"]["charge"] == 25
    assert ev[0].startswith("läuft auf Akku") and "20 min" in ev[0] and ev[1].startswith("Akku schwach") and ev[2].startswith("Strom zurück") and len(ev) == 3
