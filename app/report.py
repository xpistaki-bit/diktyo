"""Verfügbarkeitsbericht je Monat (JSON und PDF, optional am Monatsersten per E-Mail).

Inhalt: Verfügbarkeit, Ausfälle und Antwortzeiten der Infrastruktur (Router, Switches, Access Points, Server, NAS …)
und der Geräte auf der Wachliste, dazu die Internet-Speedtests des Monats.

Datenquellen:
- Online/Offline-Wechsel (status_events) – werden 90 Tage aufbewahrt, deshalb gibt es Berichte für die letzten Monate.
  Gezählt wird nur die Zeit, in der díktyo das Gerät überwacht hat (wie health.availability).
- Antwortzeit: Die Rohwerte (Zeitreihe „d<ID>:rtt“) bleiben nur wenige Tage; rollup() fasst sie stündlich zu Tageswerten
  zusammen (Tabelle rtt_daily: Mittel, Höchstwert, Anzahl), die ein gutes Jahr bleiben.
- Speedtests (Tabelle speedtests, Art „internet“).
"""
import datetime as dt
import json

from .db import parse_ts

TYPES = ("router", "modem", "firewall", "switch", "ap", "mesh", "repeater", "powerline", "hypervisor", "server", "nas")
KEEP_RTT_DAYS = 400
MAX_OUTAGES = 80
MONTHS_DE = ("Januar", "Februar", "März", "April", "Mai", "Juni", "Juli", "August", "September", "Oktober", "November", "Dezember")
MONTHS_EN = ("January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December")


def _local(y, m, d=1):
    return dt.datetime(y, m, d).astimezone()


def month_bounds(key):
    """'2026-11' -> (Beginn, Ende) in Ortszeit; Ende = Beginn des Folgemonats."""
    y, m = (int(x) for x in key.split("-"))
    if not (2000 <= y <= 2100 and 1 <= m <= 12):
        raise ValueError(key)
    return _local(y, m), _local(y + (m == 12), m % 12 + 1)


def month_key(t):
    return f"{t.year:04d}-{t.month:02d}"


def prev_month(key):
    y, m = (int(x) for x in key.split("-"))
    return f"{y - (m == 1):04d}-{(m - 2) % 12 + 1:02d}"


def month_label(key, lang="de"):
    y, m = (int(x) for x in key.split("-"))
    return f"{(MONTHS_EN if lang == 'en' else MONTHS_DE)[m - 1]} {y}"


def months(c, pid):
    """Monate, für die es Überwachungsdaten gibt (neueste zuerst, höchstens 12)."""
    r = c.execute("""SELECT MIN(s.ts) AS t FROM status_events s JOIN devices d ON d.id=s.device_id WHERE d.profile_id=?""", (pid,)).fetchone()
    cur = month_key(dt.datetime.now().astimezone())
    if not r or not r["t"]:
        return [cur]
    first = month_key(parse_ts(r["t"]))
    out, k = [], cur
    while len(out) < 12:
        out.append(k)
        if k <= first:
            break
        k = prev_month(k)
    return out


# --- Antwortzeit: Tageswerte -------------------------------------------------------------------------------------------

def rollup(c, pid=None, days=None):
    """Rohwerte der Antwortzeit zu Tageswerten zusammenfassen (heute und die Tage, für die es noch Rohwerte gibt)."""
    from . import metrics
    days = days if days is not None else metrics.retention_days(c) + 1
    today = dt.datetime.now().astimezone().date()
    q = "SELECT id, profile_id, key FROM series WHERE key LIKE 'd%:rtt'" + (" AND profile_id=?" if pid else "")
    n = 0
    for s in c.execute(q, (pid,) if pid else ()).fetchall():
        try:
            did = int(s["key"][1:].split(":")[0])
        except ValueError:
            continue
        for back in range(days + 1):
            d = today - dt.timedelta(days=back)
            a, b = _local(d.year, d.month, d.day), _local(d.year, d.month, d.day) + dt.timedelta(days=1)
            r = c.execute("SELECT AVG(value) AS a, MAX(value) AS x, COUNT(*) AS n FROM metrics WHERE series_id=? AND ts>=? AND ts<?",
                          (s["id"], int(a.timestamp()), int(b.timestamp()))).fetchone()
            if r["n"]:
                c.execute("""INSERT INTO rtt_daily(profile_id, device_id, day, avg, max, n) VALUES(?,?,?,?,?,?)
                             ON CONFLICT(device_id, day) DO UPDATE SET avg=excluded.avg, max=excluded.max, n=excluded.n
                             WHERE excluded.n >= rtt_daily.n""", (s["profile_id"], did, d.isoformat(), r["a"], r["x"], r["n"]))
                n += 1
    return n


