"""Sicherheits-Check: Befunde aus dem, was díktyo ohnehin weiß, mit Punktzahl (0–100), quittierbar, mit Verlauf.

Prüfungen (jede liefert Befunde oder „nicht prüfbar“ mit Grund – dann gibt es dafür keinen Abzug):
- forwards  aus dem Internet erreichbare riskante Dienste (Portfreigaben), UPnP
- services  riskante offene Dienste im Heimnetz (Telnet, FTP, SMB auf IoT, Docker-API, Datenbanken …) aus Netzscan/Dienste-Scan
- firmware  Firmware-Updates, die Integrationen melden
- vlan      IoT-Geräte und Kameras im selben Netz wie PCs, NAS und Server
- guest     Gastnetz mit Zugriff aufs Heimnetz (ASUS „Zugriff auf Intranet“)
- unknown   Geräte ohne Gerätetyp, lange unbearbeitete Geräte im Posteingang
- accounts  Mitglieder mit Schreibrechten ohne zweiten Faktor, offene Selbstregistrierung

Punktzahl: 100 minus Abzüge je Befund (hoch 15, mittel 7, niedrig 3), je Prüfung höchstens 30. Quittierte Befunde
(„bewusst so“) zählen nicht. Gespeichert in profiles.settings["security"] = {ack: {key: {ts, note, by}}, seen: [key …]};
die Punktzahl je Tag in security_scores (Verlauf über Monate, unabhängig von der Aufbewahrung der Messwerte).
díktyo ändert nichts an den Geräten.
"""
import datetime as dt
import ipaddress
import json
import re
import time

from .catalog import TYPE_EN, TYPES
from .db import get_setting

WEIGHT = {"high": 15, "medium": 7, "low": 3}
CAP = 30
CHECKS = ("forwards", "services", "firmware", "vlan", "guest", "unknown", "accounts")
CHECK_NAMES = {
    "forwards": ("Aus dem Internet erreichbar", "Reachable from the internet"),
    "services": ("Riskante Dienste im Heimnetz", "Risky services in the home network"),
    "firmware": ("Firmware", "Firmware"),
    "vlan": ("Netztrennung (IoT und Kameras)", "Network separation (IoT and cameras)"),
    "guest": ("Gastnetz", "Guest network"),
    "unknown": ("Unbekannte Geräte", "Unknown devices"),
    "accounts": ("Zugänge zu díktyo", "Access to díktyo"),
}
IOT_TYPES = {"iot", "camera", "plug", "light", "thermostat", "sensor", "esp", "hub", "vacuum", "doorbell", "speaker", "tv", "appliance",
             "wallbox", "energy", "printer3d"}
TRUSTED_TYPES = {"computer", "laptop", "nas", "server", "hypervisor", "vm", "phone", "tablet"}
ROLE_RX = [("guest", re.compile(r"gast|guest|besuch|visitor", re.I)),
           ("iot", re.compile(r"iot|smart|home.?auto|haus.?tech|gerät|device|cam|kamera|camera|video|cctv|nvr|überwach", re.I))]
# riskante offene Ports im Heimnetz: Port -> (Name, Stufe, nur bei diesen Gerätetypen (None = immer))
LAN_RISKY = {
    23: ("Telnet", "high", None), 2375: (("Docker-API ohne TLS", "Docker API without TLS"), "high", None),
    21: ("FTP", "medium", None), 6379: ("Redis", "medium", None), 27017: ("MongoDB", "medium", None), 9200: ("Elasticsearch", "medium", None),
    5984: ("CouchDB", "medium", None), 11211: ("Memcached", "medium", None),
    445: ("SMB", "medium", IOT_TYPES | {"printer", "other"}), 139: ("NetBIOS/SMB", "medium", IOT_TYPES | {"printer", "other"}),
    3389: ("RDP", "low", None), 5900: ("VNC", "low", None),
}
# riskant, wenn aus dem Internet erreichbar (wie im Reiter Portfreigaben)
WAN_RISKY = {21: "FTP", 22: "SSH", 23: "Telnet", 25: "SMTP", 135: "RPC", 139: "NetBIOS", 445: "SMB", 1433: "MSSQL", 1883: "MQTT", 2375: "Docker",
             3306: "MySQL", 3389: "RDP", 5432: "PostgreSQL", 5900: "VNC", 6379: "Redis", 8006: "Proxmox", 8123: "Home Assistant", 9100: "Drucker",
             27017: "MongoDB"}
