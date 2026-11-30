"""Passive DHCP-Erkennung: liest DHCP-Anfragen im lokalen Netz mit (nur lesend, nichts wird gesendet).

- Raw-Socket (AF_PACKET) mit BPF-Filter „IPv4/UDP an Port 67“ im Hintergrunddienst; braucht CAP_NET_RAW (hat der
  Dienst ohnehin für Ping und Betriebssystem-Erkennung). Belegt keinen Port – ein DHCP-Server auf demselben Rechner
  (z. B. Pi-hole) wird nicht gestört. Mitgelesen werden Rundsendungen des eigenen Netzsegments (DISCOVER, REQUEST).
- Je Beobachtung: MAC, angefragte IP, Hostname, Optionsliste (55) und Herstellerkennung (60), Schätzung aus dhcpfp.
- Zuordnung zu Profilen: bekanntes Gerät (MAC) -> Daten am Gerät (data.dhcp), Hostname, „online“; unbekanntes Gerät mit
  IP in den Scan-Netzen eines Profils -> neues Gerät im Posteingang (Quelle „dhcp“, Ereignis „Neues Gerät“).
- Zustand des Lauschers in settings["dhcp_status"] (für die Oberfläche, die in einem anderen Prozess läuft).
"""
import ctypes
import ipaddress
import json
import socket
import struct
import threading
import time

from .db import db, get_setting, now, set_setting
from .scan import dhcpfp

ETH_P_IP = 0x0800
SO_ATTACH_FILTER = 26
DEDUP_S = 60
# BPF: ldh[12]=IPv4, ldb[23]=UDP, keine Fragmente, UDP-Zielport 67
BPF = [(0x28, 0, 0, 12), (0x15, 0, 8, 0x0800), (0x30, 0, 0, 23), (0x15, 0, 6, 17), (0x28, 0, 0, 20), (0x45, 4, 0, 0x1FFF),
       (0xB1, 0, 0, 14), (0x48, 0, 0, 16), (0x15, 0, 1, 67), (0x06, 0, 0, 0xFFFF), (0x06, 0, 0, 0)]

_thread, _stop, _recent = None, threading.Event(), {}
_stat = dict(running=False, error="", packets=0, since=None, last=None)


def enabled(c):
    return bool(get_setting(c, "dhcp_listen", True))


def status(c):
    s = get_setting(c, "dhcp_status", {}) or {}
    s["enabled"] = enabled(c)
    s["stale"] = bool(s.get("running") and time.time() - (s.get("ts") or 0) > 180)
    return s


def _save_status():
    with db() as c:
        set_setting(c, "dhcp_status", dict(_stat, ts=time.time()))


def _open():
    s = socket.socket(socket.AF_PACKET, socket.SOCK_RAW, socket.htons(ETH_P_IP))
    try:
        prog = b"".join(struct.pack("HBBI", *ins) for ins in BPF)
        buf = ctypes.create_string_buffer(prog)
        fprog = struct.pack("HL", len(BPF), ctypes.addressof(buf))
        s.setsockopt(socket.SOL_SOCKET, SO_ATTACH_FILTER, fprog)
        s._bpf = buf  # Puffer am Leben halten
    except OSError:
        pass  # ohne Filter: in Python aussortieren (parse_frame prüft Port 67)
    s.settimeout(1.0)
    return s


def _loop(log):
    try:
        s = _open()
    except PermissionError:
        _stat.update(running=False, error="Keine Berechtigung für Raw-Sockets (CAP_NET_RAW fehlt dem Hintergrunddienst)")
        _save_status()
        return
    except OSError as ex:
        _stat.update(running=False, error=f"Lauscher nicht gestartet: {ex}")
        _save_status()
        return
    _stat.update(running=True, error="", since=now())
    _save_status()
    log("Passive DHCP-Erkennung gestartet")
    last_save = time.time()
    try:
        while not _stop.is_set():
            try:
                frame = s.recv(4096)
            except socket.timeout:
                frame = None
            except OSError as ex:
                _stat.update(error=str(ex))
                time.sleep(2)
                continue
            if frame:
                obs = dhcpfp.parse_frame(frame)
                if obs:
                    _stat["packets"] += 1
                    _stat["last"] = now()
                    try:
                        handle(obs)
                    except Exception as ex:  # noqa: BLE001 – ein kaputtes Paket darf den Lauscher nicht beenden
                        log(f"DHCP-Erkennung: {type(ex).__name__}: {ex}")
            if time.time() - last_save > 60:
                last_save = time.time()
                _save_status()
    finally:
        s.close()
        _stat.update(running=False)
        _save_status()