def prune(c):
    cut = (dt.date.today() - dt.timedelta(days=KEEP_RTT_DAYS)).isoformat()
    return c.execute("DELETE FROM rtt_daily WHERE day<?", (cut,)).rowcount


def _rtt(c, did, t0, t1):
    rows = c.execute("SELECT avg, max, n FROM rtt_daily WHERE device_id=? AND day>=? AND day<?",
                     (did, t0.date().isoformat(), t1.date().isoformat())).fetchall()
    n = sum(r["n"] for r in rows)
    if not n:
        return None, None
    return round(sum(r["avg"] * r["n"] for r in rows) / n, 1), round(max(r["max"] for r in rows), 1)


# --- Verfügbarkeit -----------------------------------------------------------------------------------------------------

def _segments(evs, t0, t1):
    """Online/Offline-Abschnitte im Zeitraum [t0, t1): [(von, bis, online)], vor dem ersten bekannten Zustand nichts."""
    before = [on for ts, on in evs if ts <= t0]
    state, cursor, out = (before[-1] if before else None), t0, []
    for ts, on in [e for e in evs if t0 < e[0] < t1] + [(t1, None)]:
        if state is not None and ts > cursor:
            out.append((cursor, ts, 1 if state else 0))
        if on is None:
            break
        state, cursor = on, ts
    return out


def _outages(segs, t1_open):
    """Zusammenhängende Offline-Abschnitte. -> [(von, bis, dauer_s, andauernd)]"""
    out = []
    for a, b, on in segs:
        if on:
            continue
        if out and out[-1][1] == a:
            out[-1] = (out[-1][0], b)
        else:
            out.append((a, b))
    return [(a, b, int((b - a).total_seconds()), t1_open and b == segs[-1][1]) for a, b in out]


def build(c, pid, key=None, lang="de", now=None):
    now = now or dt.datetime.now().astimezone()
    key = key or month_key(now)
    t0, t_end = month_bounds(key)
    if t0 > now:
        raise ValueError(key)
    t1 = min(t_end, now)
    running = t_end > now
    rollup(c, pid)
    watched = {r["device_id"] for r in c.execute("SELECT device_id FROM watch WHERE profile_id=?", (pid,))}
    devs = [d for d in c.execute("SELECT id, name, type, online FROM devices WHERE profile_id=? AND status='confirmed' ORDER BY name COLLATE NOCASE", (pid,))
            if d["type"] in TYPES or d["id"] in watched]
    days = []
    d = t0
    while d < t1:
        nd = (d + dt.timedelta(days=1, hours=2)).replace(hour=0, minute=0, second=0, microsecond=0)
        nd = _local(nd.year, nd.month, nd.day)
        days.append((d, min(nd, t1)))
        d = nd
    day_down = [0] * len(days)
    rows, outages = [], []
    for dv in devs:
        evs = [(parse_ts(r["ts"]), r["online"]) for r in c.execute("SELECT ts, online FROM status_events WHERE device_id=? ORDER BY ts, id", (dv["id"],))]
        segs = _segments(evs, t0, t1)
        covered = sum((b - a).total_seconds() for a, b, _ in segs)
        if covered < 60:
            continue
        off = sum((b - a).total_seconds() for a, b, on in segs if not on)
        outs = _outages(segs, running)
        for a, b, on in segs:
            if on:
                continue
            for i, (da, db_) in enumerate(days):
                ov = (min(b, db_) - max(a, da)).total_seconds()
                if ov > 0:
                    day_down[i] += ov
        avg, mx = _rtt(c, dv["id"], t0, t_end)
        rows.append(dict(id=dv["id"], name=dv["name"], type=dv["type"], watched=dv["id"] in watched,
                         pct=round(100 * (covered - off) / covered, 2), outages=len(outs), down_s=int(off),
                         longest_s=max((o[2] for o in outs), default=0), covered_s=int(covered), rtt_avg=avg, rtt_max=mx))
        outages += [dict(device_id=dv["id"], device=dv["name"], start=a.isoformat(timespec="seconds"), end=None if ongoing else b.isoformat(timespec="seconds"),
                         duration_s=s, ongoing=ongoing, from_before=a == t0 and any(ts <= t0 for ts, _ in evs))
                    for a, b, s, ongoing in outs]
    rows.sort(key=lambda r: (r["pct"], r["name"].lower()))
    outages.sort(key=lambda o: o["start"])
    infra = [r for r in rows if r["type"] in TYPES]
    speed = _speed(c, pid, t0, t1)
    longest = max(outages, key=lambda o: o["duration_s"], default=None)
    return dict(month=key, label=month_label(key, lang), start=t0.isoformat(timespec="seconds"), end=t1.isoformat(timespec="seconds"),
                running=running, devices=rows, outages=outages,
                days=[dict(day=a.date().isoformat(), down_s=int(s)) for (a, _), s in zip(days, day_down)],
                summary=dict(devices=len(rows), availability=round(sum(r["pct"] for r in infra) / len(infra), 2) if infra else None,
                             outages=len(outages), down_s=sum(r["down_s"] for r in rows),
                             longest=dict(device=longest["device"], duration_s=longest["duration_s"], start=longest["start"]) if longest else None,
                             worst=dict(device=rows[0]["name"], pct=rows[0]["pct"]) if rows and rows[0]["pct"] < 100 else None),
                speed=speed)


