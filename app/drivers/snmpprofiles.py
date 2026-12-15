"""SNMP-Profile je Hersteller: Erkennung über die sysObjectID (Enterprise-Nummer), Zusatzangaben und Hinweise.

Jedes Profil liest zusätzlich zu den Standard-MIBs:
- ENTITY-MIB (alle Hersteller): Modell, Seriennummer, Firmware/Software und Hardware-Revision des Gehäuses;
- herstellereigene Werte, wo die ENTITY-MIB leer bleibt (Netgear und Ubiquiti EdgeSwitch: Inventar und Temperatur aus
  der FASTPATH-basierten SWITCHING-/BOXSERVICES-MIB, Teilbäume 4526.10/4526.11 bzw. 4413.1.1; Cisco: ENVMON/PROCESS;
  HPE/Aruba: CPU aus der HP-ICF-Statistik bzw. Temperatur aus ARUBAWIRED-TEMPSENSOR; D-Link: CPU und Temperatur aus
  DLINK-AGENT-/EQUIPMENT-MIB).
Dazu kommen Hinweise, wo man SNMP am Gerät freischaltet und Schreibrechte vergibt (für Diagnose und Fehlermeldungen).
"""
from . import snmplib

ENT = "1.3.6.1.2.1.47.1.1.1.1"   # entPhysicalEntry
ENT_CLASS, ENT_HW, ENT_FW, ENT_SW, ENT_SERIAL, ENT_MFG, ENT_MODEL = (f"{ENT}.{n}" for n in (5, 8, 9, 10, 11, 12, 13))
HR_CPU = "1.3.6.1.2.1.25.3.3.1.2"  # hrProcessorLoad
CHASSIS = 3

# Netgear (Enterprise 4526): agentInventoryGroup und boxServicesTempSensorTemperature – je nach Serie unter .10 oder .11
NG_BASES = ("1.3.6.1.4.1.4526.10", "1.3.6.1.4.1.4526.11")
NG_INV = {"model": "1.1.1.3.0", "serial": "1.1.1.4.0", "software": "1.1.1.13.0"}
NG_TEMP = "43.1.8.1.5"

PROFILES = {
    "netgear": dict(name="Netgear", enterprise="4526",
                    enable=("Netgear: im Web-Menü unter System → SNMP (M-Serie: System → Management → SNMP) eine Community bzw. einen "
                            "SNMPv3-Benutzer anlegen und díktyos Adresse als erlaubten Client eintragen. Die Plus-Switches (GS105E, GS108E, "
                            "GS305E, GS308E …) haben kein SNMP – sie lassen sich nur von Hand dokumentieren."),
                    write="Netgear: unter System → SNMP → Community Configuration eine Community mit Zugriff „Read-Write“ anlegen."),
    "zyxel": dict(name="Zyxel", enterprise="890",
                  enable=("Zyxel: unter Management → Access Control → Service Access SNMP erlauben und díktyos Adresse unter "
                          "Remote Management/Trusted Hosts eintragen, dann Save."),
                  write=("Zyxel: unter Management → Access Control → SNMP den Benutzer einer Gruppe mit Schreibrechten (z. B. „admin“) "
                         "zuordnen bzw. eine Community mit read-write anlegen, dann Save.")),
    "tplink": dict(name="TP-Link", enterprise="11863",
                   enable="TP-Link: unter Maintenance → SNMP → Global Config SNMP einschalten und eine Community bzw. einen Benutzer anlegen.",
                   write="TP-Link: der Community unter SNMP → Community Config die Zugriffsart „read-write“ geben."),
    "cisco": dict(name="Cisco", enterprise="9",
                  enable=("Cisco IOS/IOS-XE (Catalyst): im Konfigurationsmodus „snmp-server community diktyo RO“ (v2c) bzw. "
                          "„snmp-server group DIKTYO v3 priv“ und „snmp-server user diktyo DIKTYO v3 auth sha … priv aes 128 …“, dann "
                          "„write memory“. Cisco Business/Small Business (CBS, SG): im Web-Menü unter SNMP → Communities bzw. Users anlegen "
                          "und SNMP unter Security → TCP/UDP Services einschalten."),
                  write=("Cisco: eine Community mit „RW“ anlegen (snmp-server community … RW) bzw. der SNMPv3-Gruppe eine Write-View geben "
                         "(snmp-server group … v3 priv write v1default).")),
    "aruba": dict(name="HPE Aruba", enterprise=("11", "14823", "47196"), match=("aruba", "procurve", "hpe ", "hp j", "officeconnect"),
                  enable=("HPE Aruba: AOS-S/ProCurve und Instant On im Web-Menü unter System → SNMP (bzw. Management → SNMP) eine Community "
                          "oder einen SNMPv3-Benutzer anlegen; auf der Konsole „snmp-server community diktyo operator“ bzw. bei AOS-CX "
                          "„snmp-server vrf default“ und „snmp-server community diktyo“, dann „write memory“."),
                  write=("HPE Aruba: der Community die Rechte „manager unrestricted“ geben (AOS-S: snmp-server community … manager "
                         "unrestricted) bzw. bei AOS-CX eine Community mit „access-level rw“.")),
    "dlink": dict(name="D-Link", enterprise="171", match=("d-link", "dlink", "dgs-", "des-", "dxs-"),
                  enable=("D-Link: im Web-Menü unter Management → SNMP Settings SNMP einschalten (SNMP Global State „Enabled“), unter "
                          "SNMP Community Table eine Community mit View „CommunityView“ bzw. einen SNMPv3-Benutzer anlegen, dann "
                          "Save → Save Configuration."),
                  write="D-Link: der Community unter SNMP Community Table die Zugriffsart „Read Write“ geben und speichern."),
    "ubiquiti": dict(name="Ubiquiti", enterprise="4413", match=("edgeswitch", "ubiquiti", "usw-", "unifi switch"),
                     enable=("Ubiquiti EdgeSwitch: im Web-Menü unter System → Advanced Configuration → SNMP eine Community bzw. einen "
                             "SNMPv3-Benutzer anlegen. UniFi-Switches: in der UniFi-Oberfläche unter Einstellungen → System → SNMP "
                             "(bzw. Netzwerk → SNMP) einschalten und die Community eintragen."),
                     write="Ubiquiti EdgeSwitch: der Community unter SNMP → Community die Zugriffsart „Read-Write“ geben. UniFi-Switches erlauben kein Schreiben über SNMP."),
    "generic": dict(name="Generisch", enterprise="", enable="", write=""),
}
CHOICES = [["auto", "automatisch (nach Hersteller)"]] + [[k, p["name"]] for k, p in PROFILES.items()]


