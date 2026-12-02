"""Regeln für neue Geräte: „Hersteller Espressif → Typ IoT, Standort Keller, Gruppe IoT, Quarantäne nie“.

Eine Regel prüft ein Gerät in dem Moment, in dem es zum ersten Mal auftaucht (Netzscan, Router-Integration, DHCP),
noch bevor die Quarantäne greift. Die Regeln laufen in ihrer Reihenfolge; die erste passende gilt. Alle gesetzten
Bedingungen müssen zutreffen (UND); innerhalb eines Felds trennt „|“ bzw. „,“ Alternativen (ODER).

Bedingungen (cond): vendor, hostname (Teilwort, ohne Groß/Klein), mac (Präfixe), cidr (Netze), type (erkannte Art),
os (Betriebssystem aus DHCP, Teilwort), random (ja/nein).
Wirkung (act): type, location_id, tags (ergänzen), group_id (Topologie-Gruppe), status (confirmed/ignored, leer = im
Posteingang lassen), quarantine (never/always, leer = wie eingestellt), watch (Wachliste).
"""
import ipaddress
import json
import re

from .db import now

COND_TEXT = ("vendor", "hostname", "os")
STATUS = ("", "confirmed", "ignored")
QUARANTINE = ("", "never", "always")


class RuleError(Exception):
    """Prüfmeldung für den Nutzer (fester deutscher Text, kein interner Fehler) – in `msg` abgelegt."""

    def __init__(self, msg):
        super().__init__(msg)
        self.msg = str(msg)


def _alts(v):
    return [x.strip() for x in re.split(r"[|,]", str(v or "")) if x.strip()]


def clean(c, pid, body):
    from . import catalog
    cond, act = dict(body.get("cond") or {}), dict(body.get("act") or {})
    out_c = {}
    for k in COND_TEXT:
        if _alts(cond.get(k)):
            out_c[k] = "|".join(_alts(cond[k]))[:200]
    macs = [m.upper().replace("-", ":") for m in _alts(cond.get("mac"))]
    for m in macs:
        if not re.fullmatch(r"[0-9A-F]{2}(:[0-9A-F]{2}){0,5}", m):
            raise RuleError(f"MAC-Präfix „{m}“ ungültig (z. B. 24:0A:C4)")
    if macs:
        out_c["mac"] = ",".join(macs)
    nets = _alts(cond.get("cidr"))
    for n in nets:
        try:
            ipaddress.ip_network(n, strict=False)
        except ValueError:
            raise RuleError(f"Netz „{n}“ ungültig (z. B. 192.168.20.0/24)")
    if nets:
        out_c["cidr"] = ",".join(nets)
    if cond.get("type"):
        if cond["type"] not in catalog.TYPES:
            raise RuleError("Unbekannte Geräteart")
        out_c["type"] = cond["type"]
    if cond.get("random") in ("yes", "no"):
        out_c["random"] = cond["random"]
    if not out_c:
        raise RuleError("Mindestens eine Bedingung angeben")
    out_a = {}
    if act.get("type"):
        if act["type"] not in catalog.TYPES:
            raise RuleError("Unbekannte Geräteart")
        out_a["type"] = act["type"]
    if act.get("location_id"):
        if not c.execute("SELECT 1 FROM locations WHERE id=? AND profile_id=?", (act["location_id"], pid)).fetchone():
            raise RuleError("Standort nicht gefunden")
        out_a["location_id"] = int(act["location_id"])
    tags = [str(x).strip()[:40] for x in (act.get("tags") if isinstance(act.get("tags"), list) else _alts(act.get("tags"))) if str(x).strip()][:10]
    if tags:
        out_a["tags"] = tags
    if act.get("group_id"):
        if not c.execute("SELECT 1 FROM topo_groups WHERE id=? AND profile_id=?", (act["group_id"], pid)).fetchone():
            raise RuleError("Gruppe nicht gefunden")
        out_a["group_id"] = int(act["group_id"])
    if act.get("status") in STATUS[1:]:
        out_a["status"] = act["status"]
    if act.get("quarantine") in QUARANTINE[1:]:
        out_a["quarantine"] = act["quarantine"]
    if act.get("watch"):
        out_a["watch"] = True
    if not out_a:
        raise RuleError("Mindestens eine Wirkung angeben")
    name = str(body.get("name") or "").strip()[:80]
    return name, out_c, out_a