INBOX_DAYS = 7


def _f(key, check, sev, de, en, why_de, why_en, devices=None):
    return dict(key=key, check=check, sev=sev, title=dict(de=de, en=en), text=dict(de=why_de, en=why_en), devices=devices or [])


def _n(n, one_de, many_de, one_en, many_en):
    """Einzahl/Mehrzahl: -> (de, en) mit Zahl."""
    return (f"{n} {one_de if n == 1 else many_de}", f"{n} {one_en if n == 1 else many_en}")


def _dev(d):
    return dict(id=d["id"], name=d["name"], ip=d.get("ip") or "")


def wan_risky(ext):
    out = []
    for part in str(ext or "").split(","):
        a, _, b = part.partition("-")
        try:
            lo, hi = int(a), int(b or a)
        except ValueError:
            continue
        out += [(p, n) for p, n in WAN_RISKY.items() if lo <= p <= hi]
    return out


def _devices(c, pid):
    rows = c.execute("""SELECT d.id, d.name, d.type, d.status, d.data, d.created,
                               (SELECT a.address FROM ip_addresses a WHERE a.device_id=d.id ORDER BY a.id LIMIT 1) AS ip
                        FROM devices d WHERE d.profile_id=? AND d.status<>'ignored'""", (pid,)).fetchall()
    out = []
    for r in rows:
        d = dict(r)
        d["data"] = json.loads(r["data"] or "{}")
        out.append(d)
    return out


# ------------------------------------------------------------ Prüfungen
def check_forwards(c, pid, devs):
    from . import portforwards
    st = portforwards.state(c, pid)
    if not st["sources"]:
        return [], ("Keine Router-Integration liefert Portfreigaben", "No router integration provides port forwards")
    out = []
    for x in st["items"]:
        if not x["enabled"]:
            continue
        target = (x.get("device") or {}).get("name") or x["ip"]
        devs_ = [dict(id=x["device"]["id"], name=x["device"]["name"], ip=x["ip"])] if x.get("device") else []
        for port, name in wan_risky(x["ext"]):
            out.append(_f(f"forwards:{x['key']}:{port}", "forwards", "high",
                          f"{name} (Port {port}) aus dem Internet erreichbar → {target}", f"{name} (port {port}) reachable from the internet → {target}",
                          f"Die Freigabe „{x['desc'] or x['proto']}“ ({x['source']}) leitet Port {x['ext']} an {target} weiter. Solche Dienste werden ständig "
                          "automatisch angegriffen. Besser über VPN (z. B. WireGuard) zugreifen und die Freigabe entfernen – wenn sie bewusst so bleibt, quittieren.",
                          f"The forward “{x['desc'] or x['proto']}” ({x['source']}) passes port {x['ext']} to {target}. Such services are attacked "
                          "automatically all the time. Prefer a VPN (e.g. WireGuard) and remove the forward – acknowledge it if it is intentional.", devs_))
    upnp = [x for x in st["items"] if x["kind"] == "upnp" and x["enabled"]]
    if upnp:
        n_de, n_en = _n(len(upnp), "Freigabe", "Freigaben", "forward", "forwards")
        out.append(_f("forwards:upnp", "forwards", "low", f"UPnP öffnet Ports automatisch ({n_de})", f"UPnP opens ports automatically ({n_en})",
                      "Geräte im Heimnetz haben sich selbst Portfreigaben angelegt. Das ist bequem (Spielkonsolen, Torrent), aber auch Schadsoftware "
                      "kann so Ports öffnen. Wenn nicht gebraucht, UPnP am Router abschalten.",
                      "Devices in the home network created port forwards themselves. Convenient (game consoles, torrent), but malware can open "
                      "ports this way too. Turn UPnP off on the router if not needed.",
                      [dict(id=x["device"]["id"], name=x["device"]["name"], ip=x["ip"]) for x in upnp if x.get("device")]))
    return out, None