def ensure(log=print):
    """Vom Hintergrunddienst regelmäßig aufgerufen: Lauscher je nach Einstellung starten oder anhalten."""
    global _thread
    with db() as c:
        on = enabled(c)
    alive = _thread is not None and _thread.is_alive()
    if on and not alive:
        _stop.clear()
        _thread = threading.Thread(target=_loop, args=(log,), daemon=True, name="dhcpwatch")
        _thread.start()
    elif not on and alive:
        _stop.set()


def _fb_key(c, pid):
    """Fingerbank-Schlüssel, wenn das Profil Fingerbank für die Erkennung eingeschaltet hat (wie beim Netzscan)."""
    from . import security
    from .scan import runner
    p = c.execute("SELECT * FROM profiles WHERE id=?", (pid,)).fetchone()
    k = get_setting(c, "fingerbank_key")
    return security.decrypt(k) if p and k and runner.settings(p).get("fingerbank") else None


def _profiles_for_ip(c, ip):
    """Profile, in deren Scan-Netzen die IP liegt."""
    from .scan import runner
    out = []
    try:
        a = ipaddress.ip_address(ip)
    except ValueError:
        return out
    for p in c.execute("SELECT * FROM profiles").fetchall():
        for t in runner.resolve_targets(c, p["id"], runner.settings(p)):
            try:
                if a in ipaddress.ip_network(t, strict=False):
                    out.append(p["id"])
                    break
            except ValueError:
                continue
    return out