def _speed(c, pid, t0, t1):
    tests = [r for r in c.execute("SELECT ts, down_bps, up_bps, ping_ms FROM speedtests WHERE profile_id=? AND kind='internet' ORDER BY ts", (pid,))
             if t0 <= parse_ts(r["ts"]) < t1 and r["down_bps"]]
    if not tests:
        return None

    def st(k, f=1e6):
        v = [r[k] / f for r in tests if r[k] is not None]
        return dict(avg=round(sum(v) / len(v), 1), min=round(min(v), 1), max=round(max(v), 1)) if v else None
    return dict(count=len(tests), down=st("down_bps"), up=st("up_bps"), ping=st("ping_ms", 1),
                points=[[r["ts"], round(r["down_bps"] / 1e6, 1), round((r["up_bps"] or 0) / 1e6, 1)] for r in tests])


# --- PDF ---------------------------------------------------------------------------------------------------------------

def dur(s, en=False):
    s = int(s or 0)
    if s < 60:
        return f"{s} s"
    if s < 3600:
        return f"{round(s / 60)} min"
    if s < 86400:
        return f"{s // 3600} h {round(s % 3600 / 60)} min"
    return f"{s // 86400} {'d' if en else 'Tg.'} {s % 86400 // 3600} h"


def _fmt_ts(iso, en):
    return parse_ts(iso).strftime("%Y-%m-%d %H:%M" if en else "%d.%m. %H:%M")


def _bars(days, en):
    """Ausfallzeit je Tag als Balken (Minuten). Einheiten 0..180 x 0..50."""
    if not days:
        return None
    w, h, top, base = 180, 48, 5, 40
    mx = max(d["down_s"] for d in days) / 60
    if mx <= 0:
        return None
    scale = 10 ** len(str(int(mx))) / 10
    ymax = next(s * scale for s in (1, 2, 5, 10) if s * scale >= mx)
    n = len(days)
    bw = (w - 14) / n
    y = lambda v: base - (base - top) * v / ymax  # noqa: E731
    out = []
    for v in (0, ymax / 2, ymax):
        out.append(f'<line x1="12" x2="{w - 2}" y1="{y(v):.2f}" y2="{y(v):.2f}" stroke="#C9D6E3" stroke-width="0.2"/>'
                   f'<text x="10.5" y="{y(v) + 0.8:.2f}" font-size="2.4" fill="#56708A" text-anchor="end">{v:g}</text>')
    for i, d in enumerate(days):
        v = d["down_s"] / 60
        x = 12 + i * bw
        if v > 0:
            out.append(f'<rect x="{x + bw * 0.15:.2f}" y="{y(v):.2f}" width="{bw * 0.7:.2f}" height="{base - y(v):.2f}" fill="#D9534F"/>')
        if i % 5 == 0 or i == n - 1:
            out.append(f'<text x="{x + bw / 2:.2f}" y="{base + 3.4}" font-size="2.3" fill="#56708A" text-anchor="middle">{int(d["day"][8:])}</text>')
    out.append(f'<text x="12" y="{h - 1}" font-size="2.3" fill="#56708A">{"minutes offline per day (all devices)" if en else "Minuten offline je Tag (alle Geräte)"}</text>')
    return "".join(out), w, h