def check_services(c, pid, devs):
    out, scanned = [], 0
    for d in devs:
        data = d["data"]
        ports = set((data.get("seen") or {}).get("ports") or []) | set((data.get("services_scan") or {}).get("ports") or [])
        if (data.get("seen") or {}).get("ports") is not None or data.get("services_scan"):
            scanned += 1
        for port in sorted(ports):
            if port not in LAN_RISKY:
                continue
            name, sev, types = LAN_RISKY[port]
            name_de, name_en = name if isinstance(name, tuple) else (name, name)
            if types is not None and d["type"] not in types:
                continue
            reason = {
                23: ("Telnet überträgt alles unverschlüsselt, oft mit Standardpasswort – abschalten, SSH oder die Weboberfläche nutzen.",
                     "Telnet sends everything unencrypted, often with a default password – turn it off, use SSH or the web interface."),
                2375: ("Wer diesen Port erreicht, kann ohne Passwort Container starten und damit den ganzen Rechner übernehmen.",
                       "Anyone reaching this port can start containers without a password and take over the whole machine."),
                21: ("FTP überträgt Passwort und Dateien unverschlüsselt – SFTP oder SMB nutzen.",
                     "FTP sends password and files unencrypted – use SFTP or SMB instead."),
            }.get(port, (f"{name_de} auf einem Gerät vom Typ „{TYPES.get(d['type'], d['type'])}“ ist ungewöhnlich bzw. oft ohne Passwort erreichbar – prüfen, ob der Dienst gebraucht wird.",
                         f"{name_en} on a device of type “{TYPE_EN.get(d['type'], d['type'])}” is unusual or often reachable without a password – check whether it is needed."))
            out.append(_f(f"services:{d['id']}:{port}", "services", sev, f"{name_de} (Port {port}) offen auf {d['name']}",
                          f"{name_en} (port {port}) open on {d['name']}", reason[0], reason[1], [_dev(d)]))
    if not scanned:
        return [], ("Noch kein Netzscan mit Portprüfung", "No network scan with port check yet")
    return out, None


def check_firmware(c, pid, devs):
    have = [d for d in devs if d["status"] == "confirmed" and d["data"].get("firmware")]
    if not have:
        return [], ("Keine Integration meldet Firmware-Stände", "No integration reports firmware versions")
    out = []
    for d in have:
        fw = d["data"]["firmware"]
        if fw.get("update"):
            v = f" ({fw.get('installed')} → {fw.get('latest')})" if fw.get("installed") and fw.get("latest") else ""
            out.append(_f(f"firmware:{d['id']}", "firmware", "medium", f"Firmware-Update für {d['name']}{v}", f"Firmware update for {d['name']}{v}",
                          "Updates schließen oft Sicherheitslücken. Am Gerät bzw. in seiner App installieren.",
                          "Updates often close security holes. Install it on the device or in its app.", [_dev(d)]))
    return out, None


def _role(*names):
    txt = " ".join(n or "" for n in names)
    for role, rx in ROLE_RX:
        if rx.search(txt):
            return role
    return ""


