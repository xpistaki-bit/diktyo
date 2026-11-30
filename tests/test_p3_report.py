"""Verfügbarkeitsbericht: Verfügbarkeit und Ausfälle je Monat aus den Online/Offline-Wechseln, Antwortzeit als Tageswerte,
Speedtests, PDF, Monatsauswahl, MCP-Werkzeug und Versand am Monatsersten per E-Mail."""
import datetime as dt
import time

from app import mailer, mcp, metrics, report
from app.db import db, set_setting
from tests.test_m6 import H, login


def _ev(c, did, t, online):
    c.execute("INSERT INTO status_events(device_id, ts, online, source) VALUES(?,?,?, 'ping')", (did, t.isoformat(timespec="seconds"), online))


def test_monthly_availability_report(monkeypatch):
    cl = login("bericht@x.de")
    pid = cl.post("/api/profiles", json={"name": "Bericht"}, headers=H).json()["profile"]["id"]
    P = f"/api/profiles/{pid}"
    ids = {}
    for name, typ in (("Router", "router"), ("Switch", "switch"), ("Drucker", "printer"), ("Handy", "phone")):
        ids[name] = cl.post(f"{P}/devices", json={"name": name, "type": typ, "ips": [{"address": f"192.0.2.{len(ids) + 1}"}]}, headers=H).json()["id"]
    cl.put(f"{P}/devices/{ids['Drucker']}/watch", json={"watch": True}, headers=H)

    now = dt.datetime.now().astimezone()
    cur = report.month_key(now)
    prev = report.prev_month(cur)
    t0, t1 = report.month_bounds(prev)
    month_s = (t1 - t0).total_seconds()
    with db() as c:
        # Router: schon vor dem Monat online, am 3. eine halbe Stunde offline, am 20. zwei Stunden (zwei Offline-Meldungen)
        _ev(c, ids["Router"], t0 - dt.timedelta(days=1), 1)
        _ev(c, ids["Router"], t0 + dt.timedelta(days=2, hours=10), 0)
        _ev(c, ids["Router"], t0 + dt.timedelta(days=2, hours=10, minutes=30), 1)
        _ev(c, ids["Router"], t0 + dt.timedelta(days=19, hours=8), 0)
        _ev(c, ids["Router"], t0 + dt.timedelta(days=19, hours=9), 0)
        _ev(c, ids["Router"], t0 + dt.timedelta(days=19, hours=10), 1)
        # Switch: erst ab dem 11. überwacht, sonst immer online
        _ev(c, ids["Switch"], t0 + dt.timedelta(days=10), 1)
        # Drucker (Wachliste): ab Monatsbeginn offline, am 2. wieder da
        _ev(c, ids["Drucker"], t0 - dt.timedelta(hours=5), 0)
        _ev(c, ids["Drucker"], t0 + dt.timedelta(days=1), 1)
        # Handy: weder Infrastruktur noch Wachliste -> nicht im Bericht
        _ev(c, ids["Handy"], t0, 0)
        for d, down in ((4, 250e6), (14, 180e6)):
            c.execute("INSERT INTO speedtests(profile_id, kind, ts, down_bps, up_bps, ping_ms) VALUES(?, 'internet', ?, ?, ?, ?)",
                      (pid, (t0 + dt.timedelta(days=d)).isoformat(timespec="seconds"), down, 40e6, 12.0))
        # Antwortzeit heute: Rohwerte -> Tageswert
        metrics.put(c, pid, {f"d{ids['Router']}:rtt": 10.0}, ts=time.time() - 120, unit="ms")
        metrics.put(c, pid, {f"d{ids['Router']}:rtt": 20.0}, ts=time.time() - 60, unit="ms")

    months = cl.get(f"{P}/report/months").json()["months"]
    assert [m["key"] for m in months[:2]] == [cur, prev] and months[1]["label"].endswith(prev[:4])
    r = cl.get(f"{P}/report/availability", params={"month": prev}).json()
    assert not r["running"] and r["month"] == prev
    rows = {d["name"]: d for d in r["devices"]}
    assert set(rows) == {"Router", "Switch", "Drucker"}
    ro = rows["Router"]
    assert ro["outages"] == 2 and ro["down_s"] == 9000 and ro["longest_s"] == 7200
    assert abs(ro["pct"] - round(100 * (month_s - 9000) / month_s, 2)) < 0.011
    assert rows["Switch"]["pct"] == 100 and rows["Switch"]["covered_s"] == int(month_s - 10 * 86400)
    dr = rows["Drucker"]
    assert dr["watched"] and dr["outages"] == 1 and dr["down_s"] == 86400
    assert r["devices"][0]["name"] == "Drucker"  # schlechteste zuerst
    o = [x for x in r["outages"] if x["device"] == "Drucker"][0]
    assert o["from_before"] and not o["ongoing"]
    assert r["summary"]["outages"] == 3 and r["summary"]["longest"]["device"] == "Drucker"
    assert r["summary"]["availability"] == round((ro["pct"] + 100) / 2, 2)  # nur Infrastruktur (Router, Switch)
    assert sum(d["down_s"] for d in r["days"]) == 9000 + 86400 and r["days"][2]["down_s"] == 1800
    assert r["speed"]["count"] == 2 and r["speed"]["down"] == dict(avg=215.0, min=180.0, max=250.0)

    cur_r = cl.get(f"{P}/report/availability").json()
    assert cur_r["running"] and {d["name"]: d for d in cur_r["devices"]}["Router"]["rtt_avg"] == 15.0
    with db() as c:
        assert c.execute("SELECT max FROM rtt_daily WHERE device_id=?", (ids["Router"],)).fetchone()["max"] == 20.0

    for lang in ("de", "en"):
        pdf = cl.get(f"{P}/report/availability.pdf", params={"month": prev, "lang": lang})
        assert pdf.status_code == 200 and pdf.content[:4] == b"%PDF" and prev in pdf.headers["content-disposition"]
    assert cl.get(f"{P}/report/availability", params={"month": "1999-01"}).status_code == 400
    assert cl.get(f"{P}/report/availability.pdf", params={"month": "x"}).status_code == 400

    # MCP-Werkzeug
    with db() as c:
        user = dict(c.execute("SELECT * FROM users WHERE email='bericht@x.de'").fetchone(), lang="en")
    res = mcp.t_availability_report(user, {"profile_id": pid, "month": prev})
    assert res["summary"]["outages"] == 3 and res["speed_tests"]["count"] == 2 and "points" not in res["speed_tests"]
    try:
        mcp.t_availability_report(user, {"profile_id": pid, "month": "11/2026"})
        raise AssertionError
    except mcp.ToolError:
        pass

    # Versand am Monatsersten: erst für den Monat, in dem der Bericht eingeschaltet wurde, und nur einmal
    sent = []
    monkeypatch.setattr(mailer, "send", lambda cfg, to, subject, text, attachments=(): sent.append((to, subject, attachments)))
    with db() as c:
        set_setting(c, "smtp", {"host": "192.0.2.25"})
    s = cl.put(f"{P}/notify", json={"email": True, "email_to": "bericht@example.com", "monthly_report": True}, headers=H).json()
    assert s["monthly_report"] and s["monthly_from"] == cur
    assert report.send_monthly(lambda *a: None) == 0  # Vormonat: noch nicht eingeschaltet
    nxt = report.month_bounds(cur)[1] + dt.timedelta(hours=3)
    assert report.send_monthly(lambda *a: None, now=nxt) == 1
    to, subject, att = sent[0]
    assert to == "bericht@example.com" and "Verfügbarkeitsbericht" in subject and att[0][0].endswith(f"{cur}.pdf") and att[0][2][:4] == b"%PDF"
    assert report.send_monthly(lambda *a: None, now=nxt) == 0
    with db() as c:
        set_setting(c, "smtp", {})
