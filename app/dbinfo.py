"""Datenbank-Übersicht für Administratoren: Größe der SQLite-Datei, größte Tabellen, Aufbewahrungsfristen und
„Platz freigeben“ (VACUUM). SQLite gibt gelöschten Platz nicht von selbst ans Dateisystem zurück, sondern nutzt ihn
wieder – die Datei wächst deshalb nur bis zum Höchststand der Aufbewahrung."""
import sqlite3

from . import anomaly, changes, metrics
from .db import DB_PATH, connect

# bekannte Tabellen mit verständlichem Namen (Indizes werden ihrer Tabelle zugerechnet)
LABELS = {
    "metrics": ("Messwerte (Diagramme: WAN, Ports, Ping …)", "Measurements (charts: WAN, ports, ping …)"),
    "status_events": ("Online/Offline-Wechsel", "Online/offline changes"),
    "changes": ("Änderungsverlauf", "Change history"),
    "config_backups": ("Konfigurationsstände", "Configuration backups"),
    "anomaly_base": ("Normalwerte für Auffälligkeiten", "Baselines for anomalies"),
    "anomalies": ("Auffälligkeiten", "Anomalies"),
    "device_models": ("Gerätekatalog", "Device catalogue"),
    "check_events": ("Prüfungen (Dienste, Zertifikate)", "Checks (services, certificates)"),
    "dhcp_seen": ("DHCP-Beobachtung", "DHCP watch"),
    "rtt_daily": ("Antwortzeiten je Tag (Berichte)", "Response times per day (reports)"),
    "speedtests": ("Speedtests", "Speed tests"),
    "devices": ("Geräte", "Devices"),
    "audit_log": ("Protokoll (Audit)", "Audit log"),
    "observations": ("Netzscan-Beobachtungen", "Network scan observations"),
    "device_snapshots": ("Gerätestände (für den Änderungsverlauf)", "Device snapshots (for the change history)"),
    "device_seen": ("Zuletzt gesehen (je Gerät)", "Last seen (per device)"),
    "ip_claims": ("Adressbelegung (Konflikte)", "Address claims (conflicts)"),
    "integrations": ("Integrationen (letzter Abruf)", "Integrations (last poll)"),
    "ident_rules": ("Erkennungsregeln", "Identification rules"),
    "links": ("Verbindungen", "Links"),
    "interfaces": ("Ports und Netzwerkkarten", "Ports and network cards"),
    "api_tokens": ("API-Tokens", "API tokens"),
    "ip_addresses": ("IP-Adressen", "IP addresses"),
    "anomaly_seen": ("Auffälligkeiten (gesehen)", "Anomalies (seen)"),
    "series": ("Messreihen", "Measurement series"),
    "sessions": ("Sitzungen", "Sessions"),
    "location_images": ("Grundrisse und Bilder", "Floor plans and images"),
}


def retention(c):
    """Aufbewahrung je Datenart (Tage) – automatisch aufgeräumt vom Hintergrunddienst."""
    from . import speedtest
    return [
        dict(key="metrics", days=metrics.retention_days(c), setting=True),
        dict(key="status_events", days=metrics.STATUS_DAYS),
        dict(key="changes", days=changes.KEEP_DAYS),
        dict(key="anomalies", days=anomaly.KEEP_DAYS),
        dict(key="check_events", days=90),
        dict(key="dhcp_seen", days=90),
        dict(key="speedtests", days=speedtest.KEEP_DAYS),
    ]


def info(c, lang="de"):
    en = lang == "en"
    page = c.execute("PRAGMA page_size").fetchone()[0]
    pages = c.execute("PRAGMA page_count").fetchone()[0]
    free = c.execute("PRAGMA freelist_count").fetchone()[0]
    files = {}
    for suf in ("", "-wal", "-shm"):
        p = DB_PATH.with_name(DB_PATH.name + suf)
        files[suf or "db"] = p.stat().st_size if p.exists() else 0
    tables = {}
    try:  # dbstat: Belegung je Tabelle inkl. ihrer Indizes
        idx = {r[0]: r[1] for r in c.execute("SELECT name, tbl_name FROM sqlite_master WHERE type IN ('table', 'index')")}
        for name, size in c.execute("SELECT name, SUM(pgsize) FROM dbstat GROUP BY name"):
            t = idx.get(name, name)
            tables[t] = tables.get(t, 0) + size
    except sqlite3.Error:
        tables = {}
    rows = []
    for t, size in sorted(tables.items(), key=lambda x: -x[1])[:10]:
        if t.startswith("sqlite_"):
            continue
        try:
            n = c.execute(f'SELECT COUNT(*) FROM "{t}"').fetchone()[0]
        except sqlite3.Error:
            n = None
        lab = LABELS.get(t)
        rows.append(dict(table=t, label=(lab[1] if en else lab[0]) if lab else t, bytes=size, rows=n))
    ret = [dict(r, label=(LABELS[r["key"]][1] if en else LABELS[r["key"]][0])) for r in retention(c)]
    return dict(bytes=page * pages, free_bytes=page * free, files=files, tables=rows, retention=ret)


def vacuum():
    """Gelöschten Platz an das Dateisystem zurückgeben. Sperrt die Datenbank kurz (Sekunden)."""
    before = DB_PATH.stat().st_size
    con = connect()
    try:
        con.isolation_level = None
        con.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        con.execute("VACUUM")
        con.execute("PRAGMA wal_checkpoint(TRUNCATE)")
    finally:
        con.close()
    return dict(before=before, after=DB_PATH.stat().st_size)
