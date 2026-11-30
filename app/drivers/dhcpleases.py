"""Treiber DHCP-Leases: liest die vergebenen Adressen eines DHCP-Servers – für Netze, in denen díktyo selbst nicht hängt
(dort sieht die passive DHCP-Erkennung nichts) oder wenn der Router selbst keine Integration hat.

Quellen:
- SSH: Lease-Datei lesen („cat“), Anmeldung mit Passwort, díktyo-Schlüssel oder eigenem Schlüssel; ohne Pfadangabe
  werden die üblichen Orte probiert (OpenWrt/dnsmasq, Pi-hole v5, ISC dhcpd, pfSense/OPNsense, Kea).
- Kea Control Agent (REST, Befehl lease4-get-all), optional mit Basic-Auth.
- HTTP: Lease-Datei, die ein Webserver ausliefert.
Formate: dnsmasq, ISC dhcpd (dhcpd.leases), Kea-CSV (Memfile) – automatisch erkannt.
Ergebnis: nur gültige Leases (nicht abgelaufen, nicht frei/zurückgenommen), je IP die neueste.
"""
import csv
import io
import re
import time

import httpx

from .controller import DriverError, mac as norm_mac

NAME = "DHCP-Leases (dnsmasq, ISC, Kea)"
DEFAULT_INTERVAL = 300
PATHS = ("/tmp/dhcp.leases", "/var/lib/misc/dnsmasq.leases", "/etc/pihole/dhcp.leases", "/var/lib/dhcp/dhcpd.leases",
         "/var/dhcpd/var/db/dhcpd.leases", "/var/lib/kea/kea-leases4.csv", "/var/db/kea/kea-leases4.csv", "/var/lib/dnsmasq/dnsmasq.leases")
SSH = dict(source="ssh")
FIELDS = [
    dict(key="source", label="Quelle", type="select", default="ssh", options=[
        ["ssh", "Lease-Datei per SSH (OpenWrt, Pi-hole v5, ISC dhcpd, pfSense/OPNsense, Kea)"],
        ["kea", "Kea Control Agent (REST)"], ["http", "Lease-Datei per HTTP"]]),
    dict(key="host", label="Adresse des DHCP-Servers", type="text", default="", required=True, placeholder="z. B. 192.168.1.1"),
    dict(key="port", label="Port (leer = 22 für SSH, 8000 für Kea, 80 für HTTP)", type="number", default=""),
    dict(key="username", label="Benutzer", type="text", default="", placeholder="z. B. root"),
    dict(key="ssh_auth", label="SSH-Anmeldung", type="select", default="password", show=SSH, options=[
        ["password", "Passwort"], ["key_diktyo", "Schlüssel von díktyo"], ["key_own", "eigener Schlüssel"]]),
    dict(key="password", label="Passwort", type="password", default="", secret=True),
    dict(key="ssh_pub", label="Öffentlicher Schlüssel von díktyo (auf den Server laden)", type="sshpub", default="",
         show=dict(source="ssh", ssh_auth="key_diktyo"), wide=True),
    dict(key="ssh_key", label="Privater Schlüssel (Inhalt der Datei, z. B. id_ed25519)", type="textarea", default="", secret=True,
         show=dict(source="ssh", ssh_auth="key_own"), wide=True),
    dict(key="ssh_key_pass", label="Passphrase des Schlüssels (falls vergeben)", type="password", default="", secret=True,
         show=dict(source="ssh", ssh_auth="key_own")),
    dict(key="path", label="Pfad der Lease-Datei bzw. URL-Pfad (leer = übliche Orte probieren)", type="text", default="",
         placeholder="/tmp/dhcp.leases", show=dict(source=["ssh", "http"])),
    dict(key="format", label="Format", type="select", default="auto", options=[
        ["auto", "automatisch erkennen"], ["dnsmasq", "dnsmasq (OpenWrt, Pi-hole v5)"], ["isc", "ISC dhcpd (dhcpd.leases)"], ["kea", "Kea (CSV)"]],
         show=dict(source=["ssh", "http"])),
    dict(key="https", label="HTTPS", type="select", default="no", options=[["no", "nein"], ["yes", "ja (Zertifikat wird nicht geprüft)"]],
         show=dict(source=["kea", "http"])),
]
CAN_BACKUP = False


# ------------------------------------------------------------ Formate
def detect(text):
    t = text.lstrip()
    if t.startswith("address,hwaddr") or re.search(r"^\d+\.\d+\.\d+\.\d+,[0-9a-f:]{17},", t, re.M | re.I):
        return "kea"
    if re.search(r"^\s*lease\s+\d+\.\d+\.\d+\.\d+\s*\{", t, re.M):
        return "isc"
    if re.search(r"^\d+\s+[0-9a-f:]{17}\s+\d+\.\d+\.\d+\.\d+\s", t, re.M | re.I):
        return "dnsmasq"
    return None


