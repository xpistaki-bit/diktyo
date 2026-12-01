"""Regeln: „Gerät offline seit N min -> Aktion“ und „Dienst-Prüfung gestört -> Aktion“; einmal je Ausfall, Pause,
Höchstzahl je Tag, Massenausfall, Uplink ebenfalls offline, Port aus mit automatischem Zurückschalten, Meldung, Liste, Rechte."""
import datetime as dt
import json

from app import actions, rules
from app.db import db
from app.drivers import snmp
from tests.test_m6 import H, login
from tests.test_p2_actions import _setup


def _offline(c, did, minutes, online_before=True):
    t = dt.datetime.now().astimezone()
    if online_before:
        c.execute("INSERT INTO status_events(device_id, ts, online, source) VALUES(?,?,1,'ping')",
                  (did, (t - dt.timedelta(minutes=minutes + 60)).isoformat(timespec="seconds")))
    c.execute("INSERT INTO status_events(device_id, ts, online, source) VALUES(?,?,0,'ping')",
              (did, (t - dt.timedelta(minutes=minutes)).isoformat(timespec="seconds")))
    c.execute("UPDATE devices SET online=0 WHERE id=?", (did,))


def _online(c, did, ago=10):
    """Wieder online – vor „ago“ Minuten, damit ein danach eingetragener Ausfall („vor 4 Minuten“) zeitlich folgt.
    Ältere Meldungen des Geräts fallen weg, damit die Abfolge im Test eindeutig bleibt."""
    c.execute("DELETE FROM status_events WHERE device_id=?", (did,))
    c.execute("INSERT INTO status_events(device_id, ts, online, source) VALUES(?,?,1,'ping')",
              (did, (dt.datetime.now().astimezone() - dt.timedelta(minutes=ago)).isoformat(timespec="seconds")))
    c.execute("UPDATE devices SET online=1 WHERE id=?", (did,))


def _rule(pid):
    with db() as c:
        return dict(c.execute("SELECT * FROM rules WHERE profile_id=? ORDER BY id DESC", (pid,)).fetchone())


def test_rule_offline_poe_cycle(monkeypatch):
    monkeypatch.setattr(actions, "_own_addresses", lambda: (set(), set()))
    calls = []
    monkeypatch.setattr(snmp, "action", lambda conf, state, kind, params: calls.append((kind, dict(params))) or "ok")
    cl = login()
    pid, P, d = _setup(cl, "Regeln")
    with db() as c:
        for did in (d["fb"], d["sw"]):
            c.execute("UPDATE devices SET online=1 WHERE id=?", (did,))
    tv = {a["label"]: a for a in cl.get(f"{P}/devices/{d['tv']}/actions").json()["actions"]}
    # nicht jede Aktion taugt für eine Regel; Grenzen werden geprüft
    r = cl.post(f"{P}/devices/{d['tv']}/rules", json={"key": tv["Internetzugang sperren"]["key"], "trigger": "offline"}, headers=H)
    assert r.status_code == 400 and "eignet sich nicht" in r.json()["error"]
    r = cl.post(f"{P}/devices/{d['tv']}/rules", json={"key": tv["PoE an Port 5 neu starten"]["key"], "trigger": "offline", "cooldown_min": 1}, headers=H)
    assert r.status_code == 400
    x = cl.post(f"{P}/devices/{d['tv']}/rules", json={"key": tv["PoE an Port 5 neu starten"]["key"], "trigger": "offline", "delay_min": 3}, headers=H).json()
    assert x["trigger"] == "offline" and x["trigger_device"] == "Fernseher" and x["kind"] == "poe_cycle" and not x["restores"]
    dup = cl.post(f"{P}/devices/{d['tv']}/rules", json={"key": tv["PoE an Port 5 neu starten"]["key"], "trigger": "offline", "delay_min": 5}, headers=H)
    assert dup.status_code == 400 and "gibt es schon" in dup.json()["error"]

    # online bzw. erst 1 Minute offline: nichts
    assert rules.run_due(lambda *a: None) == 0
    with db() as c:
        _offline(c, d["tv"], 1)
    assert rules.run_due(lambda *a: None) == 0
    # seit 5 Minuten offline: einmal PoE neu starten, Meldung
    with db() as c:
        _offline(c, d["tv"], 5, online_before=False)
    assert rules.run_due(lambda *a: None) == 1 and calls[-1][0] == "poe_cycle"
    assert rules.run_due(lambda *a: None) == 0  # derselbe Ausfall: nicht noch einmal
    r = _rule(pid)
    assert r["state"] == "fired" and "ausgeführt" in r["last_result"] and r["runs_today"] == 1
    with db() as c:
        ev = json.loads(c.execute("SELECT data FROM events WHERE profile_id=? AND kind='rule_fired'", (pid,)).fetchone()["data"])
        act = c.execute("SELECT label, status FROM actions WHERE profile_id=? ORDER BY id DESC", (pid,)).fetchone()
    assert ev["name"] == "Fernseher" and ev["ok"] and act["label"].startswith("Regel: PoE") and act["status"] == "done"
    # wieder online -> in Ordnung; neuer Ausfall in der Pause -> übersprungen
    with db() as c:
        _online(c, d["tv"])
    rules.run_due(lambda *a: None)
    assert _rule(pid)["state"] == "ok" and "wieder in Ordnung" in _rule(pid)["last_result"]
    with db() as c:
        _offline(c, d["tv"], 4, online_before=False)
    assert rules.run_due(lambda *a: None) == 0 and "Pause" in _rule(pid)["last_result"]
    # nach der Pause: wieder; Höchstzahl je Tag greift
    with db() as c:
        c.execute("UPDATE rules SET last_run=?, max_per_day=2", ((dt.datetime.now().astimezone() - dt.timedelta(hours=2)).isoformat(),))
    assert rules.run_due(lambda *a: None) == 1
    with db() as c:
        _online(c, d["tv"])
    rules.run_due(lambda *a: None)
    with db() as c:
        _offline(c, d["tv"], 6, online_before=False)  # neuer Ausfall (anderer Beginn als der vorige)
        c.execute("UPDATE rules SET last_run=?", ((dt.datetime.now().astimezone() - dt.timedelta(hours=2)).isoformat(),))
    assert rules.run_due(lambda *a: None) == 0 and "heute schon 2×" in _rule(pid)["last_result"]
    # Uplink (Switch) ebenfalls offline -> übersprungen
    with db() as c:
        c.execute("UPDATE rules SET runs_today=0, max_per_day=5")
        _offline(c, d["sw"], 10)
    assert rules.run_due(lambda *a: None) == 0 and "übergeordnetes Gerät „Switch“" in _rule(pid)["last_result"]
    # Massenausfall -> übersprungen
    with db() as c:
        _online(c, d["sw"])
        for i in range(4):
            c.execute("INSERT INTO devices(profile_id, name, type, status, online, created, updated) VALUES(?,?,?,?,0,datetime('now'),datetime('now'))",
                      (pid, f"Weg {i}", "other", "confirmed"))
    assert rules.run_due(lambda *a: None) == 0 and "viele Geräte gleichzeitig offline" in _rule(pid)["last_result"]
    # Liste, pausieren, löschen
    lst = cl.get(f"{P}/rules").json()["rules"]
    assert len(lst) == 1 and cl.get(f"{P}/rules", params={"device_id": d["tv"]}).json()["rules"][0]["id"] == x["id"]
    assert cl.put(f"{P}/rules/{x['id']}", json={"enabled": False}, headers=H).json()["enabled"] is False
    assert cl.delete(f"{P}/rules/{x['id']}", headers=H).json() == {"ok": True}


