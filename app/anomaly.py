"""Auffälligkeiten erkennen: díktyo lernt, was im eigenen Netz normal ist, und meldet deutliche Abweichungen.

Ohne KI-Bibliothek, nachvollziehbar:

1. Messwerte (WAN, Ports, DNS, Latenz, Antwortzeiten, Leistung, Datenmenge je Gerät): je Messreihe und Stunde ein
   gleitender Mittelwert mit Streuung – einmal je Tagesstunde (lernt in ~5 Tagen), einmal je Wochenstunde (genauer, ab
   3 Wochen). Datenraten werden logarithmisch betrachtet (von 1 auf 10 Mbit/s ist so auffällig wie von 10 auf 100).
   Alle 15 Minuten wird der Mittelwert der letzten 30 Minuten verglichen; erst zwei Treffer hintereinander gelten als
   Auffälligkeit (einzelne Spitzen nicht). Gemeldet werden nur Ausschläge nach oben und nur, wenn auch der Abstand in
   echten Einheiten zählt (z. B. mindestens 2 Mbit/s mehr). Stunden mit offener Auffälligkeit lernt díktyo nicht mit.
2. Anwesenheit: je Gerät und Tagesstunde der Anteil der Tage, an denen es online war (aus dem Online/Offline-Verlauf,
   rückwirkend bis 28 Tage). Online zu einer Stunde, in der es sonst fast nie da ist -> presence_on; sonst immer da,
   aber seit über einer Stunde weg -> presence_off.
3. Neue offene Ports auf einem bekannten Gerät (Dienste-Scan) -> ports_new.
4. Anderer DHCP-Fingerabdruck (Optionsliste/Vendor-Class) zu einer bekannten MAC -> identity (anderes Gerät mit
   derselben MAC?).

„Ist normal“ lernt den Wert mit (bzw. setzt die Anwesenheit hoch) und schweigt 6 Stunden zu dieser Messreihe;
„nicht mehr melden“ nimmt Messreihe oder Gerät aus. díktyo ändert dabei nichts im Netz.
"""
import datetime as dt
import json
import math
import time

from .db import db

SENS = {"low": dict(k=6.0, p=0.01), "medium": dict(k=4.0, p=0.03), "high": dict(k=3.0, p=0.08)}
DEFAULTS = dict(enabled=True, sensitivity="medium", exclude=[])
EVAL_S = 900
WINDOW_S = 1800
NMAX_HOD, NMAX_HOW = 14, 6          # Gedächtnis: etwa 2 Wochen Tagesstunden, 6 Wochen Wochenstunden
READY_HOD, READY_HOW = 4, 3         # ab so vielen Werten je Stunde wird verglichen
PRES_NMAX, PRES_READY = 21, 7
PRES_LAG_H = 3                      # Anwesenheit erst nach 3 Stunden einlernen – sonst wäre eine laufende Abwesenheit schon „normal“
BACKFILL_H = 14 * 24
PRES_BACKFILL_D = 28
MUTE_S = 6 * 3600
KEEP_DAYS = 30
SKIP_SUFFIX = (":rtt",)             # Ping-Latenz je Gerät schwankt bei WLAN zu stark
SKIP_PREFIX = ("vol:",)             # Füllstand: langsamer Trend, keine Auffälligkeit
FLOOR = {"bps": 2e6, "ms": 20.0, "%": 3.0, "W": 20.0, "°C": 5.0, "": 0.0}


# ------------------------------------------------------------ Einstellungen
def settings(c, pid):
    r = c.execute("SELECT settings FROM profiles WHERE id=?", (pid,)).fetchone()
    s = (json.loads(r["settings"] or "{}").get("anomaly") or {}) if r else {}
    out = {**DEFAULTS, **{k: v for k, v in s.items() if k in DEFAULTS}}
    if out["sensitivity"] not in SENS:
        out["sensitivity"] = "medium"
    out["exclude"] = [str(x) for x in out["exclude"] if x][:500]
    return out


def save_settings(c, pid, body):
    r = c.execute("SELECT settings FROM profiles WHERE id=?", (pid,)).fetchone()
    st = json.loads(r["settings"] or "{}")
    s = settings(c, pid)
    if "enabled" in body:
        s["enabled"] = bool(body["enabled"])
    if body.get("sensitivity") in SENS:
        s["sensitivity"] = body["sensitivity"]
    if isinstance(body.get("exclude"), list):
        s["exclude"] = [str(x) for x in body["exclude"] if x][:500]
    st["anomaly"] = s
    c.execute("UPDATE profiles SET settings=? WHERE id=?", (json.dumps(st, ensure_ascii=False), pid))
    return s


