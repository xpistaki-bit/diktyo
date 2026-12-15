"""Verbindungsqualität: Latenz, Jitter und Paketverlust zu festen Zielen als Dauermessung, dazu Traceroute auf Knopfdruck.

- Ziele je Profil (profiles.settings["netq"]): Standard sind das Gateway (Router aus den Integrationen bzw. die
  Standardroute des díktyo-Rechners), 1.1.1.1 (Cloudflare) und der DNS-Server des díktyo-Rechners.
- Je Runde (Intervall 60 s) COUNT Pings im Abstand von 0,2 s je Ziel, alle Ziele gleichzeitig; Mittelwert, Jitter (mdev)
  und Verlust landen als Messreihen „q:<Ziel>:rtt|jitter|loss“.
- Verschlechterung (BAD_RUNS Runden hintereinander Verlust ≥ LOSS_BAD % oder Antwortzeit über max(RTT_FLOOR, 3 × Median
  der letzten 24 h)): einmal Ereignis „net_quality“, Zustand in settings["netq_state"].
- Traceroute: tracepath (iputils, ohne Root), sonst traceroute, sonst Pings mit steigender TTL.
"""
import asyncio
import json
import os
import re
import shutil
import statistics
import subprocess
import time

from .db import db

COUNT = 10
INTERVALS = (30, 60, 300)
LOSS_BAD, RTT_FLOOR, BAD_RUNS = 10.0, 50.0, 3
MAX_TARGETS, MAX_HOPS = 8, 20
HOST_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9.\-:]{0,252}")
ENV = {**os.environ, "LC_ALL": "C", "LANG": "C"}


class NetqError(Exception):
    pass


def valid_host(h):
    h = str(h or "").strip()
    if not HOST_RE.fullmatch(h):
        raise NetqError("Ziel bitte als IP-Adresse oder Hostname angeben")
    return h


def _default_gateway():
    try:
        with open("/proc/net/route") as f:
            for line in f.readlines()[1:]:
                p = line.split()
                if p[1] == "00000000" and int(p[3], 16) & 2:
                    g = int(p[2], 16)
                    return ".".join(str(g >> (8 * i) & 255) for i in range(4))
    except (OSError, ValueError, IndexError):
        pass
    return None


def _dns_server():
    try:
        with open("/etc/resolv.conf") as f:
            for line in f:
                m = re.match(r"\s*nameserver\s+(\S+)", line)
                if m and not m.group(1).startswith(("127.", "::1")):
                    return m.group(1)
    except OSError:
        pass
    return None


def defaults(c, pid):
    out = []
    r = c.execute("""SELECT host FROM integrations WHERE profile_id=? AND enabled=1 AND driver IN ('fritzbox','opnsense','pfsense','mikrotik','asuswrt','openwrt','unifi','netgear','speedport','vodafone','tplink','edgeos','srm')
                     ORDER BY driver<>'fritzbox', id LIMIT 1""", (pid,)).fetchone()
    gw = (r["host"] if r else None) or _default_gateway()
    if gw:
        out.append(dict(label="Router", host=gw))
    out.append(dict(label="Cloudflare", host="1.1.1.1"))
    dns = _dns_server()
    if dns and dns not in {x["host"] for x in out}:
        out.append(dict(label="DNS", host=dns))
    return out


def settings(c, pid):
    r = c.execute("SELECT settings FROM profiles WHERE id=?", (pid,)).fetchone()
    s = (json.loads(r["settings"] or "{}") if r else {}).get("netq") or {}
    iv = s.get("interval_s", 60)
    return dict(enabled=s.get("enabled", True), interval_s=iv if iv in INTERVALS else 60,
                targets=s.get("targets") or defaults(c, pid), custom=bool(s.get("targets")))


def save(c, pid, body):
    r = c.execute("SELECT settings FROM profiles WHERE id=?", (pid,)).fetchone()
    st = json.loads(r["settings"] or "{}")
    s = dict(st.get("netq") or {})
    if "enabled" in body:
        s["enabled"] = bool(body["enabled"])
    if body.get("interval_s") in INTERVALS:
        s["interval_s"] = body["interval_s"]
    if "targets" in body:
        tg = []
        for x in (body["targets"] or [])[:MAX_TARGETS]:
            h = valid_host(x.get("host"))
            if h not in {y["host"] for y in tg}:
                tg.append(dict(label=str(x.get("label") or h).strip()[:40], host=h))
        s["targets"] = tg or None  # leer = Standardziele
    st["netq"] = s
    c.execute("UPDATE profiles SET settings=? WHERE id=?", (json.dumps(st, ensure_ascii=False), pid))
    return settings(c, pid)


# ------------------------------------------------------------ Messung
def parse_ping(out):
    """Ausgabe von „ping -q“. -> dict(sent, received, loss, rtt, jitter, min, max)"""
    m = re.search(r"(\d+) packets transmitted, (\d+) (?:packets )?received", out)
    sent, recv = (int(m.group(1)), int(m.group(2))) if m else (0, 0)
    loss = round(100 * (sent - recv) / sent, 1) if sent else 100.0
    r = re.search(r"= ([\d.]+)/([\d.]+)/([\d.]+)/([\d.]+) ms", out)
    return dict(sent=sent, received=recv, loss=loss, rtt=float(r.group(2)) if r else None, jitter=float(r.group(4)) if r else None,
                min=float(r.group(1)) if r else None, max=float(r.group(3)) if r else None)