def _facts(c, did):
    d = c.execute("SELECT * FROM devices WHERE id=?", (did,)).fetchone()
    data = json.loads(d["data"] or "{}")
    idt = data.get("ident") or {}
    macs = [r["mac"].upper() for r in c.execute("SELECT mac FROM interfaces WHERE device_id=? AND mac<>''", (did,))]
    ips = [r["address"] for r in c.execute("SELECT address FROM ip_addresses WHERE device_id=?", (did,))]
    return dict(vendor=" ".join(x for x in (idt.get("vendor"), d["manufacturer"], idt.get("manufacturer")) if x),
                hostname=" ".join(x for x in (d["hostname"], d["name"], (data.get("dhcp") or {}).get("hostname")) if x),
                os=(data.get("dhcp") or {}).get("os") or "", type=d["type"], macs=macs, ips=ips, random=bool(idt.get("random")))


def matches(cond, f):
    for k in COND_TEXT:
        if cond.get(k) and not any(a.lower() in (f[k] or "").lower() for a in _alts(cond[k])):
            return False
    if cond.get("mac") and not any(m.startswith(p) for m in f["macs"] for p in _alts(cond["mac"])):
        return False
    if cond.get("cidr"):
        nets = [ipaddress.ip_network(n, strict=False) for n in _alts(cond["cidr"])]
        hit = False
        for ip in f["ips"]:
            try:
                a = ipaddress.ip_address(ip)
            except ValueError:
                continue
            hit = hit or any(a.version == n.version and a in n for n in nets)
        if not hit:
            return False
    if cond.get("type") and cond["type"] != f["type"]:
        return False
    if cond.get("random") and (cond["random"] == "yes") != f["random"]:
        return False
    return True


def _apply_act(c, pid, did, rule, act):
    from . import watch
    d = c.execute("SELECT * FROM devices WHERE id=?", (did,)).fetchone()
    data = json.loads(d["data"] or "{}")
    sets = {}
    if act.get("type"):
        sets["type"] = act["type"]
    if act.get("location_id"):
        sets["location_id"] = act["location_id"]
    if act.get("tags"):
        tags = json.loads(d["tags"] or "[]")
        sets["tags"] = json.dumps(tags + [t for t in act["tags"] if t not in tags], ensure_ascii=False)
    if act.get("status"):
        sets["status"] = act["status"]
    data["devrule"] = dict(id=rule["id"], name=rule["name"], ts=now(), quarantine=act.get("quarantine", ""))
    sets["data"] = json.dumps(data, ensure_ascii=False)
    sets["updated"] = now()
    c.execute(f"UPDATE devices SET {', '.join(k + '=?' for k in sets)} WHERE id=?", (*sets.values(), did))
    if act.get("group_id"):
        c.execute("INSERT OR REPLACE INTO topo_group_members(device_id, group_id) VALUES(?,?)", (did, act["group_id"]))
    if act.get("watch"):
        try:
            watch.add(c, pid, did, f"Regel: {rule['name']}")
        except watch.WatchError:
            pass
    c.execute("UPDATE device_rules SET hits=hits+1, last_hit=? WHERE id=?", (now(), rule["id"]))


def apply(c, pid, did):
    """Erste passende Regel auf ein neues Gerät anwenden. -> Regel (dict) oder None"""
    rows = c.execute("SELECT * FROM device_rules WHERE profile_id=? AND enabled=1 ORDER BY position, id", (pid,)).fetchall()
    if not rows:
        return None
    f = _facts(c, did)
    for r in rows:
        cond = json.loads(r["cond"] or "{}")
        if cond and matches(cond, f):
            rule = dict(r)
            _apply_act(c, pid, did, rule, json.loads(r["act"] or "{}"))
            return rule
    return None


