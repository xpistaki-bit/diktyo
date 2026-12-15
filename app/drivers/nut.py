"""Treiber USV über NUT (Network UPS Tools, upsd auf TCP 3493) – z. B. Raspberry Pi, Synology/QNAP/TrueNAS/Unraid
als NUT-Server, Home-Assistant-Add-on „Network UPS Tools“, Proxmox mit nut-server.

Textprotokoll: optional USERNAME/PASSWORD, dann LIST UPS (alle USVs des Servers) und je USV LIST VAR <ups>
(ups.status, battery.charge, battery.runtime, ups.load, input.voltage, output.voltage, ups.realpower.nominal,
ups.power.nominal, device.mfr/model/serial, ups.firmware, battery.date, ups.temperature), zum Schluss LOGOUT.
Statuskürzel: OL am Netz, OB auf Akku, LB Akku schwach, RB Akku tauschen, CHRG lädt, OVER überlastet, BYPASS, OFF.
Nur lesend (keine Befehle an die USV). Synology nutzt den Benutzer „monuser“ mit dem Passwort „secret“ und lässt nur
freigegebene Adressen zu (Systemsteuerung → Hardware & Energie → USV → Zugelassene DiskStation-Geräte).
"""
import socket

from .controller import DriverError

NAME = "USV (NUT)"
DEFAULT_INTERVAL = 60
FIELDS = [
    dict(key="host", label="Adresse des NUT-Servers", type="text", default="", required=True, placeholder="z. B. 192.168.1.10"),
    dict(key="port", label="Port", type="number", default=3493),
    dict(key="username", label="Benutzer (optional)", type="text", default="", placeholder="Synology: monuser"),
    dict(key="password", label="Passwort (optional)", type="password", default="", secret=True),
    dict(key="ups", label="USV-Name (leer = alle)", type="text", default="", placeholder="z. B. ups"),
]
CAN_BACKUP = False
TIMEOUT = 5
FLAGS = {"OL": "am Netz", "OB": "auf Akku", "LB": "Akku schwach", "RB": "Akku tauschen", "CHRG": "lädt", "DISCHRG": "entlädt", "OVER": "überlastet",
         "BYPASS": "Bypass", "OFF": "aus", "CAL": "kalibriert", "TRIM": "senkt Spannung", "BOOST": "hebt Spannung", "FSD": "fährt herunter"}


class Conn:
    def __init__(self, host, port):
        try:
            self.s = socket.create_connection((host, int(port or 3493)), timeout=TIMEOUT)
        except OSError as ex:
            raise DriverError(f"NUT-Server nicht erreichbar ({ex.__class__.__name__})")
        self.buf = b""

    def line(self):
        while b"\n" not in self.buf:
            try:
                chunk = self.s.recv(4096)
            except OSError as ex:
                raise DriverError(f"NUT-Server antwortet nicht ({ex.__class__.__name__})")
            if not chunk:
                raise DriverError("NUT-Server hat die Verbindung beendet")
            self.buf += chunk
            if len(self.buf) > 1_000_000:
                raise DriverError("Antwort des NUT-Servers zu lang")
        ln, self.buf = self.buf.split(b"\n", 1)
        return ln.decode("utf-8", "replace").rstrip("\r")

    def cmd(self, text):
        self.s.sendall(text.encode() + b"\n")
        ln = self.line()
        if ln.startswith("ERR"):
            raise DriverError(error_text(ln))
        return ln

    def lst(self, text):
        """LIST … -> Zeilen zwischen BEGIN und END"""
        first = self.cmd(text)
        if not first.startswith("BEGIN"):
            raise DriverError(f"Unerwartete Antwort des NUT-Servers: {first[:60]}")
        out = []
        while True:
            ln = self.line()
            if ln.startswith("END"):
                return out
            out.append(ln)

    def close(self):
        try:
            self.s.sendall(b"LOGOUT\n")
        except OSError:
            pass
        self.s.close()


