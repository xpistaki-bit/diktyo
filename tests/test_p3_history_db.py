"""Verlauf löschen: der letzte Online/Offline-Stand je Gerät bleibt für die Verfügbarkeit, steht aber nicht mehr im Verlauf;
Rückmeldung nennt, was blieb. 90-Tage-Aufräumung mit ISO-Zeitstempeln. Datenbank-Übersicht und Platz freigeben (Admin)."""
import datetime as dt

from app import changes, metrics
from app.db import db
from tests.test_m6 import H, login


def _iso(days_ago):
    return (dt.datetime.now().astimezone() - dt.timedelta(days=days_ago)).isoformat(timespec="seconds")


def test_history_clear_hides_baseline():
    cl = login()
    pid = cl.post("/api/profiles", json={"name": "Verlauf leeren"}, headers=H).json()["profile"]["id"]
    P = f"/api/profiles/{pid}"
    d = cl.post(f"{P}/devices", json={"status": "confirmed", "name": "NAS", "type": "nas"}, headers=H).json()["id"]
    with db() as c:
        for i, on in enumerate((1, 0, 1)):
            c.execute("INSERT INTO status_events(device_id, ts, online, source) VALUES(?,?,?,'scan')", (d, _iso(3 - i), on))
    assert sum(1 for x in cl.get(f"{P}/history?days=30").json()["items"] if x["cat"] == "status") == 3
    r = cl.delete(f"{P}/history?kinds=change,status,action,quarantine&older_than_days=0", headers=H).json()
    assert r["deleted"]["status"] >= 2 and r["kept"]["baseline"] == 1
    items = cl.get(f"{P}/history?days=30").json()["items"]
    assert not [x for x in items if x["cat"] == "status"]  # nichts mehr sichtbar
    with db() as c:  # aber der letzte Stand ist noch da (Verfügbarkeit)
        assert c.execute("SELECT online, baseline FROM status_events WHERE device_id=?", (d,)).fetchall()[0][:] == (1, 1)
        c.execute("INSERT INTO status_events(device_id, ts, online, source) VALUES(?,?,0,'scan')", (d, _iso(0)))
    items = cl.get(f"{P}/history?days=30").json()["items"]
    assert [x["kind"] for x in items if x["cat"] == "status"] == ["offline"]  # neue Ereignisse erscheinen wieder


def test_status_prune_keeps_last_state():
    cl = login()
    pid = cl.post("/api/profiles", json={"name": "Aufräumen"}, headers=H).json()["profile"]["id"]
    d = cl.post(f"/api/profiles/{pid}/devices", json={"status": "confirmed", "name": "Switch", "type": "switch"}, headers=H).json()["id"]
    with db() as c:
        for days in (200, 150, 100):
            c.execute("INSERT INTO status_events(device_id, ts, online, source) VALUES(?,?,1,'scan')", (d, _iso(days)))
        c.execute("INSERT INTO status_events(device_id, ts, online, source) VALUES(?,?,0,'scan')", (d, _iso(89.9)))
        metrics.prune(c)
        rows = c.execute("SELECT online, baseline FROM status_events WHERE device_id=? ORDER BY id", (d,)).fetchall()
    assert [tuple(r) for r in rows] == [(0, 0)]  # 89,9 Tage alt bleibt (das alte Format löschte am Grenztag falsch)
    with db() as c:
        c.execute("UPDATE status_events SET ts=? WHERE device_id=?", (_iso(120), d))
        metrics.prune(c)
        assert [tuple(r) for r in c.execute("SELECT online, baseline FROM status_events WHERE device_id=?", (d,))] == [(0, 1)]


def test_db_info_and_vacuum():
    cl = login()
    r = cl.get("/api/system/db", headers=H).json()
    assert r["bytes"] > 0 and r["files"]["db"] > 0 and r["tables"] and {x["key"] for x in r["retention"]} >= {"metrics", "status_events", "changes"}
    en = cl.get("/api/system/db", headers={**H, "X-Lang": "en"}).json()
    assert any(x["label"] == "Change history" for x in en["retention"])
    v = cl.post("/api/system/db/vacuum", headers=H).json()
    assert v["before"] > 0 and v["after"] > 0
    with db() as c:
        assert changes.kept(c, 1)["configs"] >= 0
