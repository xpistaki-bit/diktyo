"""Auffälligkeiten: Normalwerte lernen (rückwirkend), Spitzen erst beim zweiten Treffer melden, nur nach oben und mit
Mindestabstand, Anwesenheit zu ungewohnter Zeit / ungewohnt abwesend, neue Ports, anderer DHCP-Fingerabdruck,
„ist normal“, „nicht mehr melden“, Einstellungen, Übersicht, Zugriff."""
import datetime as dt
import json
import random
import time

from fastapi.testclient import TestClient

from app import anomaly, changes, integrations, main, metrics, users
from app.db import db, now
from tests.test_m6 import H, login


def iso(ts):
    return dt.datetime.fromtimestamp(ts).astimezone().isoformat(timespec="seconds")


def _profile(email):
    cl = login(email)
    pid = cl.post("/api/profiles", json={"name": email}, headers=H).json()["profile"]["id"]
    return cl, pid


def _events(pid):
    with db() as c:
        return [json.loads(r["data"]) for r in c.execute("SELECT data FROM events WHERE profile_id=? AND kind='anomaly' ORDER BY id", (pid,))]


def test_helpers():
    assert anomaly.unit_of("i3:wan:tx") == "bps" and anomaly.unit_of("q:1.1.1.1:loss") == "%" and anomaly.unit_of("k2:ms") == "ms"
    assert anomaly.unit_of("d4:power") == "W" and anomaly.unit_of("i1:disk_temp_max") == "°C" and anomaly.unit_of("i1:dns:qpm") == ""
    assert abs(anomaly.itf(anomaly.tf(5e6, "bps"), "bps") - 5e6) < 1 and anomaly.tf(12, "ms") == 12
    assert anomaly.fmt(48e6, "bps") == "48 Mbit/s" and anomaly.fmt(2.5e6, "bps", "en") == "2.5 Mbit/s" and anomaly.fmt(3.25, "%") == "3,2 %"
    assert not anomaly.included("d5:rtt") and not anomaly.included("i2:vol:data:pct") and anomaly.included("q:192.0.2.1:rtt")
    assert not anomaly.included("i1:wan:rx", {"i1:wan:rx"})
    # nur nach oben, mit Mindestabstand in echten Einheiten
    base = (anomaly.tf(1e6, "bps"), 0.05, 6, "day")
    assert anomaly.judge(base, 40e6, "bps", 4)["hit"]
    assert not anomaly.judge(base, 2.2e6, "bps", 4)["hit"]          # mehr als doppelt, aber nur 1,2 Mbit/s mehr
    assert not anomaly.judge(base, 0, "bps", 4)["hit"]               # nach unten: keine Meldung
    assert not anomaly.judge((20.0, 1.0, 6, "day"), 30, "ms", 4)["hit"] and anomaly.judge((20.0, 1.0, 6, "day"), 60, "ms", 4)["hit"]
    # Anwesenheit je Stunde aus Online/Offline-Wechseln
    h0 = 1000
    ev = [(h0 * 3600 + 600, 1), ((h0 + 2) * 3600 + 100, 0), ((h0 + 4) * 3600 + 3000, 1)]
    assert anomaly.presence_hours(ev, h0 - 1, h0 + 6) == {h0: 1, h0 + 1: 1, h0 + 2: 1, h0 + 3: 0, h0 + 4: 1, h0 + 5: 1}


