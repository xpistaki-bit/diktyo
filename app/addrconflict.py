"""Doppelte IP- und MAC-Adressen: live erkennen und melden.

Live (aus dem Netz): Jede Beobachtung „IP x gehört gerade MAC y“ aus Netzscan und Router-/Controller-Listen landet in
ip_claims (runner.merge). Ein Konflikt liegt vor, wenn sich die Zeiträume zweier Beobachtungen überschneiden (beide
gleichzeitig aktiv) und beide in den letzten WINDOW_S Sekunden gesehen wurden:
- live_ip:  eine IP, mehrere MACs (zwei Geräte mit derselben Adresse). MACs von Repeatern, Mesh-Knoten, Access Points,
            Powerline u. Ä. zählen nicht – sie antworten oft stellvertretend für Geräte dahinter (Proxy-ARP, MAC-NAT).
- live_mac: eine MAC mit mehreren IPv4-Adressen im selben Netz (z. B. geklonte VM) – nicht bei Routern, Servern,
            Hypervisoren und NAS (die haben oft absichtlich mehrere Adressen).
Ein DHCP-Wechsel (alte Adresse endet, neue beginnt) überschneidet sich nicht und ist kein Konflikt.

Aus der Dokumentation (ipam.conflicts): dup_ip / dup_mac – zwei Geräte in díktyo mit derselben Adresse.

process(): neue Konflikte als Ereignis „ip_conflict“ bzw. „mac_conflict“ melden (einmal; erneut erst, wenn der Konflikt
24 Stunden verschwunden war). Beim ersten Lauf gilt der Bestand als bekannt. Stand in profiles.settings["addrconf"].
"""
import ipaddress
import json
import time

WINDOW_S = 900
SLACK_S = 120
FORGET_S = 86400
KEEP_CLAIMS_S = 2 * 86400
PROXY_TYPES = {"repeater", "mesh", "ap", "powerline", "router", "modem", "firewall"}
MULTI_IP_TYPES = {"router", "modem", "firewall", "server", "hypervisor", "nas", "switch", "ap", "mesh"}


def claim(c, pid, ip, mac, source, device_id=None, ts=None):
    if not ip or not mac:
        return
    ts = ts or time.time()
    c.execute("""INSERT INTO ip_claims(profile_id, ip, mac, source, device_id, first_seen, last_seen) VALUES(?,?,?,?,?,?,?)
                 ON CONFLICT(profile_id, ip, mac) DO UPDATE SET last_seen=excluded.last_seen, source=excluded.source,
                 device_id=COALESCE(excluded.device_id, ip_claims.device_id),
                 first_seen=CASE WHEN ip_claims.last_seen < excluded.last_seen - ? THEN excluded.first_seen ELSE ip_claims.first_seen END""",
              (pid, ip, mac.upper(), source, device_id, ts, ts, WINDOW_S))


def prune(c):
    return c.execute("DELETE FROM ip_claims WHERE last_seen<?", (time.time() - KEEP_CLAIMS_S,)).rowcount


def _overlap(a, b):
    """Gleichzeitig aktiv? Mit SLACK_S Toleranz: Beobachtungen aus derselben Abfrage liegen Sekunden auseinander."""
    return a["first_seen"] - SLACK_S <= b["last_seen"] and b["first_seen"] - SLACK_S <= a["last_seen"]


def _devinfo(c, pid):
    by_mac = {}
    for r in c.execute("""SELECT i.mac, d.id, d.name, d.type FROM interfaces i JOIN devices d ON d.id=i.device_id
                          WHERE d.profile_id=? AND i.mac<>''""", (pid,)):
        by_mac[r["mac"].upper()] = dict(id=r["id"], name=r["name"], type=r["type"])
    return by_mac


