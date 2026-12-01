"""Regeln: „Wenn <Gerät offline> bzw. <Dienst-Prüfung gestört> seit N Minuten, dann <Aktion>“ – z. B. „Kamera offline →
PoE neu starten“, „Access Point antwortet nicht → Switch-Port aus und wieder an“, „Router hängt → Steckdose aus/an“.

Eine Regel entsteht aus einer angebotenen Aktion (actions.available) wie ein Zeitplan. Abschalten (Port aus, Ausgang
aus) wird nach RESTORE_MIN Minuten automatisch zurückgenommen – das ist der eigentliche Neustart.

Bremsen, damit eine Regel nicht das Netz durchschaltet:
- einmal je Ausfall (erneut erst nach Erholung), dazwischen mindestens cooldown_min, höchstens max_per_day je Tag;
- nicht, wenn das übergeordnete Gerät (Uplink) ebenfalls offline ist – dann hilft der Neustart hier nicht;
- nicht bei Massenausfall (mehr als MASS_SHARE der überwachten Geräte offline, mindestens MASS_MIN) – dann liegt es
  eher am Netz oder an díktyo selbst;
- vor jedem Lauf wird geprüft, ob die Aktion noch angeboten und nicht gesperrt ist (Aussperr-Schutz wie bei Zeitplänen).
Jede Auslösung und jedes Überspringen steht in last_result; ausgeführte Aktionen im Aktionsprotokoll; Ereignis „rule_fired“.
"""
import datetime as dt
import json

from . import actions
from .db import db, now, parse_ts

KINDS = ("poe_cycle", "port", "reboot", "relay", "vm", "container", "wol", "poe")
RESTORE_MIN = 1
MASS_SHARE, MASS_MIN = 0.5, 4
TRIGGERS = ("offline", "check_down")


class RuleError(Exception):
    pass


def _restores(kind, params):
    """Wird die Aktion nach RESTORE_MIN zurückgenommen (Abschalten = Neustart)?"""
    return (kind == "port" and params.get("up") is False) or (kind in ("relay", "poe") and params.get("on") is False)


def create(c, pid, user_id, did, key, trigger, delay_min=3, cooldown_min=30, max_per_day=3, port=0, check_id=None):
    acts = {a["key"]: a for a in actions.available(c, pid, did, port or None)}
    a = acts.get(key)
    if not a:
        raise RuleError("Diese Aktion ist für das Gerät nicht (mehr) verfügbar – Ansicht neu laden")
    if a["kind"] not in KINDS:
        raise RuleError("Diese Aktion eignet sich nicht für eine Regel (nur Neustart, PoE, Port, Steckdose, VM/Container, Aufwecken)")
    if a["blocked"]:
        raise RuleError(a["blocked"])
    if trigger not in TRIGGERS:
        raise RuleError("Unbekannter Auslöser")
    if trigger == "check_down":
        ck = c.execute("SELECT id FROM service_checks WHERE id=? AND profile_id=? AND device_id=?", (check_id, pid, did)).fetchone()
        if not ck:
            raise RuleError("Diese Dienst-Prüfung gibt es nicht")
    try:
        delay, cool, maxd = int(delay_min), int(cooldown_min), int(max_per_day)
    except (TypeError, ValueError):
        raise RuleError("Zahlen bitte als ganze Minuten angeben")
    if not (1 <= delay <= 1440 and 5 <= cool <= 1440 and 1 <= maxd <= 24):
        raise RuleError("Wartezeit 1–1440 min, Pause 5–1440 min, höchstens 1–24 Läufe am Tag")
    params = json.dumps(a["params"], ensure_ascii=False)
    if c.execute("""SELECT 1 FROM rules WHERE profile_id=? AND trigger_device_id=? AND trigger=? AND COALESCE(check_id, 0)=? AND device_id=?
                    AND integration_id=? AND kind=? AND params=?""",
                 (pid, did, trigger, check_id or 0 if trigger == "check_down" else 0, did, a["integration_id"], a["kind"], params)).fetchone():
        raise RuleError("Diese Regel gibt es schon")
    return c.execute("""INSERT INTO rules(profile_id, trigger, trigger_device_id, check_id, delay_min, device_id, integration_id, kind, params, label,
                        port, cooldown_min, max_per_day, enabled, created, created_by) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,1,?,?)""",
                     (pid, trigger, did, check_id if trigger == "check_down" else None, delay, did, a["integration_id"], a["kind"],
                      params, a["label"], port or 0, cool, maxd, now(), user_id)).lastrowid