def apply_inbox(c, pid):
    """Regeln nachträglich auf Geräte im Posteingang anwenden, die noch keine Regel getroffen haben. -> Anzahl"""
    n = 0
    for r in c.execute("SELECT id, data FROM devices WHERE profile_id=? AND status='discovered'", (pid,)).fetchall():
        if (json.loads(r["data"] or "{}")).get("devrule"):
            continue
        n += 1 if apply(c, pid, r["id"]) else 0
    return n


def preview(c, pid, cond):
    """Welche Geräte im Posteingang würde die Bedingung treffen? -> Namen"""
    out = []
    for r in c.execute("SELECT id, name FROM devices WHERE profile_id=? AND status='discovered' ORDER BY name COLLATE NOCASE", (pid,)).fetchall():
        if matches(cond, _facts(c, r["id"])):
            out.append(r["name"])
    return out


def listing(c, pid):
    locs = {r["id"]: r["name"] for r in c.execute("SELECT id, name FROM locations WHERE profile_id=?", (pid,))}
    groups = {r["id"]: r["name"] for r in c.execute("SELECT id, name FROM topo_groups WHERE profile_id=?", (pid,))}
    out = []
    for r in c.execute("SELECT * FROM device_rules WHERE profile_id=? ORDER BY position, id", (pid,)):
        act = json.loads(r["act"] or "{}")
        out.append(dict(id=r["id"], name=r["name"], cond=json.loads(r["cond"] or "{}"), act=act, enabled=bool(r["enabled"]), position=r["position"],
                        hits=r["hits"], last_hit=r["last_hit"], location=locs.get(act.get("location_id")), group=groups.get(act.get("group_id"))))
    return out


def save(c, pid, body, rid=None):
    name, cond, act = clean(c, pid, body)
    name = name or _auto_name(cond)
    if rid:
        if not c.execute("UPDATE device_rules SET name=?, cond=?, act=?, enabled=? WHERE id=? AND profile_id=?",
                         (name, json.dumps(cond, ensure_ascii=False), json.dumps(act, ensure_ascii=False), 0 if body.get("enabled") is False else 1,
                          rid, pid)).rowcount:
            raise RuleError("Regel nicht gefunden")
        return rid
    pos = c.execute("SELECT COALESCE(MAX(position), 0) + 1 FROM device_rules WHERE profile_id=?", (pid,)).fetchone()[0]
    return c.execute("INSERT INTO device_rules(profile_id, name, position, cond, act, enabled, created) VALUES(?,?,?,?,?,1,?)",
                     (pid, name, pos, json.dumps(cond, ensure_ascii=False), json.dumps(act, ensure_ascii=False), now())).lastrowid


def move(c, pid, rid, direction):
    ids = [r["id"] for r in c.execute("SELECT id FROM device_rules WHERE profile_id=? ORDER BY position, id", (pid,))]
    if rid not in ids:
        raise RuleError("Regel nicht gefunden")
    i = ids.index(rid)
    j = max(0, min(len(ids) - 1, i + (-1 if direction == "up" else 1)))
    ids[i], ids[j] = ids[j], ids[i]
    for pos, x in enumerate(ids, 1):
        c.execute("UPDATE device_rules SET position=? WHERE id=?", (pos, x))


def _auto_name(cond):
    parts = [cond.get(k) for k in ("vendor", "hostname", "os", "type", "mac", "cidr") if cond.get(k)]
    return " · ".join(parts)[:80] or "Regel"


def export_rows(c):
    return dict(device_rules=[dict(r) for r in c.execute("SELECT * FROM device_rules")])


def import_rows(c, exp, pmap, lmap, gmap):
    for x in exp.get("device_rules", []):
        if x["profile_id"] not in pmap:
            continue
        act = json.loads(x["act"] or "{}")
        if act.get("location_id"):
            act["location_id"] = lmap.get(act["location_id"])
        if act.get("group_id"):
            act["group_id"] = gmap.get(act["group_id"])
        act = {k: v for k, v in act.items() if v not in (None, "")}
        c.execute("INSERT INTO device_rules(profile_id, name, position, cond, act, enabled, created, hits) VALUES(?,?,?,?,?,?,?,0)",
                  (pmap[x["profile_id"]], x["name"], x["position"], x["cond"], json.dumps(act, ensure_ascii=False), x["enabled"], x["created"]))