def live(c, pid, now=None):
    now = now or time.time()
    rows = [dict(r) for r in c.execute("SELECT * FROM ip_claims WHERE profile_id=? AND last_seen>=?", (pid, now - WINDOW_S))]
    by_mac = _devinfo(c, pid)

    def who(r):
        d = by_mac.get(r["mac"]) or {}
        return dict(mac=r["mac"], device_id=d.get("id") or r["device_id"], device=d.get("name") or "", type=d.get("type") or "",
                    source=r["source"], last_seen=int(r["last_seen"]))
    out = []
    by_ip = {}
    for r in rows:
        by_ip.setdefault(r["ip"], []).append(r)
    for ip, lst in by_ip.items():
        lst = [r for r in lst if (by_mac.get(r["mac"]) or {}).get("type") not in PROXY_TYPES]
        pairs = [(a, b) for i, a in enumerate(lst) for b in lst[i + 1:] if a["mac"] != b["mac"] and _overlap(a, b)]
        if pairs:
            macs = sorted({r["mac"] for p in pairs for r in p})
            parties = [who(next(r for r in lst if r["mac"] == m)) for m in macs]
            out.append(dict(level="err", code="live_ip", ip=ip, macs=macs, parties=parties,
                            devices=sorted({p["device"] or p["mac"] for p in parties})))
    by_m = {}
    for r in rows:
        by_m.setdefault(r["mac"], []).append(r)
    for mac, lst in by_m.items():
        d = by_mac.get(mac) or {}
        if d.get("type") in MULTI_IP_TYPES or len(lst) < 2:
            continue
        v4 = []
        for r in lst:
            try:
                a = ipaddress.ip_address(r["ip"])
            except ValueError:
                continue
            if a.version == 4:
                v4.append((a, r))
        clash = sorted({str(ip) for i, (a, x) in enumerate(v4) for b, y in v4[i + 1:]
                        if a != b and ipaddress.ip_network(f"{a}/24", strict=False) == ipaddress.ip_network(f"{b}/24", strict=False)
                        and _overlap(x, y) for ip in (a, b)}, key=lambda s: ipaddress.ip_address(s))
        if clash:
            out.append(dict(level="warn", code="live_mac", mac=mac, ips=clash, device_id=d.get("id"), device=d.get("name") or "",
                            devices=[d.get("name") or mac]))
    return out


def _key(x):
    return f"{x['code']}:{x.get('ip', '')}:{x.get('mac', '')}"


def _who_text(x):
    if x["code"] == "live_ip":
        return " ↔ ".join(f"{p['device'] or '?'} ({p['mac']})" for p in x["parties"])
    if x["code"] == "live_mac":
        return f"{x.get('device') or '?'}: {', '.join(x['ips'])}"
    return ", ".join(x.get("devices") or [])


def current(c, pid):
    """Alle aktuellen, nicht quittierten Konflikte: live und aus der Dokumentation (nur doppelte IP/MAC).
    Quittieren geht wie bei den übrigen IPAM-Hinweisen im Reiter IPAM."""
    from . import ipam
    allc = [x for x in ipam.conflicts(c, pid) if x["code"] in ("live_ip", "live_mac", "dup_ip", "dup_mac")]
    # derselbe Konflikt live und in der Dokumentation (der Scan hat das zweite Gerät mit derselben IP angelegt): nur live zählt
    live_ips = {x["ip"] for x in allc if x["code"] == "live_ip"}
    live_macs = {x["mac"] for x in allc if x["code"] == "live_mac"}
    return [x for x in allc if not x["acked"] and not (x["code"] == "dup_ip" and x["ip"] in live_ips)
            and not (x["code"] == "dup_mac" and x["mac"] in live_macs)]


def process(c, pid, profile_name="", now=None):
    """Neue Konflikte melden. -> Anzahl gemeldeter Konflikte"""
    from .scan import runner
    now = now or time.time()
    r = c.execute("SELECT settings FROM profiles WHERE id=?", (pid,)).fetchone()
    s = json.loads(r["settings"] or "{}") if r else {}
    st = s.get("addrconf") or {}
    known = st.get("known") or {}
    first = not st.get("init")
    n = 0
    for x in current(c, pid):
        k = _key(x)
        # war schon als Live-Konflikt gemeldet (z. B. der Scan hat danach das zweite Gerät mit derselben IP angelegt)
        twin = f"live_ip:{x.get('ip', '')}:" if x["code"] == "dup_ip" else f"live_mac::{x.get('mac', '')}" if x["code"] == "dup_mac" else None
        if twin and known.get(twin, 0) >= now - FORGET_S:
            known[k] = now
            continue
        if not first and (k not in known or known[k] < now - FORGET_S):
            ip_kind = x["code"] in ("live_ip", "dup_ip")
            runner.event(c, pid, "ip_conflict" if ip_kind else "mac_conflict",
                         (x.get("parties") or [{}])[0].get("device_id") or x.get("device_id"),
                         name=profile_name, ip=x.get("ip", ""), mac=x.get("mac", ""), who=_who_text(x),
                         live=x["code"].startswith("live"), code=x["code"])
            n += 1
        known[k] = now
    st["known"] = {k: v for k, v in known.items() if v >= now - FORGET_S}
    st["init"] = True
    s["addrconf"] = st
    c.execute("UPDATE profiles SET settings=? WHERE id=?", (json.dumps(s, ensure_ascii=False), pid))
    return n
