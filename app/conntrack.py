"""Verbindungstabellen von Routern/Firewalls (MikroTik /ip firewall connection, OPNsense Firewall-States) zu Gegenstellen
im Internet zusammenfassen – dasselbe Format wie die Gegenstellen aus ntopng (Feld „remote“ im Ergebnis), für die Weltkarte.

Je Gegenstelle: Datenmenge (falls der Router sie zählt), Anzahl Verbindungen, Richtung (out = vom Heimnetz aufgebaut,
in = aus dem Internet herein, z. B. über eine Portfreigabe), beteiligte Geräte im Heimnetz und Ziel-Ports.
"""
import ipaddress
import time

MAX_REMOTE = 300
MAX_ROWS = 20000
EVERY_S = 300  # Verbindungstabelle höchstens alle 5 Minuten lesen
_LOCAL = [ipaddress.ip_network(n) for n in ("100.64.0.0/10",)]


def split_hostport(s):
    """'192.0.2.1:443' / '[2001:db8::1]:443' / '2001:db8::1' / '192.0.2.1' -> (Adresse, Port oder None)."""
    s = str(s or "").strip()
    if s.startswith("["):
        host, _, rest = s[1:].partition("]")
        port = rest[1:] if rest.startswith(":") else ""
        return host, int(port) if port.isdigit() else None
    if s.count(":") == 1:
        host, port = s.split(":")
        return host, int(port) if port.isdigit() else None
    if s.count(":") > 1:
        try:
            ipaddress.ip_address(s)
            return s, None
        except ValueError:
            host, _, port = s.rpartition(":")
            return host, int(port) if port.isdigit() else None
    return s, None


def is_local(ip):
    try:
        a = ipaddress.ip_address(ip)
    except ValueError:
        return True  # Unlesbares nie als Gegenstelle im Internet zählen
    if a.version == 6 and a.ipv4_mapped:
        a = a.ipv4_mapped
    return not a.is_global or a.is_multicast or any(a in n for n in _LOCAL if a.version == n.version)


def _int(v):
    try:
        return int(float(v))
    except (TypeError, ValueError):
        return 0


def aggregate(conns, wan_ips=()):
    """conns: [{src, dst, dport, proto, bytes, inner}] (inner = Ziel im Heimnetz nach Portweiterleitung) -> remote-Liste."""
    wan = set(wan_ips or ())
    agg = {}
    for c in conns[:MAX_ROWS]:
        src, dst = c.get("src"), c.get("dst")
        if not src or not dst:
            continue
        sl, dl = is_local(src) or src in wan, is_local(dst) or dst in wan
        if sl and not dl:
            remote, local, d = dst, src, "out"
        elif dl and not sl:
            remote, local, d = src, c.get("inner") or dst, "in"
        else:
            continue
        x = agg.get(remote)
        if x is None:
            x = agg[remote] = dict(ip=remote, name="", country="", bytes=0, conns=0, dirs=set(), locals=set(), ports=set())
        x["bytes"] += _int(c.get("bytes"))
        x["conns"] += 1
        x["dirs"].add(d)
        if local and local not in wan:
            x["locals"].add(local)
        if c.get("dport"):
            x["ports"].add(f"{c['dport']}/{(c.get('proto') or '').lower()}".rstrip("/"))
    out = []
    for x in sorted(agg.values(), key=lambda x: (-x["bytes"], -x["conns"]))[:MAX_REMOTE]:
        dirs = x.pop("dirs")
        out.append(dict(x, dir="both" if len(dirs) > 1 else dirs.pop(), locals=sorted(x["locals"])[:5], ports=sorted(x["ports"])[:5]))
    return out


def mikrotik(rows):
    """/ip firewall connection: src-address, dst-address (mit Port), reply-src-address (= Ziel nach dst-nat), orig-/repl-bytes."""
    out = []
    for r in rows or []:
        if not isinstance(r, dict):
            continue
        src, _ = split_hostport(r.get("src-address"))
        dst, dport = split_hostport(r.get("dst-address"))
        inner, _ = split_hostport(r.get("reply-src-address"))
        out.append(dict(src=src, dst=dst, dport=dport, proto=r.get("protocol") or "",
                        bytes=_int(r.get("orig-bytes")) + _int(r.get("repl-bytes")), inner=inner if inner != dst else ""))
    return out


def opnsense(rows):
    """Firewall-States (diagnostics/firewall/query_states). Jede Verbindung steht doppelt (LAN-seitig herein, WAN-seitig
    hinaus nach NAT) – gezählt wird nur die Richtung „in“ der jeweiligen Schnittstelle."""
    rows = [r for r in rows or [] if isinstance(r, dict)]
    if any(r.get("direction") for r in rows):
        rows = [r for r in rows if str(r.get("direction")).lower() == "in"]
    out = []
    for r in rows:
        out.append(dict(src=str(r.get("src_addr") or ""), dst=str(r.get("dst_addr") or ""), dport=_int(r.get("dst_port")) or None,
                        proto=r.get("proto") or "", bytes=_int(r.get("bytes")), inner=str(r.get("nat_addr") or "")))
    return out


def due(state, conf, now=None):
    return conf.get("conns") == "yes" and (now or time.time()) - state.get("conns_ts", 0) >= EVERY_S