def parse_dnsmasq(text, now=None):
    """„<Ablauf> <MAC> <IP> <Hostname> <Client-ID>“; Ablauf 0 = unbegrenzt."""
    now = now or time.time()
    out = []
    for line in text.splitlines():
        p = line.split()
        if len(p) < 4 or not p[0].isdigit() or ":" in p[2]:
            continue
        exp = int(p[0]) or None
        if exp and exp < now:
            continue
        out.append(dict(ip=p[2], mac=norm_mac(p[1]), hostname="" if p[3] == "*" else p[3], expires=exp))
    return out


def _isc_time(v):
    """„4 2026/11/30 21:14:03;“ (UTC) bzw. „epoch 1796073363;“ bzw. „never;“ -> Epoch oder None"""
    v = v.strip().rstrip(";")
    if v == "never":
        return None
    m = re.match(r"epoch\s+(\d+)", v)
    if m:
        return int(m.group(1))
    m = re.match(r"\d\s+(\d{4})/(\d{2})/(\d{2})\s+(\d{2}):(\d{2}):(\d{2})", v)
    if m:
        import calendar
        return calendar.timegm(tuple(int(x) for x in m.groups()) + (0, 0, 0))
    return None


def parse_isc(text, now=None):
    now = now or time.time()
    leases = {}
    for m in re.finditer(r"lease\s+(\d+\.\d+\.\d+\.\d+)\s*\{(.*?)\n\}", text, re.S):
        ip, body = m.group(1), m.group(2)
        state = re.search(r"^\s*binding state (\w+);", body, re.M)
        mac = re.search(r"hardware ethernet ([0-9a-fA-F:]{17});", body)
        ends = re.search(r"^\s*ends (.*?;)", body, re.M)
        host = re.search(r'client-hostname "([^"]*)";', body)
        vendor = re.search(r'set vendor-class-identifier = "([^"]*)";', body)
        leases[ip] = dict(ip=ip, mac=norm_mac(mac.group(1)) if mac else "", hostname=host.group(1) if host else "",
                          expires=_isc_time(ends.group(1)) if ends else None, state=state.group(1) if state else "active",
                          vendor=vendor.group(1) if vendor else "")
    out = []
    for x in leases.values():  # spätere Einträge derselben IP ersetzen frühere (die Datei wird fortgeschrieben)
        if x["state"] != "active" or not x["mac"] or (x["expires"] and x["expires"] < now):
            continue
        x.pop("state")
        out.append(x)
    return out


def parse_kea(text, now=None):
    """Kea-Memfile (CSV): Zeilen werden angehängt, die letzte je Adresse gilt; state 0 = gültig."""
    now = now or time.time()
    rows = {}
    for r in csv.DictReader(io.StringIO(text.strip())):
        if r.get("address"):
            rows[r["address"]] = r
    out = []
    for ip, r in rows.items():
        try:
            exp, state = int(r.get("expire") or 0), int(r.get("state") or 0)
        except ValueError:
            continue
        if state != 0 or (exp and exp < now) or not r.get("hwaddr"):
            continue
        out.append(dict(ip=ip, mac=norm_mac(r["hwaddr"]), hostname=(r.get("hostname") or "").rstrip("."), expires=exp or None))
    return out


def parse_kea_api(j, now=None):
    now = now or time.time()
    j = j[0] if isinstance(j, list) and j else j
    if not isinstance(j, dict) or j.get("result") not in (0, 3):  # 3 = keine Leases
        raise DriverError(f"Kea meldet: {(j or {}).get('text') or 'unerwartete Antwort'}")
    out = []
    for x in (j.get("arguments") or {}).get("leases") or []:
        exp = (x.get("cltt") or 0) + (x.get("valid-lft") or 0)
        if x.get("state", 0) != 0 or (exp and exp < now) or not x.get("hw-address"):
            continue
        out.append(dict(ip=x.get("ip-address"), mac=norm_mac(x["hw-address"]), hostname=(x.get("hostname") or "").rstrip("."), expires=exp or None))
    return out


PARSERS = {"dnsmasq": parse_dnsmasq, "isc": parse_isc, "kea": parse_kea}