async def measure(host, count=COUNT):
    try:
        p = await asyncio.create_subprocess_exec("ping", "-n", "-q", "-c", str(count), "-i", "0.2", "-W", "1", host,
                                                 stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env=ENV)
        out, _ = await asyncio.wait_for(p.communicate(), count * 0.2 + 8)
    except (FileNotFoundError, PermissionError, asyncio.TimeoutError):
        return dict(sent=0, received=0, loss=100.0, rtt=None, jitter=None, min=None, max=None, error="ping nicht verfügbar")
    res = parse_ping(out.decode(errors="replace"))
    if not res["sent"]:
        res["error"] = (out.decode(errors="replace").strip().splitlines() or ["keine Antwort"])[-1][:120]
    return res


def _key(host, what):
    return f"q:{host}:{what}"


def run(pid, log=print):
    """Eine Messrunde für ein Profil. -> {host: Ergebnis}"""
    from . import metrics
    with db() as c:
        s = settings(c, pid)
    if not s["enabled"] or not s["targets"]:
        return {}

    async def go():
        return await asyncio.gather(*(measure(t["host"]) for t in s["targets"]))
    res = dict(zip([t["host"] for t in s["targets"]], asyncio.run(go())))
    ts = time.time()
    with db() as c:
        for host, r in res.items():
            metrics.put(c, pid, {_key(host, "loss"): r["loss"]}, ts=ts, unit="%")
            if r["rtt"] is not None:
                metrics.put(c, pid, {_key(host, "rtt"): r["rtt"], _key(host, "jitter"): r["jitter"]}, ts=ts, unit="ms")
        _assess(c, pid, s, res)
    return res


def _median_rtt(c, pid, host):
    r = c.execute("SELECT id FROM series WHERE profile_id=? AND key=?", (pid, _key(host, "rtt"))).fetchone()
    if not r:
        return None
    vals = [x["value"] for x in c.execute("SELECT value FROM metrics WHERE series_id=? AND ts>=?", (r["id"], time.time() - 86400))]
    return statistics.median(vals) if len(vals) >= 10 else None


def _assess(c, pid, s, res):
    from .scan import runner
    p = c.execute("SELECT name, settings FROM profiles WHERE id=?", (pid,)).fetchone()
    st = json.loads(p["settings"] or "{}")
    state = st.get("netq_state") or {}
    labels = {t["host"]: t["label"] for t in s["targets"]}
    for host, r in res.items():
        x = state.get(host) or dict(bad=0, good=0, alerted=False)
        med = _median_rtt(c, pid, host)
        limit = max(RTT_FLOOR, 3 * med) if med else None
        bad = r["loss"] >= LOSS_BAD or (limit is not None and r["rtt"] is not None and r["rtt"] > limit)
        x["bad"], x["good"] = (x["bad"] + 1, 0) if bad else (0, x["good"] + 1)
        if x["bad"] >= BAD_RUNS and not x["alerted"]:
            runner.event(c, pid, "net_quality", None, name=p["name"], target=f"{labels.get(host, host)} ({host})", loss=f"{r['loss']:g}",
                         rtt=f"{r['rtt']:.0f}" if r["rtt"] is not None else "–", host=host)
            x["alerted"] = True
        if x["good"] >= BAD_RUNS:
            x["alerted"] = False
        x.update(loss=r["loss"], rtt=r["rtt"], degraded=x["alerted"])
        state[host] = x
    st["netq_state"] = {h: v for h, v in state.items() if h in labels}
    c.execute("UPDATE profiles SET settings=? WHERE id=?", (json.dumps(st, ensure_ascii=False), pid))


def overview(c, pid, hours=24):
    """Ziele mit letztem Wert und Kennzahlen des Zeitraums; Verlauf für die Diagramme."""
    from . import metrics
    s = settings(c, pid)
    st = json.loads(c.execute("SELECT settings FROM profiles WHERE id=?", (pid,)).fetchone()["settings"] or "{}").get("netq_state") or {}
    out = []
    since = time.time() - hours * 3600
    for t in s["targets"]:
        row = dict(t, degraded=bool((st.get(t["host"]) or {}).get("alerted")))
        for what in ("rtt", "jitter", "loss"):
            r = c.execute("SELECT id FROM series WHERE profile_id=? AND key=?", (pid, _key(t["host"], what))).fetchone()
            vals = [(x["ts"], x["value"]) for x in c.execute("SELECT ts, value FROM metrics WHERE series_id=? AND ts>=? ORDER BY ts", (r["id"], since))] if r else []
            row[what] = round(vals[-1][1], 1) if vals else None
            if vals:
                v = sorted(x[1] for x in vals)
                row[f"{what}_avg"] = round(sum(v) / len(v), 1)
                row[f"{what}_max"] = round(v[-1], 1)
                if what == "rtt":
                    row["rtt_p95"] = round(v[min(len(v) - 1, int(len(v) * 0.95))], 1)
            row["last_ts"] = max(row.get("last_ts") or 0, vals[-1][0]) if vals else row.get("last_ts")
        out.append(row)
    keys = [_key(t["host"], w) for t in s["targets"] for w in ("rtt", "loss")]
    return dict(settings=s, targets=out, chart=metrics.query(c, pid, keys, since_s=hours * 3600, points=288))