def check_vlan(c, pid, devs):
    from . import ipam
    rows, nets = ipam._subnets(c, pid)
    role = {r["id"]: _role(r["name"], r["vlan_name"], r["description"]) for r in rows}
    label = {r["id"]: r["cidr"] + (f" ({r['name']})" if r["name"] else "") for r in rows}
    groups = {}
    for d in devs:
        if d["status"] != "confirmed" or not d.get("ip"):
            continue
        try:
            ip = ipaddress.ip_address(d["ip"])
        except ValueError:
            continue
        sid = ipam.subnet_of(nets, ip)
        if sid is None:  # ohne angelegtes Subnetz: /24 als Netz annehmen
            net = ipaddress.ip_network(f"{ip}/24", strict=False) if ip.version == 4 else ipaddress.ip_network(f"{ip}/64", strict=False)
            sid, label[f"n{net}"] = f"n{net}", str(net)
        groups.setdefault(sid, []).append(d)
    iot_all = [d for g in groups.values() for d in g if d["type"] in IOT_TYPES]
    if not iot_all:
        return [], None
    has_iot_net = any(r == "iot" for r in role.values())
    out = []
    for sid, g in groups.items():
        if role.get(sid) in ("iot", "guest"):
            continue
        iot = [d for d in g if d["type"] in IOT_TYPES]
        trusted = [d for d in g if d["type"] in TRUSTED_TYPES]
        if not iot or not trusted:
            continue
        cams = [d for d in iot if d["type"] in ("camera", "doorbell")]
        names = ", ".join(d["name"] for d in iot[:6]) + (" …" if len(iot) > 6 else "")
        tn = ", ".join(d["name"] for d in trusted[:4]) + (" …" if len(trusted) > 4 else ".")
        hint_de = ("Es gibt schon ein IoT-Netz – diese Geräte dorthin umziehen." if has_iot_net else
                   "Ein eigenes VLAN bzw. WLAN für IoT und Kameras anlegen (z. B. „IoT“) und den Zugriff ins Heimnetz am Router sperren; "
                   "díktyo erkennt es am Namen des Subnetzes oder VLANs.")
        hint_en = ("There already is an IoT network – move these devices there." if has_iot_net else
                   "Create a separate VLAN or Wi-Fi for IoT and cameras (e.g. “IoT”) and block access to the home network on the router; "
                   "díktyo recognises it by the name of the subnet or VLAN.")
        n_de, n_en = _n(len(iot), "IoT-Gerät", "IoT-Geräte", "IoT device", "IoT devices")
        out.append(_f(f"vlan:{sid}", "vlan", "high" if cams else "medium",
                      f"{n_de}{' und Kameras' if cams else ''} im selben Netz wie PCs und NAS ({label.get(sid, sid)})",
                      f"{n_en}{' and cameras' if cams else ''} in the same network as PCs and NAS ({label.get(sid, sid)})",
                      f"{names} teilen sich das Netz mit {tn} IoT-Geräte bekommen selten Updates; wird eines übernommen, erreicht der Angreifer "
                      f"von dort alle anderen Geräte. {hint_de}",
                      f"{names} share the network with {tn} IoT devices rarely get updates; if one is taken over, the attacker reaches all "
                      f"other devices from there. {hint_en}", [_dev(d) for d in iot]))
    return out, None


def check_guest(c, pid, devs):
    out, known = [], False
    for r in c.execute("SELECT name, driver, state FROM integrations WHERE profile_id=? AND enabled=1", (pid,)):
        res = (json.loads(r["state"] or "{}").get("result") or {})
        if r["driver"] == "fritzbox":
            known = True  # Gastzugang der FRITZ!Box ist immer vom Heimnetz getrennt
        if r["driver"] == "asuswrt" and res.get("guest") is not None:
            for g in res.get("guest") or []:
                if g.get("lanaccess") is None:
                    continue
                known = True
                if g.get("enabled") and g.get("lanaccess"):
                    out.append(_f(f"guest:{r['name']}:{g.get('unit')}.{g.get('idx')}", "guest", "high",
                                  f"Gastnetz „{g.get('ssid')}“ darf ins Heimnetz ({r['name']})", f"Guest network “{g.get('ssid')}” may access the home network ({r['name']})",
                                  "Bei diesem Gastnetz ist „Zugriff auf Intranet“ eingeschaltet – Gäste erreichen damit NAS, Drucker und PCs. "
                                  "Am ASUS-Router unter Gastnetzwerk ausschalten.",
                                  "“Access Intranet” is on for this guest network – guests can reach NAS, printers and PCs. Turn it off on the "
                                  "ASUS router under Guest Network."))
    if not known:
        return [], ("Gastnetz-Einstellungen liest díktyo bisher nur bei ASUS (der FRITZ!Box-Gastzugang ist immer getrennt)",
                    "díktyo currently reads guest network settings only from ASUS (the FRITZ!Box guest access is always separated)")
    return out, None