def _speed_chart(sp, t0, t1, en):
    if not sp or len(sp["points"]) < 2:
        return None
    w, h, top, base = 180, 48, 5, 40
    mx = max(max(p[1], p[2]) for p in sp["points"]) or 1
    ymax = next(s for s in (10, 25, 50, 100, 250, 500, 1000, 2000, 5000, 10000, 1e9) if s >= mx)
    a, b = t0.timestamp(), t1.timestamp()
    x = lambda iso: 12 + (w - 14) * (parse_ts(iso).timestamp() - a) / max(b - a, 1)  # noqa: E731
    y = lambda v: base - (base - top) * v / ymax  # noqa: E731
    out = [f'<line x1="12" x2="{w - 2}" y1="{y(v):.2f}" y2="{y(v):.2f}" stroke="#C9D6E3" stroke-width="0.2"/>'
           f'<text x="10.5" y="{y(v) + 0.8:.2f}" font-size="2.4" fill="#56708A" text-anchor="end">{v:g}</text>' for v in (0, ymax / 2, ymax)]
    for idx, col in ((1, "#0091A8"), (2, "#7A5CC7")):
        pts = " ".join(f"{x(p[0]):.2f},{y(p[idx]):.2f}" for p in sp["points"])
        out.append(f'<polyline points="{pts}" fill="none" stroke="{col}" stroke-width="0.6"/>')
    out.append(f'<rect x="12" y="{h - 3.2}" width="3" height="1.2" fill="#0091A8"/><text x="16" y="{h - 2}" font-size="2.4" fill="#56708A">'
               f'{"download" if en else "Download"} (Mbit/s)</text>'
               f'<rect x="52" y="{h - 3.2}" width="3" height="1.2" fill="#7A5CC7"/><text x="56" y="{h - 2}" font-size="2.4" fill="#56708A">'
               f'{"upload" if en else "Upload"} (Mbit/s)</text>')
    return "".join(out), w, h