def problems(c, pid):
    """Für die Übersicht: Ziele mit gemeldeter Verschlechterung."""
    s = settings(c, pid)
    st = json.loads(c.execute("SELECT settings FROM profiles WHERE id=?", (pid,)).fetchone()["settings"] or "{}").get("netq_state") or {}
    return [dict(label=t["label"], host=t["host"], loss=(st.get(t["host"]) or {}).get("loss"), rtt=(st.get(t["host"]) or {}).get("rtt"))
            for t in s["targets"] if (st.get(t["host"]) or {}).get("alerted")]


# ------------------------------------------------------------ Traceroute
def parse_tracepath(out):
    hops = {}
    for line in out.splitlines():
        m = re.match(r"\s*(\d+)\??:\s+(\S+)\s*(?:([\d.]+)ms)?", line)
        if not m or m.group(2) in ("[LOCALHOST]",):
            continue
        n = int(m.group(1))
        ip = None if m.group(2) == "no" else m.group(2)
        ms = float(m.group(3)) if m.group(3) else None
        h = hops.setdefault(n, dict(hop=n, ip=None, ms=None))
        if ip and not h["ip"]:
            h["ip"] = ip
        if ms is not None and (h["ms"] is None or ms < h["ms"]):
            h["ms"] = ms
    return [hops[k] for k in sorted(hops)]


def parse_traceroute(out):
    hops = []
    for line in out.splitlines()[1:]:
        m = re.match(r"\s*(\d+)\s+(.*)", line)
        if not m:
            continue
        rest = m.group(2)
        ip = re.search(r"(\d{1,3}(?:\.\d{1,3}){3}|[0-9a-f:]+:[0-9a-f:]+)", rest)
        ms = re.search(r"([\d.]+)\s*ms", rest)
        hops.append(dict(hop=int(m.group(1)), ip=ip.group(1) if ip else None, ms=float(ms.group(1)) if ms else None))
    return hops


async def _ttl_hop(host, ttl):
    t0 = time.perf_counter()
    p = await asyncio.create_subprocess_exec("ping", "-n", "-c", "1", "-t", str(ttl), "-W", "2", host,
                                             stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env=ENV)
    out, _ = await p.communicate()
    ms = round((time.perf_counter() - t0) * 1000, 1)
    s = out.decode(errors="replace")
    m = re.search(r"From (\S+?):? .*(?:exceeded|Time to live)", s, re.I)
    if m:
        return dict(hop=ttl, ip=m.group(1), ms=ms, approx=True)
    m = re.search(r"bytes from (\S+?):.*time=([\d.]+)", s)
    if m:
        return dict(hop=ttl, ip=m.group(1), ms=float(m.group(2)), reached=True)
    return dict(hop=ttl, ip=None, ms=None)


def traceroute(host, max_hops=MAX_HOPS):
    """-> dict(host, tool, hops=[{hop, ip, ms, device?}])"""
    host = valid_host(host)
    if shutil.which("tracepath"):
        try:
            p = subprocess.run(["tracepath", "-n", "-m", str(max_hops), host], capture_output=True, text=True, timeout=60, env=ENV)
            hops = parse_tracepath(p.stdout)
            if hops:
                return dict(host=host, tool="tracepath", hops=hops)
        except subprocess.TimeoutExpired:
            pass
    if shutil.which("traceroute"):
        try:
            p = subprocess.run(["traceroute", "-n", "-q", "1", "-w", "2", "-m", str(max_hops), host], capture_output=True, text=True,
                               timeout=60, env=ENV)
            hops = parse_traceroute(p.stdout)
            if hops:
                return dict(host=host, tool="traceroute", hops=hops)
        except subprocess.TimeoutExpired:
            pass

    async def go():
        return await asyncio.gather(*(_ttl_hop(host, t) for t in range(1, max_hops + 1)))
    hops = []
    for h in asyncio.run(go()):
        hops.append(h)
        if h.get("reached"):
            break
    while hops and not hops[-1]["ip"]:
        hops.pop()
    if not hops:
        raise NetqError(f"Keine Antwort auf dem Weg zu {host}")
    return dict(host=host, tool="ping", hops=hops)


def name_hops(c, pid, res):
    """Bekannte Geräte des Profils an den Stationen benennen."""
    ips = {r["address"]: r["name"] for r in c.execute("""SELECT a.address, d.name FROM ip_addresses a JOIN devices d ON d.id=a.device_id
                                                         WHERE d.profile_id=?""", (pid,))}
    for h in res["hops"]:
        if h.get("ip") in ips:
            h["device"] = ips[h["ip"]]
    return res