def enterprise(object_id):
    """sysObjectID -> Enterprise-Nummer als Text ("" wenn keine)."""
    oid = snmplib.text(object_id) if not isinstance(object_id, str) else object_id
    parts = (oid or "").lstrip(".").split(".")
    return parts[6] if parts[:6] == ["1", "3", "6", "1", "4", "1"] and len(parts) > 6 else ""


def detect(object_id, descr="", choice="auto"):
    """Profilschlüssel: ausdrücklich gewählt, sonst über die Enterprise-Nummer, sonst über die Beschreibung."""
    if choice in PROFILES:
        return choice
    ent = enterprise(object_id)
    for k, p in PROFILES.items():
        if ent and ent in _ents(p):
            return k
    d = (descr or "").lower()
    for k, p in PROFILES.items():
        if p["enterprise"] and (p["name"].lower().replace("-", "") in d.replace("-", "") or any(m in d for m in p.get("match", ()))):
            return k
    return "generic"


def _ents(p):
    e = p.get("enterprise") or ()
    return (e,) if isinstance(e, str) else tuple(e)


def _walk(c, oid):
    try:
        return {o[len(oid) + 1:]: v for o, v in c.walk(oid).items()}
    except snmplib.SNMPError:
        return {}


def _clean(v):
    s = snmplib.text(v).strip() if v is not None else ""
    return "" if s.lower() in ("", "n/a", "none", "unknown", "0") else s[:80]


def entity(c):
    """Gehäuse aus der ENTITY-MIB: dict(model, serial, firmware, hardware, manufacturer) – leere Werte weggelassen."""
    cls = _walk(c, ENT_CLASS)
    idx = next((k for k, v in sorted(cls.items(), key=lambda x: int(x[0]) if x[0].isdigit() else 0) if v == CHASSIS), None)
    if idx is None:
        return {}
    oids = dict(model=ENT_MODEL, serial=ENT_SERIAL, firmware=ENT_SW, hardware=ENT_HW, manufacturer=ENT_MFG)
    try:
        r = c.get(*(f"{o}.{idx}" for o in oids.values()), f"{ENT_FW}.{idx}")
    except snmplib.SNMPError:
        return {}
    out = {k: _clean(r.get(f"{o}.{idx}")) for k, o in oids.items()}
    out["firmware"] = out["firmware"] or _clean(r.get(f"{ENT_FW}.{idx}"))
    return {k: v for k, v in out.items() if v}