def parse(text, fmt="auto", now=None):
    fmt = fmt if fmt in PARSERS else detect(text)
    if not fmt:
        raise DriverError("Format der Lease-Datei nicht erkannt (dnsmasq, ISC dhcpd oder Kea-CSV erwartet)")
    return fmt, PARSERS[fmt](text, now)


# ------------------------------------------------------------ Quellen
def _ssh(conf, state):
    from .. import sshcfg
    if not conf.get("username"):
        raise DriverError("Für SSH den Benutzer angeben")
    auth = conf.get("ssh_auth") or "password"
    path = (conf.get("path") or "").strip()
    if path and not re.fullmatch(r"[A-Za-z0-9_./\-]+", path):
        raise DriverError("Pfad enthält ungültige Zeichen")
    paths = [path] if path else list(PATHS)
    # erste lesbare Datei ausgeben, mit Kopfzeile für den Pfad
    cmd = "for f in " + " ".join(paths) + '; do if [ -r "$f" ]; then echo "### $f"; cat "$f"; break; fi; done'
    try:
        pkey = None
        if auth == "key_diktyo":
            from ..db import db
            with db() as c:
                pkey, _ = sshcfg.own_key(c)
        elif auth == "key_own":
            pkey = sshcfg.load_key(conf.get("ssh_key"), conf.get("ssh_key_pass"))
        elif not conf.get("password"):
            raise DriverError("Für SSH das Passwort angeben – oder einen Schlüssel wählen")
        text, fp = sshcfg.run(conf["host"], int(conf.get("port") or 22), conf["username"], conf.get("password") if pkey is None else None, cmd,
                              known=state.get("ssh_hostkey"), pkey=pkey, mode="exec")
    except sshcfg.SSHError as ex:
        raise DriverError(str(ex))
    state["ssh_hostkey"] = fp
    m = re.match(r"\s*### (\S+)\r?\n", text)
    if not m:
        raise DriverError("Keine lesbare Lease-Datei gefunden" + (f" ({path})" if path else f" – probiert: {', '.join(PATHS)}"))
    return m.group(1), text[m.end():]


def _base(conf, default_port):
    return f"{'https' if conf.get('https') == 'yes' else 'http'}://{conf['host']}:{int(conf.get('port') or default_port)}"


def _kea(conf):
    auth = (conf.get("username") or "", conf.get("password") or "") if conf.get("username") else None
    try:
        r = httpx.post(_base(conf, 8000) + "/", json={"command": "lease4-get-all", "service": ["dhcp4"]}, auth=auth, timeout=15,
                       verify=False)
    except httpx.HTTPError as ex:
        raise DriverError(f"Kea Control Agent nicht erreichbar: {ex}")
    if r.status_code in (401, 403):
        raise DriverError("Kea: Anmeldung abgelehnt – Benutzer/Passwort prüfen")
    if r.status_code >= 400:
        raise DriverError(f"Kea: HTTP {r.status_code}")
    try:
        return parse_kea_api(r.json())
    except ValueError:
        raise DriverError("Kea: keine JSON-Antwort – läuft der Control Agent (kea-ctrl-agent) auf diesem Port?")


def _http(conf):
    path = (conf.get("path") or "").strip() or "/dhcp.leases"
    try:
        r = httpx.get(_base(conf, 80) + ("" if path.startswith("/") else "/") + path, timeout=15, verify=False,
                      auth=(conf.get("username") or "", conf.get("password") or "") if conf.get("username") else None)
    except httpx.HTTPError as ex:
        raise DriverError(f"Lease-Datei nicht erreichbar: {ex}")
    if r.status_code >= 400:
        raise DriverError(f"Lease-Datei: HTTP {r.status_code}")
    return path, r.text


def collect(conf, state):
    src = conf.get("source") or "ssh"
    if src == "kea":
        return dict(source="kea", path="lease4-get-all", format="kea-api", leases=_kea(conf))
    path, text = _http(conf) if src == "http" else _ssh(conf, state)
    fmt, leases = parse(text, conf.get("format") or "auto")
    return dict(source=src, path=path, format=fmt, leases=leases)


def poll(conf, state):
    raw = collect(conf, state)
    leases = [x for x in raw["leases"] if x.get("ip") and x.get("mac")]
    info = dict(source=raw["source"], path=raw["path"], format=raw["format"], leases=len(leases),
                named=sum(1 for x in leases if x.get("hostname")))
    return dict(info=info, leases=leases), {"leases": len(leases)}, state


def test(conf):
    res, _, _ = poll(conf, {})
    return dict(leases=res["info"]["leases"], format=res["info"]["format"], path=res["info"]["path"])


def action(conf, state, kind, params):
    raise DriverError("Diese Integration kann nur lesen")