def test_rule_check_down_port_restart(monkeypatch):
    monkeypatch.setattr(actions, "_own_addresses", lambda: (set(), set()))
    calls = []
    monkeypatch.setattr(snmp, "action", lambda conf, state, kind, params: calls.append((kind, dict(params))) or "ok")
    cl = login()
    pid, P, d = _setup(cl, "Regeln-Prüfung")
    with db() as c:
        c.execute("UPDATE devices SET online=1 WHERE profile_id=?", (pid,))
        cid = c.execute("""INSERT INTO service_checks(profile_id, device_id, kind, port, created, status, since)
                           VALUES(?,?,'http',8080,datetime('now'),'down',?)""",
                        (pid, d["tv"], (dt.datetime.now().astimezone() - dt.timedelta(minutes=10)).isoformat(timespec="seconds"))).lastrowid
    tv = {a["label"]: a for a in cl.get(f"{P}/devices/{d['tv']}/actions").json()["actions"]}
    assert cl.post(f"{P}/devices/{d['tv']}/rules", json={"key": tv["Switch-Port 5 abschalten"]["key"], "trigger": "check_down", "check_id": 999},
                   headers=H).status_code == 400
    x = cl.post(f"{P}/devices/{d['tv']}/rules", json={"key": tv["Switch-Port 5 abschalten"]["key"], "trigger": "check_down", "check_id": cid},
                headers=H).json()
    assert x["check"] == "HTTP 8080" and x["restores"]
    assert rules.run_due(lambda *a: None) == 1 and calls[-1] == ("port", {"ifindex": 105, "port_no": 5, "up": False})
    with db() as c:
        a = c.execute("SELECT undo_at FROM actions WHERE profile_id=? ORDER BY id DESC", (pid,)).fetchone()
    assert a["undo_at"]  # Port kommt nach 1 Minute automatisch wieder
    assert "HTTP 8080 gestört" in _rule(pid)["last_result"]
    # Prüfung wieder in Ordnung
    with db() as c:
        c.execute("UPDATE service_checks SET status='up' WHERE id=?", (cid,))
    rules.run_due(lambda *a: None)
    assert _rule(pid)["state"] == "ok"