def handle(obs, ts=None):
    """Eine Beobachtung verarbeiten (doppelte innerhalb DEDUP_S verwerfen). -> Liste (profil_id, device_id, neu)"""
    from . import addrconflict
    from .scan import ident, oui, runner
    ts = ts or time.time()
    key = (obs["mac"], obs["prl"], obs["vendor"], obs["hostname"], obs["ip"])
    if ts - _recent.get(key, 0) < DEDUP_S:
        return []
    _recent[key] = ts
    if len(_recent) > 5000:
        for k in [k for k, v in _recent.items() if ts - v > DEDUP_S]:
            _recent.pop(k, None)
    g = dhcpfp.guess(obs["prl"], obs["vendor"])
    fp = dict(prl=obs["prl"], vendor=obs["vendor"], hostname=obs["hostname"], ip=obs["ip"], msg=obs["msg"], options=obs["options"],
              os=(g or {}).get("os", ""), type=(g or {}).get("type"), confidence=(g or {}).get("confidence", 0), last=now())
    out = []
    with db() as c:
        known = {r["profile_id"]: r["device_id"] for r in c.execute(
            "SELECT d.profile_id, i.device_id FROM interfaces i JOIN devices d ON d.id=i.device_id WHERE i.mac=?", (obs["mac"],))}
        pids = set(known) | (set(_profiles_for_ip(c, obs["ip"])) if obs["ip"] else set())
        for pid in pids:
            c.execute("""INSERT INTO dhcp_seen(profile_id, mac, first_seen, last_seen, count, ip, hostname, vendor, prl, os, type, confidence, msg)
                         VALUES(?,?,?,?,1,?,?,?,?,?,?,?,?) ON CONFLICT(profile_id, mac) DO UPDATE SET last_seen=excluded.last_seen, count=count+1,
                         ip=CASE WHEN excluded.ip<>'' THEN excluded.ip ELSE dhcp_seen.ip END, hostname=COALESCE(NULLIF(excluded.hostname,''), dhcp_seen.hostname),
                         vendor=excluded.vendor, prl=excluded.prl, os=excluded.os, type=excluded.type, confidence=excluded.confidence, msg=excluded.msg""",
                      (pid, obs["mac"], ts, ts, obs["ip"], obs["hostname"], obs["vendor"], obs["prl"], fp["os"], fp["type"], fp["confidence"], obs["msg"]))
            did = known.get(pid)
            if did:
                d = c.execute("SELECT * FROM devices WHERE id=?", (did,)).fetchone()
                data = json.loads(d["data"] or "{}")
                old = data.get("dhcp") or {}
                data["dhcp"] = dict(fp, first=old.get("first") or fp["last"])
                sets = dict(data=json.dumps(data, ensure_ascii=False))
                if not d["hostname"] and ident.good_host(obs["hostname"]):
                    sets["hostname"] = ident.good_host(obs["hostname"])
                if d["status"] == "discovered" and d["type"] == "other" and fp["type"]:
                    sets["type"] = fp["type"]
                c.execute(f"UPDATE devices SET {', '.join(k + '=?' for k in sets)} WHERE id=?", (*sets.values(), did))
                if obs["msg"] in ("request", "inform") and obs["ip"]:
                    runner._set_online(c, did, 1, now(), "dhcp")
                    addrconflict.claim(c, pid, obs["ip"], obs["mac"], "dhcp", did)
                out.append((pid, did, False))
            elif obs["ip"] and obs["msg"] in ("request", "inform"):
                rules, index = ident.load_rules(c), ident.catalog_index(c)
                h = dict(ip=obs["ip"], mac=obs["mac"], vendor=oui.vendor(obs["mac"]), random=oui.is_random(obs["mac"]), hostname=obs["hostname"],
                         netbios="", mdns=None, ssdp=None, http=None, ports=[], services={}, os=fp["os"], dhcp=fp)
                h["ident"] = ident.identify(rules, index, h, fb_key=_fb_key(c, pid))
                runner.merge(c, pid, None, [h], source="dhcp", record=False)
                nd = c.execute("SELECT i.device_id FROM interfaces i JOIN devices d ON d.id=i.device_id WHERE d.profile_id=? AND i.mac=?",
                               (pid, obs["mac"])).fetchone()
                if nd:
                    d = c.execute("SELECT data FROM devices WHERE id=?", (nd["device_id"],)).fetchone()
                    data = json.loads(d["data"] or "{}")
                    data["dhcp"] = dict(fp, first=fp["last"])
                    c.execute("UPDATE devices SET data=? WHERE id=?", (json.dumps(data, ensure_ascii=False), nd["device_id"]))
                    out.append((pid, nd["device_id"], True))
    return out


def listing(c, pid, limit=100):
    rows = c.execute("""SELECT s.*, (SELECT d.id FROM interfaces i JOIN devices d ON d.id=i.device_id WHERE d.profile_id=s.profile_id AND i.mac=s.mac LIMIT 1) AS did
                        FROM dhcp_seen s WHERE s.profile_id=? ORDER BY s.last_seen DESC LIMIT ?""", (pid, limit)).fetchall()
    names = {r["id"]: (r["name"], r["status"]) for r in c.execute("SELECT id, name, status FROM devices WHERE profile_id=?", (pid,))}
    return [dict(mac=r["mac"], ip=r["ip"], hostname=r["hostname"], vendor=r["vendor"], prl=r["prl"], os=r["os"], type=r["type"],
                 confidence=r["confidence"], msg=r["msg"], count=r["count"], first_seen=r["first_seen"], last_seen=r["last_seen"],
                 device_id=r["did"], device=(names.get(r["did"]) or ("", ""))[0], device_status=(names.get(r["did"]) or ("", ""))[1]) for r in rows]


def prune(c, keep_days=90):
    return c.execute("DELETE FROM dhcp_seen WHERE last_seen<?", (time.time() - keep_days * 86400,)).rowcount