def check_unknown(c, pid, devs):
    out = []
    untyped = [d for d in devs if d["status"] == "confirmed" and d["type"] in ("other", "", None)]
    if untyped:
        n_de, n_en = _n(len(untyped), "Gerät", "Geräte", "device", "devices")
        out.append(_f("unknown:untyped", "unknown", "low", f"{n_de} ohne Gerätetyp", f"{n_en} without a device type",
                      "Ohne Typ kann díktyo nicht prüfen, ob ein Gerät ins richtige Netz gehört. Im Gerätedialog den Typ setzen.",
                      "Without a type díktyo cannot check whether a device is in the right network. Set the type in the device dialog.",
                      [_dev(d) for d in untyped]))
    cut = (dt.datetime.now().astimezone() - dt.timedelta(days=INBOX_DAYS)).isoformat(timespec="seconds")
    old = [d for d in devs if d["status"] == "discovered" and (d["created"] or "") < cut]
    if old:
        n_de, n_en = _n(len(old), "unbekanntes Gerät", "unbekannte Geräte", "unknown device", "unknown devices")
        out.append(_f("unknown:inbox", "unknown", "low", f"{n_de} seit über {INBOX_DAYS} Tagen im Posteingang",
                      f"{n_en} in the inbox for more than {INBOX_DAYS} days",
                      "Unbekannte Geräte im Netz sollte man kennen: im Posteingang übernehmen, zuordnen oder ignorieren – oder, wenn sie niemand kennt, "
                      "am Router sperren.",
                      "You should know every device in your network: confirm, assign or ignore them in the inbox – or block them on the router "
                      "if nobody knows them.", [_dev(d) for d in old]))
    return out, None


def check_accounts(c, pid, devs):
    out = []
    rows = c.execute("""SELECT u.email, u.totp_secret, m.role FROM profile_members m JOIN users u ON u.id=m.user_id
                        WHERE m.profile_id=? AND m.role IN ('owner', 'edit')""", (pid,)).fetchall()
    no2fa = [r["email"] for r in rows if not r["totp_secret"]]
    if no2fa:
        n_de, n_en = _n(len(no2fa), "Konto", "Konten", "account", "accounts")
        out.append(_f("accounts:2fa", "accounts", "low", f"{n_de} mit Schreibrechten ohne zweiten Faktor", f"{n_en} with write access without second factor",
                      f"díktyo speichert Zugangsdaten für Router und Switches und kann Ports schalten. Betroffen: {', '.join(no2fa)}. "
                      "Unter Mein Konto → Zweiter Faktor einrichten.",
                      f"díktyo stores credentials for routers and switches and can switch ports. Affected: {', '.join(no2fa)}. "
                      "Set it up under My account → Second factor."))
    if get_setting(c, "registration_open", False):
        out.append(_f("accounts:registration", "accounts", "medium", "Selbstregistrierung ist offen", "Self-registration is open",
                      "Jeder, der díktyo erreicht, kann sich ein Konto anlegen. Unter Einstellungen → Konten ausschalten, wenn nicht gebraucht.",
                      "Anyone who can reach díktyo can create an account. Turn it off under Settings → Accounts if not needed."))
    return out, None


RUN = {"forwards": check_forwards, "services": check_services, "firmware": check_firmware, "vlan": check_vlan, "guest": check_guest,
       "unknown": check_unknown, "accounts": check_accounts}


# ------------------------------------------------------------ Punktzahl, Quittieren, Verlauf
def _load(c, pid):
    r = c.execute("SELECT settings FROM profiles WHERE id=?", (pid,)).fetchone()
    s = json.loads(r["settings"] or "{}") if r else {}
    sec = s.get("security") or {}
    sec.setdefault("ack", {})
    sec.setdefault("seen", [])
    return s, sec


def _save(c, pid, s, sec):
    s["security"] = sec
    c.execute("UPDATE profiles SET settings=? WHERE id=?", (json.dumps(s, ensure_ascii=False), pid))


def grade(score):
    return ("sehr gut", "very good") if score >= 90 else ("gut", "good") if score >= 75 else ("mittel", "fair") if score >= 50 else ("schwach", "poor")