def test_metric_spike():
    cl, pid = _profile("anom@x.de")
    with db() as c:
        iid = c.execute("INSERT INTO integrations(profile_id, driver, name, host, secret, options, created) VALUES(?,?,?,?,?,?,?)",
                        (pid, "fritzbox", "FRITZ!Box", "192.0.2.1", integrations.security.encrypt("{}"), "{}", now())).lastrowid
    key = f"i{iid}:wan:tx"
    t0 = (int(time.time()) // 3600) * 3600 + 2400  # 40 Minuten in der Stunde: die Spitze liegt ganz in der laufenden Stunde
    rnd = random.Random(1)
    with db() as c:
        for ts in range(t0 - 6 * 86400, t0 - 1800, 600):  # sechs Tage um 1 Mbit/s
            metrics.put(c, pid, {key: 1e6 * (0.7 + 0.6 * rnd.random())}, ts=ts)
        for ts in range(t0 - 1500, t0 + 1, 300):  # letzte halbe Stunde 40 Mbit/s
            metrics.put(c, pid, {key: 40e6}, ts=ts)
    assert anomaly.run(pid, now_ts=t0, force=True) == dict(new=0)  # erster Treffer: noch nicht gemeldet
    with db() as c:
        assert c.execute("SELECT status FROM anomalies WHERE profile_id=?", (pid,)).fetchone()["status"] == "pending"
        assert c.execute("SELECT MAX(n) FROM anomaly_base WHERE profile_id=? AND key=?", (pid, key)).fetchone()[0] >= 6
        for ts in range(t0 + 300, t0 + 901, 300):
            metrics.put(c, pid, {key: 42e6}, ts=ts)
    assert anomaly.run(pid, now_ts=t0 + 900, force=True) == dict(new=1)
    ev = _events(pid)
    assert len(ev) == 1 and ev[0]["text_de"].startswith("FRITZ!Box: Internet ↑ Upload: 4") and "üblich um diese Zeit" in ev[0]["text_de"]
    assert "usual at this time" in ev[0]["text_en"]
    r = cl.get(f"/api/profiles/{pid}/anomalies").json()
    assert r["items"][0]["status"] == "open" and r["learning"]["series_ready"] == 1 and r["settings"]["sensitivity"] == "medium"
    assert cl.get(f"/api/profiles/{pid}/dashboard").json()["anomalies"][0]["kind"] == "metric"
    # die Spitzenstunde wird nicht als normal gelernt; wieder normal -> vorbei
    with db() as c:
        for ts in range(t0 + 2400, t0 + 4500, 300):
            metrics.put(c, pid, {key: 1e6}, ts=ts)
    anomaly.run(pid, now_ts=t0 + 4500, force=True)
    with db() as c:
        row = c.execute("SELECT * FROM anomalies WHERE profile_id=?", (pid,)).fetchone()
        assert row["status"] == "closed" and row["closed_ts"]
        hod, _ = anomaly._slots(t0)
        assert anomaly.itf(anomaly._base(c, pid, key, hod)["mean"], "bps") < 3e6
        before = anomaly._base(c, pid, key, hod)["mean"]
    # „ist normal“: Wert wird mitgelernt, 6 Stunden Ruhe
    aid = row["id"]
    r = cl.post(f"/api/profiles/{pid}/anomalies/{aid}/normal", headers=H).json()
    assert r["items"][0]["status"] == "normal"
    with db() as c:
        assert anomaly._base(c, pid, key, hod)["mean"] > before and anomaly._seen(c, pid, f"mute:{key}") > time.time()
    # „nicht mehr melden“ schließt die Messreihe aus, Einstellungen nehmen sie wieder auf
    r = cl.post(f"/api/profiles/{pid}/anomalies/{aid}/exclude", headers=H).json()
    assert r["settings"]["exclude"] == [key] and r["excluded"][0]["label_de"] == "FRITZ!Box: Internet ↑ Upload"
    r = cl.put(f"/api/profiles/{pid}/anomalies/settings", json={"exclude": [], "sensitivity": "high", "enabled": False}, headers=H).json()
    assert r["settings"] == dict(enabled=False, sensitivity="high", exclude=[])
    assert anomaly.run(pid, now_ts=t0 + 9000, force=True) is None  # ausgeschaltet: nichts
    assert cl.get(f"/api/profiles/{pid}/dashboard").json()["anomalies"] == []
    assert cl.post(f"/api/profiles/{pid}/anomalies/999999/normal", headers=H).status_code == 404
    # fremder Nutzer ohne Profilrechte
    with db() as c:
        users.create(c, "anom2@x.de", "passwort123", is_admin=False)
    other = TestClient(main.app)
    other.post("/api/auth/login", json={"email": "anom2@x.de", "password": "passwort123"}, headers=H)
    assert other.get(f"/api/profiles/{pid}/anomalies").status_code == 404


def test_presence_ports_identity():
    cl, pid = _profile("anom3@x.de")
    lap = cl.post(f"/api/profiles/{pid}/devices", json={"name": "Laptop", "type": "laptop", "mac": "BB:BB:BB:00:00:01"}, headers=H).json()["id"]
    nas = cl.post(f"/api/profiles/{pid}/devices", json={"name": "NAS", "type": "nas", "mac": "BB:BB:BB:00:00:02"}, headers=H).json()["id"]
    midnight = dt.datetime.combine(dt.date.today(), dt.time()).astimezone()
    t0 = (midnight + dt.timedelta(hours=3, minutes=30)).timestamp()  # 3:30 Uhr
    with db() as c:
        for d in range(1, 11):  # Laptop: täglich 8–22 Uhr; NAS: immer an
            day = midnight - dt.timedelta(days=d)
            c.execute("INSERT INTO status_events(device_id, ts, online, source) VALUES(?,?,1,'ping')", (lap, (day + dt.timedelta(hours=8)).isoformat()))
            c.execute("INSERT INTO status_events(device_id, ts, online, source) VALUES(?,?,0,'ping')", (lap, (day + dt.timedelta(hours=22)).isoformat()))
        c.execute("INSERT INTO status_events(device_id, ts, online, source) VALUES(?,?,1,'ping')", (nas, (midnight - dt.timedelta(days=11)).isoformat()))
        c.execute("INSERT INTO status_events(device_id, ts, online, source) VALUES(?,?,1,'ping')", (lap, iso(t0 - 600)))
        c.execute("INSERT INTO status_events(device_id, ts, online, source) VALUES(?,?,0,'ping')", (nas, iso(t0 - 7200)))
        c.execute("UPDATE devices SET online=1 WHERE id=?", (lap,))
        c.execute("UPDATE devices SET online=0 WHERE id=?", (nas,))
        c.execute("INSERT INTO dhcp_seen(profile_id, mac, first_seen, last_seen, prl, vendor, os) VALUES(?,?,?,?,?,?,?)",
                  (pid, "BB:BB:BB:00:00:01", t0, t0, "1,3,6,15,26,28,51,58,59,43", "android-dhcp-14", "Android"))
    assert anomaly.run(pid, now_ts=t0, force=True) == dict(new=2)
    kinds = {e["what"]: e for e in _events(pid)}
    assert set(kinds) == {"presence_on", "presence_off"}
    assert kinds["presence_on"]["text_de"].startswith("Laptop ist online – um 3 Uhr sonst nie")
    assert kinds["presence_off"]["text_en"].startswith("NAS has been missing")
    # neue Ports und anderer Fingerabdruck
    with db() as c:
        changes.record(c, pid, lap, "changed", "ports", "22", "22, 3389", "nmap", None, dict(opened=[3389], closed=[]))
        c.execute("UPDATE dhcp_seen SET prl='1,3,6,15,31,33,43,44,46,47,119,121,249,252', vendor='MSFT 5.0', os='Windows' WHERE mac=?",
                  ("BB:BB:BB:00:00:01",))
    assert anomaly.run(pid, now_ts=t0 + 900, force=True) == dict(new=2)
    ev = _events(pid)[2:]
    assert {e["what"] for e in ev} == {"ports_new", "identity"}
    idt = next(e for e in ev if e["what"] == "identity")
    assert "Android → Windows" in idt["text_de"] and "BB:BB:BB:00:00:01" in idt["text_de"]
    assert next(e for e in ev if e["what"] == "ports_new")["text_de"] == "Laptop: neue offene Ports 3389"
    # gleicher Stand: nichts Neues; „nicht mehr melden“ beim Laptop schließt alle seine offenen Funde
    assert anomaly.run(pid, now_ts=t0 + 1800, force=True) == dict(new=0)
    r = cl.get(f"/api/profiles/{pid}/anomalies").json()
    aid = next(x["id"] for x in r["items"] if x["kind"] == "presence_on")
    r = cl.post(f"/api/profiles/{pid}/anomalies/{aid}/exclude", headers=H).json()
    assert r["settings"]["exclude"] == [f"d{lap}"] and r["excluded"][0]["label_de"] == "Laptop"
    assert {x["kind"] for x in r["items"] if x["status"] == "open"} == {"presence_off"}
    # NAS wieder da -> vorbei
    with db() as c:
        c.execute("UPDATE devices SET online=1 WHERE id=?", (nas,))
    anomaly.run(pid, now_ts=t0 + 2700, force=True)
    assert not [x for x in cl.get(f"/api/profiles/{pid}/anomalies").json()["items"] if x["status"] == "open"]