def _seen(c, pid, key, default=None):
    r = c.execute("SELECT value FROM anomaly_seen WHERE profile_id=? AND key=?", (pid, key)).fetchone()
    return json.loads(r["value"]) if r else default


def _set_seen(c, pid, key, value):
    c.execute("""INSERT INTO anomaly_seen(profile_id, key, value) VALUES(?,?,?)
                 ON CONFLICT(profile_id, key) DO UPDATE SET value=excluded.value""", (pid, key, json.dumps(value)))


# ------------------------------------------------------------ Einheiten, Umrechnung
def unit_of(key):
    k = key
    if k.endswith((":rx", ":tx", ":up", ":down")):
        return "bps"
    if k.endswith(("pct", ":loss")):
        return "%"
    if k.endswith((":rtt", ":jitter", ":ms")):
        return "ms"
    if k.endswith(":power"):
        return "W"
    if "temp" in k:
        return "°C"
    return ""


def tf(v, unit):
    """Vergleichsmaßstab: Datenraten logarithmisch, alles andere linear."""
    return math.log10(1 + max(0.0, v) / 1e5) if unit == "bps" else float(v)


def itf(x, unit):
    return (10 ** x - 1) * 1e5 if unit == "bps" else x


def fmt(v, unit, lang="de"):
    if v is None:
        return "–"
    dec = "," if lang == "de" else "."
    def num(x, d=1):
        s = f"{x:.{d}f}" if abs(x) < 10 and d else f"{x:.0f}"
        return s.replace(".", dec)
    if unit == "bps":
        for f, u in ((1e9, "Gbit/s"), (1e6, "Mbit/s"), (1e3, "kbit/s")):
            if v >= f:
                return f"{num(v / f)} {u}"
        return f"{v:.0f} bit/s"
    if unit in ("ms", "W", "°C", "%"):
        return f"{num(v)} {unit}" if unit != "%" else f"{num(v)} %"
    return num(v)


def _slots(ts):
    d = dt.datetime.fromtimestamp(ts).astimezone()
    return d.hour, 100 + d.weekday() * 24 + d.hour


def included(key, excl=()):
    if key.startswith("d") and key.endswith(SKIP_SUFFIX):
        return False
    rest = key.split(":", 1)[1] if ":" in key else key
    if rest.startswith(SKIP_PREFIX):
        return False
    return key not in excl


# ------------------------------------------------------------ Grundlinie (gleitender Mittelwert + Streuung)
def _base(c, pid, key, slot):
    return c.execute("SELECT n, mean, var FROM anomaly_base WHERE profile_id=? AND key=? AND slot=?", (pid, key, slot)).fetchone()


def _learn(c, pid, key, slot, x, nmax, now_ts, times=1):
    r = _base(c, pid, key, slot)
    n, mean, var = (r["n"], r["mean"], r["var"]) if r else (0, 0.0, 0.0)
    for _ in range(times):
        n += 1
        a = 1.0 / min(n, nmax)
        d = x - mean
        mean += a * d
        var = (1 - a) * (var + a * d * d)
    c.execute("""INSERT INTO anomaly_base(profile_id, key, slot, n, mean, var, updated) VALUES(?,?,?,?,?,?,?)
                 ON CONFLICT(profile_id, key, slot) DO UPDATE SET n=excluded.n, mean=excluded.mean, var=excluded.var,
                 updated=excluded.updated""", (pid, key, slot, n, mean, var, now_ts))


def expected(c, pid, key, ts):
    """-> (mean, std, n, art) der passenden Stunde oder None, solange nicht genug gelernt ist."""
    hod, how = _slots(ts)
    r = _base(c, pid, key, how)
    if r and r["n"] >= READY_HOW:
        return r["mean"], math.sqrt(max(r["var"], 0)), r["n"], "week"
    r = _base(c, pid, key, hod)
    if r and r["n"] >= READY_HOD:
        return r["mean"], math.sqrt(max(r["var"], 0)), r["n"], "day"
    return None