def _offline_since(c, did):
    """Beginn des aktuellen Ausfalls (erste Offline-Meldung nach der letzten Online-Meldung) oder None, wenn online."""
    d = c.execute("SELECT online FROM devices WHERE id=?", (did,)).fetchone()
    if not d or d["online"] != 0:
        return None
    last_on = c.execute("SELECT MAX(ts) AS t FROM status_events WHERE device_id=? AND online=1", (did,)).fetchone()["t"]
    r = c.execute("SELECT MIN(ts) AS t FROM status_events WHERE device_id=? AND online=0" + (" AND ts>?" if last_on else ""),
                  (did, last_on) if last_on else (did,)).fetchone()
    return r["t"]


def condition(c, r):
    """-> (Beginn der Störung als ISO-Zeit, Beschreibung) oder (None, '')"""
    if r["trigger"] == "offline":
        since = _offline_since(c, r["trigger_device_id"])
        return since, "offline"
    ck = c.execute("SELECT * FROM service_checks WHERE id=?", (r["check_id"],)).fetchone()
    if ck and ck["enabled"] and ck["status"] == "down":
        from .checks import label
        return ck["since"], f"{label(ck)} gestört"
    return None, ""


def _mass_outage(c, pid):
    on, off = 0, 0
    for r in c.execute("SELECT online FROM devices WHERE profile_id=? AND status='confirmed' AND online IS NOT NULL", (pid,)):
        on, off = on + (r["online"] == 1), off + (r["online"] == 0)
    return off >= MASS_MIN and off > MASS_SHARE * (on + off)


def _uplink_down(c, did):
    up, _ = actions._uplink(c, did)
    if not up:
        return ""
    d = c.execute("SELECT name, online FROM devices WHERE id=?", (up,)).fetchone()
    return d["name"] if d and d["online"] == 0 else ""


def _allowed(c, r):
    from .schedules import _identity
    want = _identity(r["kind"], json.loads(r["params"]))
    for a in actions.available(c, r["profile_id"], r["device_id"], r["port"] or None):
        if a["kind"] == r["kind"] and a["integration_id"] == r["integration_id"] and _identity(a["kind"], a["params"]) == want:
            return a["blocked"]
    return "Aktion für das Gerät nicht mehr verfügbar"


def _result(c, rid, text, **extra):
    sets = dict(last_result=f"{now()[:16].replace('T', ' ')} {text}"[:400], **extra)
    c.execute(f"UPDATE rules SET {', '.join(k + '=?' for k in sets)} WHERE id=?", (*sets.values(), rid))