def error_text(ln):
    code = ln[4:].strip()
    return {"ACCESS-DENIED": "Zugriff verweigert – Benutzer/Passwort prüfen bzw. díktyos Adresse am NUT-Server erlauben",
            "UNKNOWN-UPS": "Diese USV kennt der NUT-Server nicht – Namen prüfen (leer lassen = alle)",
            "DRIVER-NOT-CONNECTED": "Der NUT-Treiber hat keine Verbindung zur USV (USB-Kabel, Treiber neu starten)",
            "DATA-STALE": "Die USV liefert gerade keine aktuellen Werte (Treiber hängt)",
            "INVALID-PASSWORD": "Passwort abgelehnt", "INVALID-USERNAME": "Benutzer unbekannt",
            "USERNAME-REQUIRED": "Der NUT-Server verlangt einen Benutzer"}.get(code.split()[0] if code else "", f"NUT-Server meldet: {code[:60]}")


def split_quoted(ln):
    """'VAR ups battery.charge "100"' -> ['VAR', 'ups', 'battery.charge', '100']"""
    out, cur, q, esc, had = [], "", False, False, False
    for ch in ln:
        if esc:
            cur += ch
            esc = False
        elif ch == "\\" and q:
            esc = True
        elif ch == '"':
            q, had = not q, True
        elif ch == " " and not q:
            if cur or had:
                out.append(cur)
            cur, had = "", False
        else:
            cur += ch
    if cur or had:
        out.append(cur)
    return out


def _num(v):
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return int(f) if f.is_integer() else round(f, 1)


def summarize(name, desc, v):
    flags = (v.get("ups.status") or "").split()
    load, nominal = _num(v.get("ups.load")), _num(v.get("ups.realpower.nominal"))
    if nominal is None and _num(v.get("ups.power.nominal")) is not None:
        nominal = round(_num(v["ups.power.nominal"]) * 0.6)  # VA -> W (typischer Leistungsfaktor), nur wenn nichts anderes da ist
    power = _num(v.get("ups.realpower")) if v.get("ups.realpower") is not None else (round(load * nominal / 100) if load is not None and nominal else None)
    return dict(name=name, desc=desc, status=" ".join(flags), flags=flags, state=", ".join(FLAGS.get(f, f) for f in flags),
                on_battery="OB" in flags, low_battery="LB" in flags, replace_battery="RB" in flags,
                charge=_num(v.get("battery.charge")), runtime_s=_num(v.get("battery.runtime")), load=load, power_w=power,
                input_v=_num(v.get("input.voltage")), output_v=_num(v.get("output.voltage")), temperature=_num(v.get("ups.temperature") or v.get("battery.temperature")),
                mfr=(v.get("device.mfr") or v.get("ups.mfr") or "").strip(), model=(v.get("device.model") or v.get("ups.model") or "").strip(),
                serial=(v.get("device.serial") or v.get("ups.serial") or "").strip(), firmware=(v.get("ups.firmware") or "").strip(),
                battery_date=(v.get("battery.date") or v.get("battery.mfr.date") or "").strip())


def poll(conf, state):
    host = (conf.get("host") or "").strip()
    if not host:
        raise DriverError("Adresse des NUT-Servers eintragen")
    c = Conn(host, conf.get("port") or 3493)
    try:
        if conf.get("username"):
            c.cmd(f"USERNAME {conf['username']}")
            if conf.get("password"):
                c.cmd(f"PASSWORD {conf['password']}")
        names = []
        for ln in c.lst("LIST UPS"):
            p = split_quoted(ln)
            if len(p) >= 2 and p[0] == "UPS":
                names.append((p[1], p[2] if len(p) > 2 else ""))
        want = (conf.get("ups") or "").strip()
        if want:
            names = [n for n in names if n[0] == want] or [(want, "")]
        if not names:
            raise DriverError("Der NUT-Server meldet keine USV")
        ups = []
        for name, desc in names:
            v = {}
            for ln in c.lst(f"LIST VAR {name}"):
                p = split_quoted(ln)
                if len(p) >= 4 and p[0] == "VAR":
                    v[p[2]] = p[3]
            ups.append(summarize(name, desc, v))
    finally:
        c.close()
    return dict(ups=ups), dict(ups=len(ups), on_battery=sum(1 for u in ups if u["on_battery"])), state


def test(conf):
    res, m, _ = poll(conf, {})
    u = res["ups"][0]
    return dict(model=f"{u['mfr']} {u['model']}".strip() or u["name"], ups=m["ups"], status=u["state"], charge=u["charge"])


def action(conf, state, kind, params):
    raise DriverError("Diese Integration kann nur lesen")