def judge(base, value, unit, k):
    """-> dict(hit, value, expected, upper, z) – nur Ausschläge nach oben, mit Mindestabstand in echten Einheiten."""
    mean, std, _, _ = base
    x = tf(value, unit)
    if unit == "bps":
        floor = 0.12
    else:
        floor = max(0.15 * abs(mean), FLOOR.get(unit, 0) / 4, 1e-6)
    s = max(std, floor)
    z = (x - mean) / s
    exp_v, upper = itf(mean, unit), itf(mean + k * s, unit)
    gap = value - exp_v
    min_gap = FLOOR.get(unit, 0) or 0.5 * abs(exp_v)
    hit = z > k and gap >= min_gap
    return dict(hit=hit, value=value, expected=max(0.0, exp_v), upper=max(0.0, upper), z=round(z, 1))


def _hour_means(c, sid, h0, h1):
    """Stundenmittel einer Reihe von h0 bis h1 (Epoch-Stunden, h1 ausschließlich) -> {stunde: (mittel, anzahl)}"""
    return {r["h"]: (r["v"], r["n"]) for r in c.execute(
        "SELECT ts / 3600 AS h, AVG(value) AS v, COUNT(*) AS n FROM metrics WHERE series_id=? AND ts>=? AND ts<? GROUP BY h",
        (sid, h0 * 3600, h1 * 3600))}


def _blocked_hours(c, pid, key):
    """Stunden, in denen zu dieser Reihe eine (nicht als normal bestätigte) Auffälligkeit offen war -> nicht lernen."""
    out = []
    for r in c.execute("""SELECT first_ts, closed_ts FROM anomalies WHERE profile_id=? AND key=? AND kind='metric'
                          AND status IN ('open', 'closed', 'pending')""", (pid, key)):
        out.append((r["first_ts"] - 1800, r["closed_ts"] or time.time()))
    return out