UBNT_BASES = ("1.3.6.1.4.1.4413.1.1",)  # Ubiquiti EdgeSwitch: Broadcom-FASTPATH, gleiche Struktur wie Netgear


def netgear(c, bases=NG_BASES):
    """Inventar und Temperaturen aus dem FASTPATH-Teilbaum (Netgear, EdgeSwitch – erster Zweig, der antwortet)."""
    for base in bases:
        try:
            r = c.get(*(f"{base}.{o}" for o in NG_INV.values()))
        except snmplib.SNMPError:
            continue
        inv = {k: _clean(r.get(f"{base}.{o}")) for k, o in NG_INV.items()}
        temps = [v for v in _walk(c, f"{base}.{NG_TEMP}").values() if isinstance(v, int) and -40 < v < 150]
        if any(inv.values()) or temps:
            out = {k: v for k, v in inv.items() if v}
            if temps:
                out["temperature"] = max(temps)
            return out
    return {}


# Cisco: CISCO-ENVMON-MIB (Temperatur), CISCO-PROCESS-MIB (CPU, 5 min)
CISCO_TEMP = "1.3.6.1.4.1.9.9.13.1.3.1.3"
CISCO_CPU = "1.3.6.1.4.1.9.9.109.1.1.1.1.8"


def cisco(c):
    out = {}
    temps = [v for v in _walk(c, CISCO_TEMP).values() if isinstance(v, int) and -40 < v < 150]
    if temps:
        out["temperature"] = max(temps)
    loads = [v for v in _walk(c, CISCO_CPU).values() if isinstance(v, int) and 0 <= v <= 100]
    if loads:
        out["cpu"] = round(sum(loads) / len(loads))
    return out


# HPE Aruba: hpSwitchCpuStat (AOS-S/ProCurve, Prozent); AOS-CX: arubaWiredTempSensorTemperature (Milligrad Celsius)
HP_CPU = "1.3.6.1.4.1.11.2.14.11.5.1.9.6.1.0"
ARUBA_CX_TEMP = "1.3.6.1.4.1.47196.4.1.1.3.11.3.1.1.7"
# D-Link: agentCPUutilizationIn5min (DLINK-AGENT-MIB), swTemperatureCurrent (EQUIPMENT-MIB, Grad Celsius)
DLINK_CPU = "1.3.6.1.4.1.171.12.1.1.6.3.0"
DLINK_TEMP = "1.3.6.1.4.1.171.12.11.1.8.1.2"


def _temp(values, milli=False):
    ok = []
    for v in values:
        if not isinstance(v, int):
            continue
        v = v / 1000 if milli or v > 1000 else v
        if -40 < v < 150:
            ok.append(round(v))
    return max(ok) if ok else None


def aruba(c):
    out = {}
    try:
        load = c.get(HP_CPU).get(HP_CPU)
    except snmplib.SNMPError:
        load = None
    if isinstance(load, int) and 0 <= load <= 100:
        out["cpu"] = load
    t = _temp(_walk(c, ARUBA_CX_TEMP).values(), milli=True)
    if t is not None:
        out["temperature"] = t
    return out


def dlink(c):
    out = {}
    try:
        load = c.get(DLINK_CPU).get(DLINK_CPU)
    except snmplib.SNMPError:
        load = None
    if isinstance(load, int) and 0 <= load <= 100:
        out["cpu"] = load
    t = _temp(_walk(c, DLINK_TEMP).values())
    if t is not None:
        out["temperature"] = t
    return out


def cpu(c):
    loads = [v for v in _walk(c, HR_CPU).values() if isinstance(v, int)]
    return round(sum(loads) / len(loads)) if loads else None


def extra(c, key):
    """Zusatzangaben je Profil -> dict(model, serial, firmware, hardware, manufacturer, temperature, cpu); nur Gefundenes."""
    out = entity(c)
    if key in ("netgear", "ubiquiti"):
        ng = netgear(c, NG_BASES if key == "netgear" else UBNT_BASES)
        for k in ("model", "serial"):
            if ng.get(k) and not out.get(k):
                out[k] = ng[k]
        if ng.get("software"):
            out["firmware"] = out.get("firmware") or ng["software"]
        if "temperature" in ng:
            out["temperature"] = ng["temperature"]
    if key == "cisco":
        out.update(cisco(c))
    if key == "aruba":
        out.update(aruba(c))
    if key == "dlink":
        out.update(dlink(c))
    if "cpu" not in out:
        load = cpu(c)
        if load is not None:
            out["cpu"] = load
    return out


def hint(key, kind):
    """Hinweistext des Profils: kind = enable | write."""
    return (PROFILES.get(key) or {}).get(kind, "")