def pdf_report(profile_name, rep, lang="de"):
    from . import catalog, pdf
    en = lang == "en"
    pct = lambda v: "–" if v is None else (f"{v:.2f} %" if en else f"{v:.2f} %".replace(".", ","))  # noqa: E731
    num = lambda v: "–" if v is None else (f"{v:g}" if en else f"{v:g}".replace(".", ","))  # noqa: E731
    t0, t1 = parse_ts(rep["start"]), parse_ts(rep["end"])
    period = f"{t0.strftime('%Y-%m-%d' if en else '%d.%m.%Y')} – {(t1 - dt.timedelta(seconds=1)).strftime('%Y-%m-%d' if en else '%d.%m.%Y')}"
    doc = pdf.Doc("Availability report" if en else "Verfügbarkeitsbericht", f"{profile_name} · {rep['label']} ({period})", "díktyo",
                  page_word="Page" if en else "Seite")
    s = rep["summary"]
    doc.heading("Summary" if en else "Zusammenfassung")
    if rep["running"]:
        doc.para((f"The month is still running – status {t1.strftime('%Y-%m-%d %H:%M')}." if en
                  else f"Der Monat läuft noch – Stand {t1.strftime('%d.%m.%Y %H:%M')}."), 3.0)
    doc.kv([("Infrastructure availability" if en else "Verfügbarkeit Infrastruktur", pct(s["availability"]))])
    doc.kv([("Devices" if en else "Geräte", s["devices"]), ("Outages" if en else "Ausfälle", s["outages"]),
            ("Total downtime" if en else "Ausfallzeit gesamt", dur(s["down_s"], en) if s["down_s"] else "–")])
    if s["longest"]:
        doc.kv([("Longest outage" if en else "Längster Ausfall",
                 f"{s['longest']['device']}, {dur(s['longest']['duration_s'], en)} ({'from' if en else 'ab'} {_fmt_ts(s['longest']['start'], en)})")])
    if s["worst"]:
        doc.kv([("Lowest availability" if en else "Niedrigste Verfügbarkeit", f"{s['worst']['device']} ({pct(s['worst']['pct'])})")])
    if not rep["devices"]:
        doc.para("No monitoring data for infrastructure devices in this month. Turn on the online monitoring in the scan settings."
                 if en else "Für diesen Monat gibt es keine Überwachungsdaten der Infrastruktur. Die Online-Überwachung lässt sich in den "
                 "Scan-Einstellungen einschalten.")
    ch = _bars(rep["days"], en)
    if ch:
        doc.gap(3)
        doc.heading("Downtime per day" if en else "Ausfallzeit je Tag", size=4)
        doc.figure(ch[0], ch[1], ch[2], max_scale=1)
    if rep["devices"]:
        tname = lambda t: catalog.TYPE_EN.get(t, t) if en else catalog.TYPES.get(t, t)  # noqa: E731
        doc.gap(2)
        doc.heading("Devices" if en else "Geräte", size=4)
        doc.table([("Device" if en else "Gerät", 3.2, False), ("Type" if en else "Typ", 2.1, False), ("Availability" if en else "Verfügbarkeit", 2.5, True),
                   ("Outages" if en else "Ausfälle", 1.8, True), ("Downtime" if en else "Ausfallzeit", 2.3, True), ("Longest" if en else "Längster", 2.1, True),
                   ("Ø ping" if en else "Ø Antwort", 1.9, True), ("max", 1.7, True)],
                  [[r["name"] + (" *" if r["watched"] and r["type"] not in TYPES else ""), tname(r["type"]), pct(r["pct"]), str(r["outages"]),
                    dur(r["down_s"], en) if r["down_s"] else "–", dur(r["longest_s"], en) if r["longest_s"] else "–",
                    f"{num(r['rtt_avg'])} ms" if r["rtt_avg"] is not None else "–", f"{num(r['rtt_max'])} ms" if r["rtt_max"] is not None else "–"]
                   for r in rep["devices"]])
        if any(r["watched"] and r["type"] not in TYPES for r in rep["devices"]):
            doc.para("* on the watchlist" if en else "* auf der Wachliste", 2.7)
    if rep["outages"]:
        doc.gap(2)
        doc.heading("Outages" if en else "Ausfälle", size=4)
        shown = sorted(rep["outages"], key=lambda o: -o["duration_s"])[:MAX_OUTAGES]
        shown.sort(key=lambda o: o["start"])
        doc.table([("Device" if en else "Gerät", 4, False), ("From" if en else "Beginn", 2.4, True), ("Until" if en else "Ende", 2.4, True),
                   ("Duration" if en else "Dauer", 2, True)],
                  [[o["device"], ("≤ " if o["from_before"] else "") + _fmt_ts(o["start"], en),
                    ("ongoing" if en else "andauernd") if o["ongoing"] else _fmt_ts(o["end"], en), dur(o["duration_s"], en)] for o in shown])
        if len(rep["outages"]) > MAX_OUTAGES:
            doc.para((f"Showing the {MAX_OUTAGES} longest of {len(rep['outages'])} outages." if en
                      else f"Gezeigt werden die {MAX_OUTAGES} längsten von {len(rep['outages'])} Ausfällen."), 2.8)
    sp = rep["speed"]
    doc.gap(2)
    doc.heading("Internet speed tests" if en else "Internet-Speedtests", size=4)
    if not sp:
        doc.para("No speed tests in this month." if en else "In diesem Monat gab es keine Speedtests.")
    else:
        row = lambda x, u: f"Ø {num(x['avg'])} {u} ({'min' if en else 'min.'} {num(x['min'])}, {'max' if en else 'max.'} {num(x['max'])})" if x else "–"  # noqa: E731
        doc.kv([("tests" if en else "Messungen", sp["count"])])
        doc.kv([("Download", row(sp["down"], "Mbit/s"))])
        doc.kv([("Upload", row(sp["up"], "Mbit/s"))])
        doc.kv([("Ping", row(sp["ping"], "ms"))])
        ch = _speed_chart(sp, t0, t1, en)
        if ch:
            doc.figure(ch[0], ch[1], ch[2], max_scale=1)
    doc.gap(2)
    doc.para("Availability counts only the time díktyo monitored the device (online monitoring by ping/integrations). "
             "Response time: average and maximum of the monitoring pings." if en else
             "Die Verfügbarkeit zählt nur die Zeit, in der díktyo das Gerät überwacht hat (Online-Überwachung per Ping bzw. "
             "Integrationen). Antwortzeit: Mittel und Höchstwert der Überwachungs-Pings.", 2.7)
    return doc.render()