def learn_metrics(c, pid, now_ts=None):
    """Alle seit dem letzten Lauf vollständig vergangenen Stunden einlernen (beim ersten Mal rückwirkend aus den
    gespeicherten Messwerten, höchstens 14 Tage)."""
    now_ts = now_ts or time.time()
    cur = int(now_ts // 3600)
    last = _seen(c, pid, "learned_h")
    start = max(cur - BACKFILL_H, (last + 1) if last is not None else 0)
    if start >= cur:
        return 0
    n = 0
    for s in c.execute("SELECT id, key FROM series WHERE profile_id=?", (pid,)).fetchall():
        if not included(s["key"]):
            continue
        unit = unit_of(s["key"])
        blocked = _blocked_hours(c, pid, s["key"])
        for h, (v, cnt) in sorted(_hour_means(c, s["id"], start, cur).items()):
            if v is None or any(a < (h + 1) * 3600 and b > h * 3600 for a, b in blocked):
                continue
            hod, how = _slots(h * 3600 + 1800)
            x = tf(v, unit)
            _learn(c, pid, s["key"], hod, x, NMAX_HOD, now_ts)
            _learn(c, pid, s["key"], how, x, NMAX_HOW, now_ts)
            n += 1
    _set_seen(c, pid, "learned_h", cur - 1)
    return n


# ------------------------------------------------------------ Anwesenheit
def _events(c, did, since_iso):
    from .db import parse_ts
    return [(parse_ts(r["ts"]).timestamp(), r["online"]) for r in c.execute(
        "SELECT ts, online FROM status_events WHERE device_id=? ORDER BY ts", (did,))]


def presence_hours(events, h0, h1):
    """Aus Online/Offline-Wechseln: je Stunde 1, wenn das Gerät in der Stunde irgendwann online war, sonst 0; Stunden vor
    dem ersten bekannten Ereignis fehlen. -> {stunde: 0|1}"""
    out = {}
    if not events:
        return out
    i, state = 0, None
    for h in range(h0, h1):
        a, b = h * 3600, (h + 1) * 3600
        while i < len(events) and events[i][0] < a:
            state = events[i][1]
            i += 1
        on = state == 1
        j = i
        while j < len(events) and events[j][0] < b:
            on = on or events[j][1] == 1
            j += 1
        if state is None and j == i:
            continue  # noch nichts bekannt
        out[h] = 1 if on else 0
    return out


def _devices(c, pid):
    return c.execute("SELECT id, name, online, type FROM devices WHERE profile_id=? AND status='confirmed'", (pid,)).fetchall()


def learn_presence(c, pid, now_ts=None):
    now_ts = now_ts or time.time()
    cur = int(now_ts // 3600) - PRES_LAG_H
    last = _seen(c, pid, "presence_h")
    start = max(cur - PRES_BACKFILL_D * 24, (last + 1) if last is not None else 0)
    if start >= cur:
        return 0
    n = 0
    for d in _devices(c, pid):
        for h, on in presence_hours(_events(c, d["id"], None), start, cur).items():
            hod, _ = _slots(h * 3600 + 1800)
            _learn(c, pid, f"on:d{d['id']}", hod, float(on), PRES_NMAX, now_ts)
            n += 1
    _set_seen(c, pid, "presence_h", cur - 1)
    return n


# ------------------------------------------------------------ Beschriftung
def label(c, pid, key):
    """-> (deutsch, englisch, device_id)"""
    kind, _, rest = key.partition(":")
    arrow = {"rx": ("↓ Download", "↓ download"), "tx": ("↑ Upload", "↑ upload")}
    try:
        if kind.startswith("i") and kind[1:].isdigit():
            r = c.execute("SELECT name, device_id FROM integrations WHERE id=?", (int(kind[1:]),)).fetchone()
            name, did = (r["name"], r["device_id"]) if r else (f"Integration {kind[1:]}", None)
            p = rest.split(":")
            if p[0] == "wan" and len(p) == 2:
                de, en = arrow.get(p[1], (p[1], p[1]))
                return f"{name}: Internet {de}", f"{name}: internet {en}", did
            if p[0] == "port" and len(p) == 3:
                de, en = ("eingehend", "in") if p[2] == "rx" else ("ausgehend", "out")
                return f"{name}: Port {p[1]} {de}", f"{name}: port {p[1]} {en}", did
            if p[0] == "if" and len(p) == 3:
                de, en = arrow.get(p[2], (p[2], p[2]))
                return f"{name}: {p[1]} {de}", f"{name}: {p[1]} {en}", did
            names = {"dns:qpm": ("DNS-Anfragen pro Minute", "DNS queries per minute"),
                     "dns:bpm": ("blockierte DNS-Anfragen pro Minute", "blocked DNS queries per minute"),
                     "dns:blocked_pct": ("Anteil blockierter DNS-Anfragen", "share of blocked DNS queries"),
                     "disk_temp_max": ("höchste Laufwerkstemperatur", "highest drive temperature")}
            de, en = names.get(rest, (rest, rest))
            return f"{name}: {de}", f"{name}: {en}", did
        if kind == "q":
            host, _, what = rest.rpartition(":")
            de, en = {"rtt": ("Latenz zu", "latency to"), "loss": ("Paketverlust zu", "packet loss to"),
                      "jitter": ("Jitter zu", "jitter to")}.get(what, (what, what))
            return f"{de} {host}", f"{en.capitalize()} {host}", None
        if kind.startswith("k") and kind[1:].isdigit():
            r = c.execute("SELECT label, device_id FROM service_checks WHERE id=?", (int(kind[1:]),)).fetchone()
            nm = r["label"] if r else f"#{kind[1:]}"
            return f"Antwortzeit {nm}", f"Response time {nm}", r["device_id"] if r else None
        if kind.startswith(("d", "c")) and kind[1:].isdigit():
            did = int(kind[1:])
            r = c.execute("SELECT name FROM devices WHERE id=?", (did,)).fetchone()
            nm = r["name"] if r else f"#{did}"
            de, en = {"power": ("Leistung", "power"), "up": ("Upload", "upload"), "down": ("Download", "download"),
                      "rtt": ("Antwortzeit", "response time")}.get(rest, (rest, rest))
            return f"{nm}: {de}", f"{nm}: {en}", did
    except Exception:  # noqa: BLE001 – Beschriftung darf nie stören
        pass
    return key, key, None


def describe(c, row):
    """Meldungstext einer Auffälligkeit in beiden Sprachen."""
    d = json.loads(row["detail"] or "{}")
    if row["kind"] == "metric":
        u = row["unit"] or ""
        de = (f"{d.get('label_de', row['key'])}: {fmt(row['value'], u)} – üblich um diese Zeit {fmt(row['expected'], u)} "
              f"(bis {fmt(row['upper'], u)})")
        en = (f"{d.get('label_en', row['key'])}: {fmt(row['value'], u, 'en')} – usual at this time {fmt(row['expected'], u, 'en')} "
              f"(up to {fmt(row['upper'], u, 'en')})")
        return de, en
    name = d.get("device") or "?"
    if row["kind"] == "presence_on":
        hh, pct = d.get("hour", 0), round((row["expected"] or 0) * 100)
        if pct < 1:
            return f"{name} ist online – um {hh} Uhr sonst nie", f"{name} is online – never at {hh}:00 otherwise"
        return (f"{name} ist online – um {hh} Uhr sonst fast nie (an {pct} % der Tage)",
                f"{name} is online – almost never at {hh}:00 otherwise (on {pct} % of days)")
    if row["kind"] == "presence_off":
        return (f"{name} fehlt seit über einer Stunde – ist um diese Zeit sonst fast immer da",
                f"{name} has been missing for over an hour – usually almost always present at this time")
    if row["kind"] == "ports_new":
        ports = ", ".join(map(str, d.get("opened") or []))
        return f"{name}: neue offene Ports {ports}", f"{name}: newly open ports {ports}"
    if row["kind"] == "identity":
        return (f"{name}: DHCP-Fingerabdruck hat sich geändert ({d.get('old') or '?'} → {d.get('new') or '?'}) – "
                f"anderes Gerät mit derselben MAC {d.get('mac', '')}?",
                f"{name}: DHCP fingerprint changed ({d.get('old') or '?'} → {d.get('new') or '?'}) – "
                f"another device using the same MAC {d.get('mac', '')}?")
    return row["kind"], row["kind"]


# ------------------------------------------------------------ Auffälligkeiten anlegen, schließen
def _row(c, pid, kind, key, statuses=("pending", "open")):
    return c.execute(f"""SELECT * FROM anomalies WHERE profile_id=? AND kind=? AND key=? AND status IN ({','.join('?' * len(statuses))})
                         ORDER BY id DESC LIMIT 1""", (pid, kind, key, *statuses)).fetchone()


def _open(c, pid, kind, key, now_ts, *, device_id=None, value=None, exp=None, upper=None, unit="", detail=None, confirm=False):
    """Treffer verbuchen. confirm=False: erster Treffer bleibt „pending“, erst der zweite öffnet. -> Zeile, wenn neu offen."""
    r = _row(c, pid, kind, key)
    det = json.dumps(detail or {}, ensure_ascii=False)
    if r:
        status = "open"  # zweiter Treffer hintereinander (oder schon offen)
        c.execute("""UPDATE anomalies SET last_ts=?, value=MAX(COALESCE(value, ?), ?), expected=?, upper=?, hits=hits+1, status=?, detail=?
                     WHERE id=?""", (now_ts, value, value, exp, upper, status, det, r["id"]))
        opened = r["status"] == "pending" and status == "open"
        return c.execute("SELECT * FROM anomalies WHERE id=?", (r["id"],)).fetchone() if opened else None
    status = "open" if confirm else "pending"
    aid = c.execute("""INSERT INTO anomalies(profile_id, kind, key, device_id, first_ts, last_ts, value, expected, upper, unit, detail, status, hits)
                       VALUES(?,?,?,?,?,?,?,?,?,?,?,?,1)""",
                    (pid, kind, key, device_id, now_ts, now_ts, value, exp, upper, unit, det, status)).lastrowid
    return c.execute("SELECT * FROM anomalies WHERE id=?", (aid,)).fetchone() if confirm else None


def _clear(c, pid, kind, key, now_ts):
    r = _row(c, pid, kind, key)
    if not r:
        return
    if r["status"] == "pending":
        c.execute("DELETE FROM anomalies WHERE id=?", (r["id"],))
    else:
        c.execute("UPDATE anomalies SET status='closed', closed_ts=? WHERE id=?", (now_ts, r["id"]))


def _notify(c, pid, row):
    from .scan.runner import event
    de, en = describe(c, row)
    event(c, pid, "anomaly", row["device_id"], text_de=de, text_en=en, anomaly_id=row["id"], what=row["kind"])


# ------------------------------------------------------------ Prüfungen
def check_metrics(c, pid, cfg, now_ts):
    k = SENS[cfg["sensitivity"]]["k"]
    excl = set(cfg["exclude"])
    out = []
    for s in c.execute("SELECT id, key FROM series WHERE profile_id=?", (pid,)).fetchall():
        key = s["key"]
        if not included(key, excl):
            continue
        if (_seen(c, pid, f"mute:{key}") or 0) > now_ts:
            continue
        r = c.execute("SELECT AVG(value) AS v, COUNT(*) AS n FROM metrics WHERE series_id=? AND ts>=? AND ts<=?",
                      (s["id"], now_ts - WINDOW_S, now_ts)).fetchone()
        if not r["n"]:
            continue  # keine frischen Werte: nichts zu sagen (offene bleiben bis zum nächsten Wert)
        base = expected(c, pid, key, now_ts)
        if not base:
            continue
        unit = unit_of(key)
        j = judge(base, r["v"], unit, k)
        if j["hit"]:
            de, en, did = label(c, pid, key)
            row = _open(c, pid, "metric", key, now_ts, device_id=did, value=j["value"], exp=j["expected"], upper=j["upper"], unit=unit,
                        detail=dict(label_de=de, label_en=en, z=j["z"], basis=base[3], n=base[2]))
            if row:
                out.append(row)
        else:
            _clear(c, pid, "metric", key, now_ts)
    return out


def check_presence(c, pid, cfg, now_ts):
    p = SENS[cfg["sensitivity"]]["p"]
    excl = set(cfg["exclude"])
    hod, _ = _slots(now_ts)
    prev = (hod - 1) % 24
    out = []
    for d in _devices(c, pid):
        key = f"on:d{d['id']}"
        if f"d{d['id']}" in excl:
            continue
        b, bp = _base(c, pid, key, hod), _base(c, pid, key, prev)
        nxt = _base(c, pid, key, (hod + 1) % 24)
        if not b or b["n"] < PRES_READY:
            continue
        if d["online"] == 1:
            _clear(c, pid, "presence_off", key, now_ts)
            near = max(b["mean"], (bp["mean"] if bp else 0), (nxt["mean"] if nxt else 0))
            if near < p and (_seen(c, pid, f"mute:{key}") or 0) <= now_ts:
                row = _open(c, pid, "presence_on", key, now_ts, device_id=d["id"], value=1, exp=b["mean"], unit="",
                            detail=dict(device=d["name"], hour=hod), confirm=True)
                if row:
                    out.append(row)
        elif d["online"] == 0:
            _clear(c, pid, "presence_on", key, now_ts)
            last_on = c.execute("SELECT ts FROM status_events WHERE device_id=? AND online=0 ORDER BY ts DESC LIMIT 1", (d["id"],)).fetchone()
            from .db import parse_ts
            gone_s = now_ts - parse_ts(last_on["ts"]).timestamp() if last_on else 0
            if b["mean"] >= 1 - p and bp and bp["n"] >= PRES_READY and bp["mean"] >= 1 - p and gone_s >= 3600 \
                    and (_seen(c, pid, f"mute:{key}") or 0) <= now_ts:
                row = _open(c, pid, "presence_off", key, now_ts, device_id=d["id"], value=0, exp=b["mean"], unit="",
                            detail=dict(device=d["name"], hour=hod, gone_s=round(gone_s)), confirm=True)
                if row:
                    out.append(row)
    return out


def check_ports(c, pid, cfg, now_ts):
    excl = set(cfg["exclude"])
    last = _seen(c, pid, "ports_change_id")
    top = c.execute("SELECT MAX(id) FROM changes WHERE profile_id=?", (pid,)).fetchone()[0] or 0
    out = []
    if last is not None:
        for r in c.execute("""SELECT ch.id, ch.device_id, ch.detail, d.name FROM changes ch JOIN devices d ON d.id=ch.device_id
                              WHERE ch.profile_id=? AND ch.id>? AND ch.field='ports' AND d.status='confirmed'""", (pid, last)):
            opened = (json.loads(r["detail"] or "{}").get("opened") or [])
            if not opened or f"d{r['device_id']}" in excl:
                continue
            row = _open(c, pid, "ports_new", f"ports:d{r['device_id']}:{r['id']}", now_ts, device_id=r["device_id"],
                        detail=dict(device=r["name"], opened=opened), confirm=True)
            if row:
                out.append(row)
    _set_seen(c, pid, "ports_change_id", top)
    return out


def _fingerprint(r):
    return "|".join(x for x in (r["prl"] or "", r["vendor"] or "") if x)


def check_identity(c, pid, cfg, now_ts):
    excl = set(cfg["exclude"])
    known = {}
    for r in c.execute("""SELECT i.mac, d.id, d.name FROM interfaces i JOIN devices d ON d.id=i.device_id
                          WHERE d.profile_id=? AND d.status='confirmed' AND i.mac<>''""", (pid,)):
        known[r["mac"].upper()] = (r["id"], r["name"])
    out = []
    for r in c.execute("SELECT * FROM dhcp_seen WHERE profile_id=?", (pid,)).fetchall():
        mac = r["mac"].upper()
        fp = _fingerprint(r)
        if not fp:
            continue
        prev = _seen(c, pid, f"fp:{mac}")
        if prev == fp:
            continue
        _set_seen(c, pid, f"fp:{mac}", fp)
        if prev is None or mac not in known or f"d{known[mac][0]}" in excl:
            continue
        old_os = _seen(c, pid, f"fpos:{mac}") or prev.split("|")[-1][:40]
        row = _open(c, pid, "identity", f"id:{mac}:{fp}", now_ts, device_id=known[mac][0],
                    detail=dict(device=known[mac][1], mac=mac, old=old_os, new=r["os"] or r["vendor"] or fp[:40]), confirm=True)
        if row:
            out.append(row)
    for r in c.execute("SELECT mac, os FROM dhcp_seen WHERE profile_id=? AND os<>''", (pid,)).fetchall():
        _set_seen(c, pid, f"fpos:{r['mac'].upper()}", r["os"])
    return out


def sample_clients(c, pid, now_ts):
    """Datenrate je Gerät (aus den Integrationen) als Messreihe c<id>:down/up ablegen – alle 15 Minuten."""
    from . import clienttraffic, metrics
    live, _ = clienttraffic.collect(c, pid)
    if not live:
        return 0
    by_mac = {r["mac"].upper(): r["device_id"] for r in c.execute(
        """SELECT i.mac, i.device_id FROM interfaces i JOIN devices d ON d.id=i.device_id
           WHERE d.profile_id=? AND d.status='confirmed' AND i.mac<>''""", (pid,))}
    vals = {}
    for mac, x in live.items():
        did = by_mac.get(mac.upper())
        if did:
            vals[f"c{did}:down"] = (vals.get(f"c{did}:down") or 0) + (x["down"] or 0)
            vals[f"c{did}:up"] = (vals.get(f"c{did}:up") or 0) + (x["up"] or 0)
    metrics.put(c, pid, vals, ts=now_ts)
    return len(vals)


def run(pid, log=print, now_ts=None, force=False):
    """Alle 15 Minuten: Messwerte je Gerät ablegen, vergangene Stunden lernen, prüfen, Neues melden."""
    now_ts = now_ts or time.time()
    with db() as c:
        cfg = settings(c, pid)
        if not cfg["enabled"]:
            return None
        if not force and now_ts - (_seen(c, pid, "run_ts") or 0) < EVAL_S - 5:
            return None
        _set_seen(c, pid, "run_ts", now_ts)
        sample_clients(c, pid, now_ts)
        learn_metrics(c, pid, now_ts)
        learn_presence(c, pid, now_ts)
        new = (check_metrics(c, pid, cfg, now_ts) + check_presence(c, pid, cfg, now_ts) + check_ports(c, pid, cfg, now_ts)
               + check_identity(c, pid, cfg, now_ts))
        c.execute("UPDATE anomalies SET status='closed', closed_ts=? WHERE profile_id=? AND status='open' AND kind IN ('ports_new', 'identity') AND last_ts<?",
                  (now_ts, pid, now_ts - 3 * 86400))
        for row in new:
            _notify(c, pid, row)
    if new:
        log(f"Auffälligkeiten Profil {pid}: {len(new)} neu")
    return dict(new=len(new))


def prune(c):
    c.execute("DELETE FROM anomalies WHERE status IN ('closed', 'normal') AND COALESCE(closed_ts, last_ts) < ?", (time.time() - KEEP_DAYS * 86400,))
    c.execute("DELETE FROM anomalies WHERE status='pending' AND last_ts < ?", (time.time() - 2 * 3600,))


# ------------------------------------------------------------ Bedienung
def mark_normal(c, pid, aid):
    r = c.execute("SELECT * FROM anomalies WHERE id=? AND profile_id=?", (aid, pid)).fetchone()
    if not r:
        return False
    now_ts = time.time()
    if r["kind"] == "metric" and r["value"] is not None:
        hod, how = _slots(r["first_ts"])
        x = tf(r["value"], r["unit"] or "")
        _learn(c, pid, r["key"], hod, x, NMAX_HOD, now_ts, times=3)
        _learn(c, pid, r["key"], how, x, NMAX_HOW, now_ts, times=3)
        _set_seen(c, pid, f"mute:{r['key']}", now_ts + MUTE_S)
    elif r["kind"] in ("presence_on", "presence_off"):
        hod, _ = _slots(r["first_ts"])
        b = _base(c, pid, r["key"], hod)
        if b:
            m = max(b["mean"], 0.25) if r["kind"] == "presence_on" else min(b["mean"], 0.8)
            c.execute("UPDATE anomaly_base SET mean=? WHERE profile_id=? AND key=? AND slot=?", (m, pid, r["key"], hod))
        _set_seen(c, pid, f"mute:{r['key']}", now_ts + MUTE_S)
    c.execute("UPDATE anomalies SET status='normal', closed_ts=COALESCE(closed_ts, ?) WHERE id=?", (now_ts, aid))
    return True


def exclude_key(r):
    """Was „nicht mehr melden“ ausschließt: die Messreihe, sonst das Gerät."""
    return r["key"] if r["kind"] == "metric" else f"d{r['device_id']}" if r["device_id"] else r["key"]


def exclude(c, pid, aid):
    r = c.execute("SELECT * FROM anomalies WHERE id=? AND profile_id=?", (aid, pid)).fetchone()
    if not r:
        return None
    cfg = settings(c, pid)
    k = exclude_key(r)
    if k not in cfg["exclude"]:
        save_settings(c, pid, dict(exclude=cfg["exclude"] + [k]))
    c.execute("""UPDATE anomalies SET status='normal', closed_ts=COALESCE(closed_ts, ?) WHERE profile_id=? AND status IN ('open', 'pending')
                 AND (key=? OR (device_id=? AND kind<>'metric'))""", (time.time(), pid, k, r["device_id"] if k.startswith("d") else -1))
    return k


def _exclude_label(c, pid, k):
    if k.startswith("d") and k[1:].isdigit():
        r = c.execute("SELECT name FROM devices WHERE id=?", (int(k[1:]),)).fetchone()
        nm = r["name"] if r else k
        return nm, nm
    de, en, _ = label(c, pid, k)
    return de, en


def learning(c, pid):
    keys = [s["key"] for s in c.execute("SELECT key FROM series WHERE profile_id=?", (pid,)) if included(s["key"])]
    ready = 0
    for k in keys:
        r = c.execute("SELECT MAX(n) AS n FROM anomaly_base WHERE profile_id=? AND key=? AND slot<100", (pid, k)).fetchone()
        ready += 1 if r["n"] and r["n"] >= READY_HOD else 0
    devs = _devices(c, pid)
    dready = sum(1 for d in devs if (c.execute("SELECT MAX(n) FROM anomaly_base WHERE profile_id=? AND key=?",
                                               (pid, f"on:d{d['id']}")).fetchone()[0] or 0) >= PRES_READY)
    return dict(series=len(keys), series_ready=ready, devices=len(devs), devices_ready=dready)


def listing(c, pid, days=14):
    cfg = settings(c, pid)
    items = []
    for r in c.execute("""SELECT * FROM anomalies WHERE profile_id=? AND status<>'pending' AND (status='open' OR last_ts>=?)
                          ORDER BY (status='open') DESC, last_ts DESC LIMIT 200""", (pid, time.time() - days * 86400)):
        de, en = describe(c, r)
        items.append(dict(id=r["id"], kind=r["kind"], key=r["key"], device_id=r["device_id"], status=r["status"], first_ts=r["first_ts"],
                          last_ts=r["last_ts"], closed_ts=r["closed_ts"], text_de=de, text_en=en, exclude_key=exclude_key(r)))
    return dict(settings=cfg, items=items, learning=learning(c, pid),
                excluded=[dict(key=k, **dict(zip(("label_de", "label_en"), _exclude_label(c, pid, k)))) for k in cfg["exclude"]])


def open_items(c, pid, limit=5):
    if not settings(c, pid)["enabled"]:
        return []
    out = []
    for r in c.execute("SELECT * FROM anomalies WHERE profile_id=? AND status='open' ORDER BY last_ts DESC LIMIT ?", (pid, limit)):
        de, en = describe(c, r)
        out.append(dict(id=r["id"], kind=r["kind"], device_id=r["device_id"], text_de=de, text_en=en))
    return out