def evaluate(c, pid):
    """-> dict(score, grade, counts, checks=[{id, name, status, deduction, reason}], findings=[…], accepted=[…])"""
    devs = _devices(c, pid)
    _, sec = _load(c, pid)
    ack = sec["ack"]
    findings, accepted, checks = [], [], []
    total = 0
    for cid in CHECKS:
        try:
            fs, skip = RUN[cid](c, pid, devs)
        except Exception as ex:  # eine fehlerhafte Prüfung darf den Rest nicht verhindern
            fs, skip = [], (f"Prüfung fehlgeschlagen: {type(ex).__name__}", f"Check failed: {type(ex).__name__}")
        open_ = []
        for f in fs:
            if f["key"] in ack:
                accepted.append(dict(f, ack=ack[f["key"]]))
            else:
                open_.append(f)
        ded = min(CAP, sum(WEIGHT[f["sev"]] for f in open_))
        total += ded
        findings += open_
        checks.append(dict(id=cid, name=dict(de=CHECK_NAMES[cid][0], en=CHECK_NAMES[cid][1]),
                           status="skipped" if skip else ("ok" if not open_ else "findings"), deduction=ded, findings=len(open_),
                           reason=dict(de=skip[0], en=skip[1]) if skip else None))
    order = {"high": 0, "medium": 1, "low": 2}
    findings.sort(key=lambda f: (order[f["sev"]], CHECKS.index(f["check"]), f["title"]["de"]))
    score = max(0, 100 - total)
    g = grade(score)
    return dict(score=score, grade=dict(de=g[0], en=g[1]), counts={k: sum(1 for f in findings if f["sev"] == k) for k in order},
                checks=checks, findings=findings, accepted=accepted, ts=int(time.time()))


def acknowledge(c, pid, key, note="", user_id=None):
    s, sec = _load(c, pid)
    sec["ack"][str(key)[:300]] = dict(ts=int(time.time()), note=str(note or "").strip()[:300], by=user_id)
    _save(c, pid, s, sec)


def unacknowledge(c, pid, key):
    s, sec = _load(c, pid)
    sec["ack"].pop(str(key), None)
    _save(c, pid, s, sec)


def record(c, pid, res):
    """Punktzahl des Tages speichern (eine Zeile je Tag, der letzte Stand des Tages zählt)."""
    day = dt.date.today().isoformat()
    k = res["counts"]
    c.execute("""INSERT INTO security_scores(profile_id, day, score, high, medium, low) VALUES(?,?,?,?,?,?)
                 ON CONFLICT(profile_id, day) DO UPDATE SET score=excluded.score, high=excluded.high, medium=excluded.medium, low=excluded.low""",
              (pid, day, res["score"], k["high"], k["medium"], k["low"]))


def history(c, pid, days=365):
    cut = (dt.date.today() - dt.timedelta(days=days)).isoformat()
    return [dict(r) for r in c.execute("SELECT day, score, high, medium, low FROM security_scores WHERE profile_id=? AND day>=? ORDER BY day",
                                       (pid, cut))]


def notify_new(c, pid, res, profile_name=""):
    """Neue (nicht quittierte) Befunde der Stufe hoch/mittel einmal melden (Ereignis „security_finding“)."""
    from .scan import runner
    s, sec = _load(c, pid)
    seen = set(sec["seen"])
    cur = {f["key"] for f in res["findings"]}
    first = not sec.get("init")
    n = 0
    for f in res["findings"]:
        if f["key"] in seen or f["sev"] == "low":
            continue
        if not first:
            runner.event(c, pid, "security_finding", (f["devices"][0]["id"] if f["devices"] else None), name=profile_name,
                         sev=f["sev"], title_de=f["title"]["de"], title_en=f["title"]["en"])
            n += 1
    sec["seen"] = sorted(cur | (seen & cur))
    sec["init"] = True
    _save(c, pid, s, sec)
    return n


def run_all(log=print):
    """Hintergrunddienst (stündlich): alle Profile prüfen, Tagespunktzahl speichern, neue Befunde melden."""
    from .db import db
    with db() as c:
        profiles = c.execute("SELECT id, name FROM profiles").fetchall()
    for p in profiles:
        try:
            with db() as c:
                res = evaluate(c, p["id"])
                record(c, p["id"], res)
                notify_new(c, p["id"], res, p["name"])
        except Exception as ex:  # noqa: BLE001
            log(f"Sicherheits-Check Profil {p['id']}: {type(ex).__name__}: {ex}")
