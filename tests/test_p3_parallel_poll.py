"""Integrationen parallel abfragen: eine langsame Integration hält die anderen nicht auf, keine doppelte Abfrage derselben
Integration (Hintergrunddienst und „Jetzt abfragen“), Dauer der Abfrage, Hänger werden erkannt und gemeldet."""
import json
import threading
import time

from app import integrations, worker
from app.db import db, now
from app.drivers import dnsfilter
from tests.test_m6 import H, login

RES = dict(info=dict(kind="pihole", version="6", blocking=True, window="24 h"), summary=dict(queries=1, blocked=0, pct=0, listed=0), clients=[],
           top_domains=[])


def _integ(pid, name, host):
    with db() as c:
        return c.execute("INSERT INTO integrations(profile_id, driver, name, host, secret, options, created) VALUES(?,?,?,?,?,?,?)",
                         (pid, "dnsfilter", name, host, integrations.security.encrypt("{}"), json.dumps({"kind": "pihole", "leases": "no"}), now())).lastrowid


def test_parallel_busy_and_hung(monkeypatch):
    cl = login("parallel@x.de")
    pid = cl.post("/api/profiles", json={"name": "Parallel"}, headers=H).json()["profile"]["id"]
    slow, fast = _integ(pid, "Langsam", "192.0.2.60"), _integ(pid, "Schnell", "192.0.2.61")
    gate, done = threading.Event(), []

    def fake_poll(conf, state):
        if conf["host"] == "192.0.2.60":
            gate.wait(10)  # hängt, bis der Test es freigibt
        done.append(conf["host"])
        return RES, {}, state
    monkeypatch.setattr(dnsfilter, "poll", fake_poll)

    # beide im Pool starten: die schnelle ist fertig, während die langsame noch läuft
    assert worker._submit(f"poll:{slow}", worker._poll_one, slow) and worker._submit(f"poll:{fast}", worker._poll_one, fast)
    assert not worker._submit(f"poll:{slow}", worker._poll_one, slow)  # läuft schon
    t0 = time.time()
    while "192.0.2.61" not in done and time.time() - t0 < 5:
        time.sleep(0.05)
    assert done == ["192.0.2.61"]
    # „Jetzt abfragen“ während der laufenden Abfrage: klare Rückmeldung statt doppelter Abfrage
    r = cl.post(f"/api/profiles/{pid}/integrations/{slow}/poll", headers=H)
    assert r.status_code == 409 and "gerade abgefragt" in r.json()["error"]
    x = next(i for i in cl.get(f"/api/profiles/{pid}/integrations").json()["integrations"] if i["id"] == slow)
    assert x["polling"] is not None and x["hung"] is False and x["hang_limit"] == 180
    # Hänger: Beginn künstlich zurückdatieren -> Störung vermerkt, nur einmal
    with db() as c:
        c.execute("UPDATE integrations SET poll_started=poll_started-400 WHERE id=?", (slow,))
    assert integrations.mark_hung(lambda *a: None) == 1 and integrations.mark_hung(lambda *a: None) == 0
    x = next(i for i in cl.get(f"/api/profiles/{pid}/integrations").json()["integrations"] if i["id"] == slow)
    assert x["hung"] is True and x["last_error"].startswith("Abfrage hängt seit 6 min – 192.0.2.60")
    # endet doch noch: Fehler und Hänger-Vermerk weg, Dauer gemerkt
    gate.set()
    t0 = time.time()
    while worker._running.get(f"poll:{slow}") and not worker._running[f"poll:{slow}"].done() and time.time() - t0 < 5:
        time.sleep(0.05)
    with db() as c:
        r = c.execute("SELECT * FROM integrations WHERE id=?", (slow,)).fetchone()
    assert r["last_error"] == ""  # die späte, erfolgreiche Abfrage überschreibt den Hänger-Vermerk
    # normale Abfrage: Belegung frei, Dauer gemerkt
    integrations.poll(fast)
    with db() as c:
        r = c.execute("SELECT * FROM integrations WHERE id=?", (fast,)).fetchone()
    assert r["poll_started"] is None and r["poll_ms"] is not None and r["hung_since"] is None and r["last_error"] == ""
    # veraltete Belegung (z. B. nach Absturz) wird übernommen
    with db() as c:
        c.execute("UPDATE integrations SET poll_started=? WHERE id=?", (time.time() - 1000, fast))
    integrations.poll(fast)
    with db() as c:
        assert c.execute("SELECT poll_started FROM integrations WHERE id=?", (fast,)).fetchone()["poll_started"] is None