# --- Versand am Monatsersten -------------------------------------------------------------------------------------------

def send_monthly(log=print, now=None):
    """Am Monatsersten (bzw. beim ersten Lauf danach) den Bericht des Vormonats per E-Mail senden – je Profil einmal,
    nur wenn die Benachrichtigungen per E-Mail und „Monatsbericht“ eingeschaltet sind. -> Anzahl versandter Berichte"""
    from . import mailer, notify
    from .db import db
    now = now or dt.datetime.now().astimezone()
    prev = prev_month(month_key(now))
    sent = 0
    with db() as c:
        if not mailer.enabled(c):
            return 0
        cfg = mailer.smtp_config(c)
        profiles = c.execute("SELECT * FROM profiles").fetchall()
    for p in profiles:
        s = notify.settings(p)
        st = json.loads(p["settings"] or "{}")
        done = (st.get("report") or {}).get("sent", "")
        if not (s["email"] and s.get("monthly_report")) or done >= prev or (s.get("monthly_from") or "9999") > prev:
            continue
        lang = s["lang"]
        try:
            with db() as c:
                rep = build(c, p["id"], prev, lang)
                to = notify._recipients(c, p["id"], s)
            if not to:
                continue
            data = pdf_report(p["name"], rep, lang)
            k = rep["summary"]
            avail = "–" if k["availability"] is None else (f"{k['availability']:.2f} %" if lang == "en" else f"{k['availability']:.2f} %".replace(".", ","))
            subject = (f"díktyo · {p['name']}: availability report {rep['label']}" if lang == "en"
                       else f"díktyo · {p['name']}: Verfügbarkeitsbericht {rep['label']}")
            text = (f"Availability report for {rep['label']} (profile {p['name']}).\n\nInfrastructure availability: {avail}\n"
                    f"Outages: {k['outages']}\n\nThe full report is attached as PDF.\n" if lang == "en" else
                    f"Verfügbarkeitsbericht für {rep['label']} (Profil {p['name']}).\n\nVerfügbarkeit der Infrastruktur: {avail}\n"
                    f"Ausfälle: {k['outages']}\n\nDer vollständige Bericht hängt als PDF an.\n")
            fname = f"diktyo-{'availability' if lang == 'en' else 'verfuegbarkeit'}-{prev}.pdf"
            mailer.send(cfg, ", ".join(to), subject, text, attachments=[(fname, "application/pdf", data)])
            sent += 1
            log(f"Verfügbarkeitsbericht {prev} für Profil {p['name']} versandt")
        except Exception as ex:  # noqa: BLE001 – ein Fehler soll die übrigen Profile nicht aufhalten
            log(f"Verfügbarkeitsbericht {prev} für Profil {p['name']}: {type(ex).__name__}: {ex}")
            continue  # nächster Versuch beim nächsten stündlichen Lauf
        with db() as c:
            r = c.execute("SELECT settings FROM profiles WHERE id=?", (p["id"],)).fetchone()
            st = json.loads(r["settings"] or "{}")
            st["report"] = dict(st.get("report") or {}, sent=prev)
            c.execute("UPDATE profiles SET settings=? WHERE id=?", (json.dumps(st, ensure_ascii=False), p["id"]))
    return sent
