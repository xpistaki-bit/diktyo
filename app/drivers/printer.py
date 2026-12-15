"""Treiber Drucker über SNMP (Printer-MIB RFC 3805 und Host-Resources-MIB) – Laser, Tinte, Multifunktion.

Je Adresse (SNMP v1/v2c, Community meist „public“):
- Modell (hrDeviceDescr), Name (sysName), Seriennummer (prtGeneralSerialNumber), MAC (ifPhysAddress);
- Zustand: hrPrinterStatus (bereit, druckt, aufwärmen) und hrDeviceStatus (läuft, Warnung, gestört);
- Verbrauchsmaterial (prtMarkerSupplies*): Bezeichnung, Füllstand in Prozent aus Level/MaxCapacity; die Sonderwerte
  -3 („noch etwas vorhanden“) und -2 („unbekannt“) werden als solche gezeigt; Farbe aus der Bezeichnung;
- Seitenzähler (prtMarkerLifeCount);
- aktuelle Meldungen des Druckers (prtAlertDescription, z. B. „Papierstau“, „Toner fast leer“).
Nur lesend.
"""
import re

from . import snmplib
from .controller import DriverError

NAME = "Drucker (SNMP)"
DEFAULT_INTERVAL = 1800
FIELDS = [
    dict(key="host", label="Adressen", type="text", default="", required=True, placeholder="z. B. 192.168.1.30, 192.168.1.31"),
    dict(key="community", label="Community", type="text", default="public"),
]
CAN_BACKUP = False
LOW = 10  # Prozent: ab hier „knapp“

SYS_DESCR, SYS_NAME = "1.3.6.1.2.1.1.1.0", "1.3.6.1.2.1.1.5.0"
HR_DESCR, HR_STATUS, HR_PRINTER = "1.3.6.1.2.1.25.3.2.1.3", "1.3.6.1.2.1.25.3.2.1.5", "1.3.6.1.2.1.25.3.5.1.1"
SERIAL = "1.3.6.1.2.1.43.5.1.1.17"
LIFE = "1.3.6.1.2.1.43.10.2.1.4"
SUP_DESCR, SUP_UNIT, SUP_MAX, SUP_LEVEL, SUP_CLASS = (f"1.3.6.1.2.1.43.11.1.1.{n}" for n in (6, 7, 8, 9, 4))
ALERT = "1.3.6.1.2.1.43.18.1.1.8"
IF_PHYS = "1.3.6.1.2.1.2.2.1.6"
PRINTER_STATE = {1: "sonstiges", 2: "unbekannt", 3: "bereit", 4: "druckt", 5: "wärmt auf"}
DEVICE_STATE = {1: "unbekannt", 2: "läuft", 3: "Warnung", 4: "Test", 5: "gestört"}
COLORS = (("black", "schwarz"), ("schwarz", "schwarz"), ("cyan", "cyan"), ("magenta", "magenta"), ("yellow", "gelb"), ("gelb", "gelb"),
          ("photo", "foto"), ("grey", "grau"), ("gray", "grau"), ("grau", "grau"))


def targets(text):
    return list(dict.fromkeys(p.strip() for p in re.split(r"[\s,;]+", text or "") if p.strip()))


def _s(v):
    return snmplib.text(v).strip().strip("\x00") if v is not None else ""


def _walk(c, oid):
    try:
        return {o[len(oid) + 1:]: v for o, v in c.walk(oid).items()}
    except snmplib.SNMPError:
        return {}


def color(name):
    n = name.lower()
    return next((c for k, c in COLORS if k in n), "")