def run_due(log=print, t=None):
    """Vom Hintergrunddienst (alle paar Sekunden): Bedingungen prüfen und fällige Regeln ausführen. -> Anzahl Auslösungen"""
    from .scan import runner
    t = t or dt.datetime.now().astimezone()
    fired = 0
    with db() as c:
        rows = [dict(r) for r in c.execute("SELECT * FROM rules WHERE enabled=1")]
    for r in rows:
        with db() as c:
            if not c.execute("SELECT 1 FROM devices WHERE id=?", (r["device_id"],)).fetchone():
                continue
            since, what = condition(c, r)
            if not since:
                if r["fired_for"] and r["state"] != "ok":  # nach einer Auslösung wieder in Ordnung
                    _result(c, r["id"], "wieder in Ordnung", state="ok")
                elif r["state"] != "ok":
                    c.execute("UPDATE rules SET state='ok' WHERE id=?", (r["id"],))
                continue
            if r["fired_for"] == since or t - parse_ts(since) < dt.timedelta(minutes=r["delay_min"]):
                continue
            day = t.date().isoformat()
            runs = r["runs_today"] if r["runs_day"] == day else 0
            reason = ""
            if r["last_run"] and t - parse_ts(r["last_run"]) < dt.timedelta(minutes=r["cooldown_min"]):
                reason = f"Pause nach dem letzten Lauf ({r['cooldown_min']} min)"
            elif runs >= r["max_per_day"]:
                reason = f"heute schon {runs}× ausgelöst (höchstens {r['max_per_day']})"
            elif _mass_outage(c, r["profile_id"]):
                reason = "viele Geräte gleichzeitig offline – vermutlich ein Netz- oder díktyo-Problem"
            elif r["trigger"] == "offline" and _uplink_down(c, r["trigger_device_id"]):
                reason = f"übergeordnetes Gerät „{_uplink_down(c, r['trigger_device_id'])}“ ist auch offline"
            else:
                reason = _allowed(c, r)
            if reason:
                if r["state"] != "skipped" or not (r["last_result"] or "").endswith(reason):
                    _result(c, r["id"], f"übersprungen: {reason}", state="skipped")
                continue
            params = json.loads(r["params"])
        undo = str(RESTORE_MIN) if _restores(r["kind"], params) else None
        res = actions.execute(None, r["profile_id"], None, r["kind"], r["integration_id"], params, interactive=False, undo=undo,
                              device_id=r["device_id"], label=f"Regel: {r['label']}")
        fired += 1
        ok = res["status"] == "done"
        with db() as c:
            dname = (c.execute("SELECT name FROM devices WHERE id=?", (r["trigger_device_id"],)).fetchone() or {"name": "?"})["name"]
            _result(c, r["id"], ("ausgeführt" if ok else "fehlgeschlagen") + f" ({dname} {what}): {res.get('message', '')}",
                    state="fired" if ok else "failed", fired_for=since, last_run=t.isoformat(timespec="seconds"),
                    runs_today=runs + 1, runs_day=day)
            runner.event(c, r["profile_id"], "rule_fired", r["device_id"], name=dname, label=r["label"], what=what, ok=ok,
                         message=res.get("message", ""), rule_id=r["id"])
        log(f"Regel {r['id']} ({r['label']}): {res['status']} {res.get('message', '')}")
    return fired


def listing(c, pid, did=None):
    q = """SELECT r.*, d.name AS device, td.name AS trigger_device FROM rules r LEFT JOIN devices d ON d.id=r.device_id
           LEFT JOIN devices td ON td.id=r.trigger_device_id WHERE r.profile_id=?"""
    args = [pid]
    if did:
        q += " AND (r.device_id=? OR r.trigger_device_id=?)"
        args += [did, did]
    out = []
    for r in c.execute(q + " ORDER BY r.id", args):
        ck = c.execute("SELECT * FROM service_checks WHERE id=?", (r["check_id"],)).fetchone() if r["check_id"] else None
        from .checks import label
        out.append(dict(id=r["id"], device_id=r["device_id"], device=r["device"], trigger=r["trigger"], trigger_device=r["trigger_device"],
                        check=label(ck) if ck else None, delay_min=r["delay_min"], label=r["label"], kind=r["kind"],
                        restores=_restores(r["kind"], json.loads(r["params"])), cooldown_min=r["cooldown_min"], max_per_day=r["max_per_day"],
                        enabled=bool(r["enabled"]), state=r["state"], last_run=r["last_run"], last_result=r["last_result"]))
    return out


def export_rows(c):
    return dict(rules=[{k: r[k] for k in ("id", "profile_id", "trigger", "trigger_device_id", "check_id", "delay_min", "device_id", "integration_id",
                                           "kind", "params", "label", "port", "cooldown_min", "max_per_day", "enabled", "created")}
                       for r in c.execute("SELECT * FROM rules")])


def import_rows(c, exp, pmap, dmap, imap, cmap=None):
    for x in exp.get("rules", []):
        if x["profile_id"] in pmap and x["device_id"] in dmap and x["trigger_device_id"] in dmap and x["integration_id"] in imap:
            if x["check_id"] and (not cmap or x["check_id"] not in cmap):
                continue
            c.execute("""INSERT INTO rules(profile_id, trigger, trigger_device_id, check_id, delay_min, device_id, integration_id, kind, params, label,
                         port, cooldown_min, max_per_day, enabled, created) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                      (pmap[x["profile_id"]], x["trigger"], dmap[x["trigger_device_id"]], cmap.get(x["check_id"]) if x["check_id"] else None,
                       x["delay_min"], dmap[x["device_id"]], imap[x["integration_id"]], x["kind"], x["params"], x["label"], x["port"],
                       x["cooldown_min"], x["max_per_day"], x["enabled"], x["created"]))