def supplies(c):
    descr, mx, lvl, cls = _walk(c, SUP_DESCR), _walk(c, SUP_MAX), _walk(c, SUP_LEVEL), _walk(c, SUP_CLASS)
    out = []
    for idx in sorted(descr, key=lambda k: [int(x) for x in k.split(".") if x.isdigit()]):
        name = _s(descr[idx])
        if not name:
            continue
        m, l = mx.get(idx), lvl.get(idx)
        pct, note = None, ""
        if isinstance(l, int) and isinstance(m, int) and m > 0 and l >= 0:
            pct = max(0, min(100, round(l * 100 / m)))
        elif l == -3:
            note = "vorhanden"
        elif l in (-2, -1) or m in (-2, -1):
            note = "unbekannt"
        # Klasse 3 = Behälter, der sich füllt (Resttintenbehälter): Füllstand umdrehen, damit „wenig“ = „bald voll“
        if pct is not None and cls.get(idx) == 3:
            pct = 100 - pct
        out.append(dict(name=name[:60], color=color(name), percent=pct, note=note, waste=cls.get(idx) == 3))
    return out


def read(host, conf):
    c = snmplib.Client(host, conf.get("community") or "public", timeout=2.0, retries=1)
    try:
        base = c.get(SYS_DESCR, SYS_NAME)
    except snmplib.SNMPError as ex:
        raise DriverError(f"keine SNMP-Antwort ({ex})")
    descrs = _walk(c, HR_DESCR)
    pstat = _walk(c, HR_PRINTER)
    if not pstat and not _walk(c, SUP_DESCR):
        raise DriverError("antwortet, ist aber kein Drucker (keine Printer-MIB)")
    pidx = next(iter(sorted(pstat, key=lambda k: int(k) if k.isdigit() else 0)), "1")
    dstat = _walk(c, HR_STATUS)
    model = _s(descrs.get(pidx)) or _s(base.get(SYS_DESCR)).split(";")[0]
    serial = next((_s(v) for v in _walk(c, SERIAL).values() if _s(v)), "")
    life = [v for v in _walk(c, LIFE).values() if isinstance(v, int) and v >= 0]
    alerts = list(dict.fromkeys(a for a in (_s(v) for v in _walk(c, ALERT).values()) if a))[:8]
    mac = ""
    for v in _walk(c, IF_PHYS).values():
        raw = v if isinstance(v, bytes) else b""
        if len(raw) == 6 and any(raw):
            mac = ":".join(f"{b:02X}" for b in raw)
            break
    return dict(ip=host, name=_s(base.get(SYS_NAME)), model=model[:80], serial=serial[:40], mac=mac,
                state=PRINTER_STATE.get(pstat.get(pidx), ""), device_state=DEVICE_STATE.get(dstat.get(pidx), ""),
                pages=max(life) if life else None, supplies=supplies(c), alerts=alerts, vendor=vendor(model + " " + _s(base.get(SYS_DESCR))))


VENDORS = ("Brother", "HP", "Canon", "Epson", "Kyocera", "Lexmark", "Xerox", "Ricoh", "Konica Minolta", "Samsung", "OKI", "Sharp", "Develop", "Dell", "Pantum")


def vendor(text):
    t = (text or "").lower()
    if "hewlett" in t or re.search(r"\bhp\b", t):
        return "HP"
    return next((v for v in VENDORS if v.lower() in t), "")


def low(p):
    """Knappe Verbrauchsmaterialien eines Druckers -> [(name, percent)]"""
    return [(s["name"], s["percent"]) for s in p.get("supplies", []) if s.get("percent") is not None and s["percent"] <= LOW]


def poll(conf, state):
    tg = targets(conf.get("host"))
    if not tg:
        raise DriverError("Mindestens eine Adresse eintragen")
    printers, errors = [], []
    for host in tg:
        try:
            printers.append(read(host, conf))
        except DriverError as ex:
            errors.append(dict(ip=host, error=str(ex)))
    if not printers:
        raise DriverError(errors[0]["error"] if len(errors) == 1 else "Kein Drucker hat geantwortet: " + "; ".join(f"{e['ip']}: {e['error']}" for e in errors[:4]))
    return dict(printers=printers, errors=errors), dict(printers=len(printers), low=sum(len(low(p)) for p in printers)), state


def test(conf):
    res, m, _ = poll(conf, {})
    p = res["printers"][0]
    return dict(model=p["model"], pages=p["pages"], printers=m["printers"], supplies=len(p["supplies"]), errors=len(res["errors"]))


def action(conf, state, kind, params):
    raise DriverError("Diese Integration kann nur lesen")
