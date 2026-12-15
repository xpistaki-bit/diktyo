"""SQLite-Zugriff und versionierte Migrationen (PRAGMA user_version)."""
import contextlib
import datetime
import fcntl
import json
import os
import pathlib
import sqlite3

DATA = pathlib.Path(os.environ.get("DIKTYO_DATA", pathlib.Path(__file__).resolve().parent.parent / "data"))
DATA.mkdir(parents=True, exist_ok=True)
DB_PATH = DATA / "diktyo.db"

# Jede Migration läuft genau einmal. Neue Migrationen nur hinten anhängen, bestehende nie ändern.
MIGRATIONS = [
    # 1: Konten, Sitzungen, Profile mit Mitgliedern, Einstellungen, Protokoll
    """
    CREATE TABLE users(
        id INTEGER PRIMARY KEY,
        email TEXT NOT NULL UNIQUE COLLATE NOCASE,
        pw_hash TEXT NOT NULL,
        is_admin INTEGER NOT NULL DEFAULT 0,
        lang TEXT,
        created TEXT NOT NULL,
        last_login TEXT);
    CREATE TABLE sessions(
        token_hash TEXT PRIMARY KEY,
        user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
        created REAL NOT NULL,
        expires REAL NOT NULL);
    CREATE TABLE password_resets(
        token_hash TEXT PRIMARY KEY,
        user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
        expires REAL NOT NULL,
        used INTEGER NOT NULL DEFAULT 0);
    CREATE TABLE profiles(
        id INTEGER PRIMARY KEY,
        name TEXT NOT NULL,
        description TEXT NOT NULL DEFAULT '',
        settings TEXT NOT NULL DEFAULT '{}',
        created TEXT NOT NULL,
        updated TEXT NOT NULL);
    CREATE TABLE profile_members(
        profile_id INTEGER NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
        user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
        role TEXT NOT NULL CHECK(role IN ('owner', 'edit', 'view')),
        PRIMARY KEY(profile_id, user_id));
    CREATE TABLE settings(key TEXT PRIMARY KEY, value TEXT);
    CREATE TABLE audit_log(
        id INTEGER PRIMARY KEY,
        ts TEXT NOT NULL,
        user_id INTEGER,
        profile_id INTEGER,
        action TEXT NOT NULL,
        detail TEXT);
    """,
    # 2: Bestand und IPAM
    """
    CREATE TABLE locations(
        id INTEGER PRIMARY KEY,
        profile_id INTEGER NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
        parent_id INTEGER REFERENCES locations(id) ON DELETE SET NULL,
        name TEXT NOT NULL,
        sort INTEGER NOT NULL DEFAULT 0);
    CREATE TABLE device_models(
        id INTEGER PRIMARY KEY,
        type TEXT NOT NULL,
        manufacturer TEXT NOT NULL,
        model TEXT NOT NULL,
        data TEXT NOT NULL DEFAULT '{}',
        custom INTEGER NOT NULL DEFAULT 0,
        UNIQUE(manufacturer, model));
    CREATE TABLE devices(
        id INTEGER PRIMARY KEY,
        profile_id INTEGER NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
        name TEXT NOT NULL,
        type TEXT NOT NULL DEFAULT 'other',
        model_id INTEGER REFERENCES device_models(id) ON DELETE SET NULL,
        manufacturer TEXT NOT NULL DEFAULT '',
        model TEXT NOT NULL DEFAULT '',
        location_id INTEGER REFERENCES locations(id) ON DELETE SET NULL,
        status TEXT NOT NULL DEFAULT 'confirmed',
        hostname TEXT NOT NULL DEFAULT '',
        notes TEXT NOT NULL DEFAULT '',
        tags TEXT NOT NULL DEFAULT '[]',
        data TEXT NOT NULL DEFAULT '{}',
        created TEXT NOT NULL,
        updated TEXT NOT NULL);
    CREATE INDEX devices_profile ON devices(profile_id);
    -- role 'nic': eigene Netzwerkschnittstelle des Geräts (trägt MAC/IP), role 'port': Anschluss an Switch/Router
    CREATE TABLE interfaces(
        id INTEGER PRIMARY KEY,
        device_id INTEGER NOT NULL REFERENCES devices(id) ON DELETE CASCADE,
        role TEXT NOT NULL CHECK(role IN ('nic', 'port')),
        name TEXT NOT NULL DEFAULT '',
        kind TEXT NOT NULL DEFAULT 'rj45',
        port_no INTEGER,
        speed TEXT NOT NULL DEFAULT '',
        poe INTEGER NOT NULL DEFAULT 0,
        mac TEXT NOT NULL DEFAULT '');
    CREATE INDEX interfaces_device ON interfaces(device_id);
    CREATE INDEX interfaces_mac ON interfaces(mac);
    -- a = Gerät, das angeschlossen ist; b = Gegenstelle (Switch-Port, Access Point, Host)
    CREATE TABLE links(
        id INTEGER PRIMARY KEY,
        profile_id INTEGER NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
        a_if INTEGER NOT NULL REFERENCES interfaces(id) ON DELETE CASCADE,
        b_if INTEGER NOT NULL REFERENCES interfaces(id) ON DELETE CASCADE,
        medium TEXT NOT NULL DEFAULT 'lan',
        uplink INTEGER NOT NULL DEFAULT 1,
        source TEXT NOT NULL DEFAULT 'manual',
        note TEXT NOT NULL DEFAULT '');
    CREATE INDEX links_a ON links(a_if);
    CREATE INDEX links_b ON links(b_if);
    CREATE TABLE vlans(
        id INTEGER PRIMARY KEY,
        profile_id INTEGER NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
        vid INTEGER NOT NULL,
        name TEXT NOT NULL DEFAULT '',
        description TEXT NOT NULL DEFAULT '',
        UNIQUE(profile_id, vid));
    CREATE TABLE subnets(
        id INTEGER PRIMARY KEY,
        profile_id INTEGER NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
        vlan_id INTEGER REFERENCES vlans(id) ON DELETE SET NULL,
        cidr TEXT NOT NULL,
        name TEXT NOT NULL DEFAULT '',
        gateway TEXT NOT NULL DEFAULT '',
        dns TEXT NOT NULL DEFAULT '',
        dhcp_start TEXT NOT NULL DEFAULT '',
        dhcp_end TEXT NOT NULL DEFAULT '',
        description TEXT NOT NULL DEFAULT '');
    CREATE TABLE ip_addresses(
        id INTEGER PRIMARY KEY,
        profile_id INTEGER NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
        device_id INTEGER REFERENCES devices(id) ON DELETE CASCADE,
        interface_id INTEGER REFERENCES interfaces(id) ON DELETE SET NULL,
        address TEXT NOT NULL,
        kind TEXT NOT NULL DEFAULT 'static',
        note TEXT NOT NULL DEFAULT '');
    CREATE INDEX ip_profile ON ip_addresses(profile_id);
    CREATE TABLE port_vlans(
        interface_id INTEGER NOT NULL REFERENCES interfaces(id) ON DELETE CASCADE,
        vlan_id INTEGER NOT NULL REFERENCES vlans(id) ON DELETE CASCADE,
        tagged INTEGER NOT NULL DEFAULT 0,
        PRIMARY KEY(interface_id, vlan_id));
    """,
    # 3: Netzscan, Erkennung, Aufträge für den Hintergrunddienst
    """
    ALTER TABLE devices ADD COLUMN online INTEGER;
    ALTER TABLE devices ADD COLUMN last_seen TEXT;
    CREATE TABLE jobs(
        id INTEGER PRIMARY KEY,
        profile_id INTEGER REFERENCES profiles(id) ON DELETE CASCADE,
        kind TEXT NOT NULL,
        params TEXT NOT NULL DEFAULT '{}',
        status TEXT NOT NULL DEFAULT 'queued' CHECK(status IN ('queued', 'running', 'done', 'error')),
        progress INTEGER NOT NULL DEFAULT 0,
        message TEXT NOT NULL DEFAULT '',
        result TEXT NOT NULL DEFAULT '{}',
        user_id INTEGER,
        created TEXT NOT NULL,
        started TEXT,
        finished TEXT);
    CREATE INDEX jobs_status ON jobs(status);
    CREATE TABLE observations(
        id INTEGER PRIMARY KEY,
        profile_id INTEGER NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
        job_id INTEGER REFERENCES jobs(id) ON DELETE CASCADE,
        device_id INTEGER REFERENCES devices(id) ON DELETE SET NULL,
        ip TEXT NOT NULL DEFAULT '',
        mac TEXT NOT NULL DEFAULT '',
        data TEXT NOT NULL DEFAULT '{}',
        seen TEXT NOT NULL);
    CREATE INDEX observations_profile ON observations(profile_id, seen);
    CREATE INDEX observations_device ON observations(device_id);
    CREATE TABLE status_events(
        id INTEGER PRIMARY KEY,
        device_id INTEGER NOT NULL REFERENCES devices(id) ON DELETE CASCADE,
        ts TEXT NOT NULL,
        online INTEGER NOT NULL,
        source TEXT NOT NULL DEFAULT 'scan');
    CREATE INDEX status_events_device ON status_events(device_id, ts);
    CREATE TABLE ident_rules(
        id INTEGER PRIMARY KEY,
        key TEXT NOT NULL UNIQUE,
        label TEXT NOT NULL,
        label_en TEXT NOT NULL DEFAULT '',
        type TEXT NOT NULL DEFAULT 'other',
        cond TEXT NOT NULL DEFAULT '{}',
        weight INTEGER NOT NULL DEFAULT 50,
        custom INTEGER NOT NULL DEFAULT 0);
    """,
    # 4: Herkunft von IP-Adressen; Integrationen (FRITZ!Box, SNMP) und Messwerte
    """
    ALTER TABLE ip_addresses ADD COLUMN source TEXT NOT NULL DEFAULT 'manual';
    CREATE TABLE integrations(
        id INTEGER PRIMARY KEY,
        profile_id INTEGER NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
        driver TEXT NOT NULL,
        name TEXT NOT NULL DEFAULT '',
        host TEXT NOT NULL,
        port INTEGER,
        username TEXT NOT NULL DEFAULT '',
        secret TEXT NOT NULL DEFAULT '',
        options TEXT NOT NULL DEFAULT '{}',
        device_id INTEGER REFERENCES devices(id) ON DELETE SET NULL,
        interval_s INTEGER NOT NULL DEFAULT 60,
        enabled INTEGER NOT NULL DEFAULT 1,
        state TEXT NOT NULL DEFAULT '{}',
        last_poll TEXT,
        last_ok TEXT,
        last_error TEXT NOT NULL DEFAULT '',
        created TEXT NOT NULL);
    CREATE TABLE series(
        id INTEGER PRIMARY KEY,
        profile_id INTEGER NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
        key TEXT NOT NULL,
        unit TEXT NOT NULL DEFAULT '',
        UNIQUE(profile_id, key));
    CREATE TABLE metrics(
        series_id INTEGER NOT NULL REFERENCES series(id) ON DELETE CASCADE,
        ts INTEGER NOT NULL,
        value REAL NOT NULL);
    CREATE INDEX metrics_series_ts ON metrics(series_id, ts);
    UPDATE ip_addresses SET source='scan' WHERE device_id IN (SELECT id FROM devices WHERE status<>'confirmed')
        OR id IN (SELECT a.id FROM ip_addresses a JOIN observations o ON o.device_id = a.device_id AND o.ip = a.address);
    """,
    # 5: Ereignisse (Gerät offline/online, neues Gerät) für Benachrichtigungen, z. B. an Home Assistant
    """
    CREATE TABLE events(
        id INTEGER PRIMARY KEY,
        profile_id INTEGER NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
        ts TEXT NOT NULL,
        kind TEXT NOT NULL,
        device_id INTEGER REFERENCES devices(id) ON DELETE SET NULL,
        data TEXT NOT NULL DEFAULT '{}',
        delivered TEXT NOT NULL DEFAULT '');
    CREATE INDEX events_profile ON events(profile_id, id);
    """,
    # 6: Konfigurations-Backups von Geräten (Datei verschlüsselt unter DATA/configs)
    """
    CREATE TABLE config_backups(
        id INTEGER PRIMARY KEY,
        profile_id INTEGER NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
        device_id INTEGER REFERENCES devices(id) ON DELETE SET NULL,
        integration_id INTEGER REFERENCES integrations(id) ON DELETE SET NULL,
        created TEXT NOT NULL,
        kind TEXT NOT NULL,
        filename TEXT NOT NULL,
        size INTEGER NOT NULL,
        sha256 TEXT NOT NULL,
        is_text INTEGER NOT NULL DEFAULT 0,
        note TEXT NOT NULL DEFAULT '');
    CREATE INDEX config_backups_device ON config_backups(device_id, id);
    """,
    # 7: von Hand verschobene Knoten der Topologie (je Profil, Schlüssel = Knoten-ID wie "d12", "g3:wlan", "internet")
    """
    CREATE TABLE topo_positions(
        profile_id INTEGER NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
        node TEXT NOT NULL,
        x REAL NOT NULL,
        y REAL NOT NULL,
        PRIMARY KEY(profile_id, node));
    """,
    # 8: Schaltaktionen (WLAN, Internetzugang, Switch-Port, PoE, VM) mit optionalem automatischen Zurückschalten
    """
    CREATE TABLE actions(
        id INTEGER PRIMARY KEY,
        profile_id INTEGER NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
        device_id INTEGER REFERENCES devices(id) ON DELETE SET NULL,
        integration_id INTEGER REFERENCES integrations(id) ON DELETE SET NULL,
        user_id INTEGER,
        kind TEXT NOT NULL,
        params TEXT NOT NULL DEFAULT '{}',
        label TEXT NOT NULL DEFAULT '',
        status TEXT NOT NULL,
        message TEXT NOT NULL DEFAULT '',
        created TEXT NOT NULL,
        undo_at TEXT,
        undone TEXT,
        undo_result TEXT);
    CREATE INDEX actions_profile ON actions(profile_id, id);
    """,
    # 9: Zeitpläne für Aktionen und Quarantäne für neue Geräte
    """
    CREATE TABLE schedules(
        id INTEGER PRIMARY KEY,
        profile_id INTEGER NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
        device_id INTEGER REFERENCES devices(id) ON DELETE CASCADE,
        integration_id INTEGER REFERENCES integrations(id) ON DELETE CASCADE,
        kind TEXT NOT NULL,
        params TEXT NOT NULL DEFAULT '{}',
        label TEXT NOT NULL DEFAULT '',
        port INTEGER NOT NULL DEFAULT 0,
        days TEXT NOT NULL,
        start TEXT NOT NULL,
        end_time TEXT,
        enabled INTEGER NOT NULL DEFAULT 1,
        created TEXT NOT NULL,
        created_by INTEGER,
        last_check TEXT,
        last_run TEXT,
        last_result TEXT);
    CREATE TABLE quarantine(
        id INTEGER PRIMARY KEY,
        profile_id INTEGER NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
        device_id INTEGER REFERENCES devices(id) ON DELETE SET NULL,
        integration_id INTEGER REFERENCES integrations(id) ON DELETE SET NULL,
        ip TEXT NOT NULL,
        mac TEXT NOT NULL DEFAULT '',
        name TEXT NOT NULL DEFAULT '',
        status TEXT NOT NULL,
        since TEXT NOT NULL,
        released TEXT,
        message TEXT NOT NULL DEFAULT '');
    CREATE INDEX quarantine_profile ON quarantine(profile_id, status);
    """,
    # 10: Änderungsverlauf (Schnappschüsse je Gerät ohne Fremdschlüssel, damit Löschungen erkennbar bleiben)
    """
    CREATE TABLE changes(
        id INTEGER PRIMARY KEY,
        profile_id INTEGER NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
        device_id INTEGER REFERENCES devices(id) ON DELETE SET NULL,
        ts TEXT NOT NULL,
        kind TEXT NOT NULL,
        field TEXT NOT NULL DEFAULT '',
        old TEXT NOT NULL DEFAULT '',
        new TEXT NOT NULL DEFAULT '',
        source TEXT NOT NULL DEFAULT '',
        user_id INTEGER,
        detail TEXT NOT NULL DEFAULT '{}');
    CREATE INDEX changes_profile ON changes(profile_id, ts);
    CREATE INDEX changes_device ON changes(device_id, ts);
    CREATE TABLE device_snapshots(
        device_id INTEGER PRIMARY KEY,
        profile_id INTEGER NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
        data TEXT NOT NULL);
    """,
    # Verbindungen: wann die Quelle sie zuletzt bestätigt hat (Vorrang genauerer Quellen); wer ein Gerät zuletzt online sah
    """
    ALTER TABLE links ADD COLUMN confirmed REAL NOT NULL DEFAULT 0;
    CREATE TABLE device_seen(
        device_id INTEGER NOT NULL REFERENCES devices(id) ON DELETE CASCADE,
        source TEXT NOT NULL,
        ts REAL NOT NULL,
        PRIMARY KEY(device_id, source));
    """,
    # Geschwindigkeitsmessungen (Internet-Speedtest, iperf3) – dauerhaft, unabhängig von den kurzlebigen Messwerten
    """
    CREATE TABLE speedtests(
        id INTEGER PRIMARY KEY,
        profile_id INTEGER NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
        kind TEXT NOT NULL,
        device_id INTEGER REFERENCES devices(id) ON DELETE CASCADE,
        ts TEXT NOT NULL,
        down_bps REAL, up_bps REAL, ping_ms REAL, jitter_ms REAL,
        server TEXT NOT NULL DEFAULT '',
        detail TEXT NOT NULL DEFAULT '{}',
        scheduled INTEGER NOT NULL DEFAULT 0);
    CREATE INDEX speedtests_profile ON speedtests(profile_id, kind, ts);
    """,
    # Zweiter Faktor (TOTP) und Sitzungsverwaltung
    """
    ALTER TABLE users ADD COLUMN totp_secret TEXT NOT NULL DEFAULT '';
    ALTER TABLE users ADD COLUMN totp_pending TEXT NOT NULL DEFAULT '';
    ALTER TABLE users ADD COLUMN totp_last INTEGER NOT NULL DEFAULT 0;
    ALTER TABLE users ADD COLUMN recovery TEXT NOT NULL DEFAULT '[]';
    ALTER TABLE sessions ADD COLUMN ip TEXT NOT NULL DEFAULT '';
    ALTER TABLE sessions ADD COLUMN user_agent TEXT NOT NULL DEFAULT '';
    ALTER TABLE sessions ADD COLUMN last_seen REAL NOT NULL DEFAULT 0;
    CREATE TABLE login_tickets(
        token_hash TEXT PRIMARY KEY,
        user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
        expires REAL NOT NULL,
        tries INTEGER NOT NULL DEFAULT 0);
    """,
    # Benachrichtigungen (E-Mail, ntfy): bis zu welchem Ereignis schon verschickt
    """
    CREATE TABLE notify_state(
        profile_id INTEGER PRIMARY KEY REFERENCES profiles(id) ON DELETE CASCADE,
        last_id INTEGER NOT NULL DEFAULT 0,
        last_sent REAL NOT NULL DEFAULT 0,
        last_error TEXT NOT NULL DEFAULT '');
    """,
    # Wachliste: beobachtete Geräte, Alarm bis zum Quittieren (ack_* = letzte schon gesehene Änderung/Statuswechsel)
    """
    CREATE TABLE watch(
        device_id INTEGER PRIMARY KEY REFERENCES devices(id) ON DELETE CASCADE,
        profile_id INTEGER NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
        created TEXT NOT NULL,
        ack TEXT NOT NULL,
        ack_change INTEGER NOT NULL DEFAULT 0,
        ack_status INTEGER NOT NULL DEFAULT 0,
        note TEXT NOT NULL DEFAULT '');
    CREATE INDEX watch_profile ON watch(profile_id);
    """,
    # Kabel und Patchpanels: Patchfelder/Dosen und Kabelwege (Switch-Port – Patchfeld – Dose – Gerät, mit Kabelnummern)
    """
    CREATE TABLE patch_panels(
        id INTEGER PRIMARY KEY,
        profile_id INTEGER NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
        kind TEXT NOT NULL DEFAULT 'panel' CHECK(kind IN ('panel', 'outlet')),
        name TEXT NOT NULL,
        location_id INTEGER REFERENCES locations(id) ON DELETE SET NULL,
        ports INTEGER NOT NULL DEFAULT 24,
        note TEXT NOT NULL DEFAULT '',
        created TEXT NOT NULL);
    CREATE INDEX patch_panels_profile ON patch_panels(profile_id);
    CREATE TABLE cable_runs(
        id INTEGER PRIMARY KEY,
        profile_id INTEGER NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
        switch_id INTEGER REFERENCES devices(id) ON DELETE SET NULL,
        switch_port INTEGER,
        panel_id INTEGER REFERENCES patch_panels(id) ON DELETE SET NULL,
        panel_port INTEGER,
        outlet_id INTEGER REFERENCES patch_panels(id) ON DELETE SET NULL,
        outlet_port INTEGER,
        device_id INTEGER REFERENCES devices(id) ON DELETE SET NULL,
        cable_a TEXT NOT NULL DEFAULT '',
        cable_b TEXT NOT NULL DEFAULT '',
        cable_c TEXT NOT NULL DEFAULT '',
        note TEXT NOT NULL DEFAULT '',
        updated TEXT NOT NULL);
    CREATE INDEX cable_runs_profile ON cable_runs(profile_id);
    """,
    # VLAN-Plan: Farbe und „nur geplant“ je VLAN, Herkunft der produktiven Zuordnung, geplante Zuordnung
    """
    ALTER TABLE vlans ADD COLUMN color TEXT NOT NULL DEFAULT '';
    ALTER TABLE vlans ADD COLUMN planned INTEGER NOT NULL DEFAULT 0;
    ALTER TABLE port_vlans ADD COLUMN source TEXT NOT NULL DEFAULT 'manual';
    CREATE TABLE port_vlans_plan(
        interface_id INTEGER NOT NULL REFERENCES interfaces(id) ON DELETE CASCADE,
        vlan_id INTEGER NOT NULL REFERENCES vlans(id) ON DELETE CASCADE,
        tagged INTEGER NOT NULL DEFAULT 0,
        PRIMARY KEY(interface_id, vlan_id));
    """,
    # Anmeldung über OIDC: Verknüpfung „issuer|sub“ je Konto, laufende Anmeldungen (state nur als Hash)
    """
    ALTER TABLE users ADD COLUMN oidc_sub TEXT NOT NULL DEFAULT '';
    CREATE INDEX users_oidc ON users(oidc_sub);
    CREATE TABLE oidc_states(
        state_hash TEXT PRIMARY KEY,
        nonce TEXT NOT NULL,
        verifier TEXT NOT NULL,
        redirect_uri TEXT NOT NULL,
        next TEXT NOT NULL DEFAULT '',
        link_user INTEGER REFERENCES users(id) ON DELETE CASCADE,
        bind_hash TEXT NOT NULL,
        created REAL NOT NULL);
    """,
    # Grundriss/Raumplan und Rack-Ansicht: Art des Standorts (Bereich oder Rack), Grundriss-Bild, Platzierungen, Rack-Belegung
    """
    ALTER TABLE locations ADD COLUMN kind TEXT NOT NULL DEFAULT 'area';
    ALTER TABLE locations ADD COLUMN rack_units INTEGER NOT NULL DEFAULT 0;
    ALTER TABLE locations ADD COLUMN plan TEXT NOT NULL DEFAULT '{}';
    CREATE TABLE location_images(
        location_id INTEGER PRIMARY KEY REFERENCES locations(id) ON DELETE CASCADE,
        mime TEXT NOT NULL,
        data BLOB NOT NULL,
        updated TEXT NOT NULL);
    CREATE TABLE plan_items(
        id INTEGER PRIMARY KEY,
        profile_id INTEGER NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
        location_id INTEGER NOT NULL REFERENCES locations(id) ON DELETE CASCADE,
        kind TEXT NOT NULL CHECK(kind IN ('device', 'panel', 'room')),
        ref_id INTEGER NOT NULL,
        x REAL NOT NULL, y REAL NOT NULL, w REAL NOT NULL DEFAULT 0, h REAL NOT NULL DEFAULT 0,
        UNIQUE(location_id, kind, ref_id));
    CREATE TABLE rack_items(
        id INTEGER PRIMARY KEY,
        profile_id INTEGER NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
        location_id INTEGER NOT NULL REFERENCES locations(id) ON DELETE CASCADE,
        kind TEXT NOT NULL CHECK(kind IN ('device', 'panel', 'other')),
        ref_id INTEGER,
        u INTEGER NOT NULL,
        height INTEGER NOT NULL DEFAULT 1,
        label TEXT NOT NULL DEFAULT '');
    CREATE INDEX rack_items_loc ON rack_items(location_id);
    """,
    # Eigene Gruppen in der Topologie (z. B. „IoT“, „Kameras“); ein Gerät gehört zu höchstens einer Gruppe
    """
    CREATE TABLE topo_groups(
        id INTEGER PRIMARY KEY,
        profile_id INTEGER NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
        name TEXT NOT NULL,
        color TEXT NOT NULL DEFAULT '');
    CREATE TABLE topo_group_members(
        device_id INTEGER PRIMARY KEY REFERENCES devices(id) ON DELETE CASCADE,
        group_id INTEGER NOT NULL REFERENCES topo_groups(id) ON DELETE CASCADE);
    CREATE INDEX topo_group_members_group ON topo_group_members(group_id);
    """,
    # API-Tokens für Skripte und andere Programme (REST-API); gespeichert wird nur der Hash
    """
    CREATE TABLE api_tokens(
        id INTEGER PRIMARY KEY,
        user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
        name TEXT NOT NULL,
        token_hash TEXT NOT NULL UNIQUE,
        prefix TEXT NOT NULL,
        scope TEXT NOT NULL CHECK(scope IN ('read', 'write')),
        profile_id INTEGER REFERENCES profiles(id) ON DELETE CASCADE,
        created REAL NOT NULL,
        expires REAL,
        last_used REAL,
        last_ip TEXT NOT NULL DEFAULT '');
    CREATE INDEX api_tokens_user ON api_tokens(user_id);
    """,
    # Sicherheits-Check: Punktzahl je Tag (Verlauf über Monate)
    """
    CREATE TABLE security_scores(
        profile_id INTEGER NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
        day TEXT NOT NULL,
        score INTEGER NOT NULL,
        high INTEGER NOT NULL DEFAULT 0,
        medium INTEGER NOT NULL DEFAULT 0,
        low INTEGER NOT NULL DEFAULT 0,
        PRIMARY KEY(profile_id, day));
    """,
    # Doppelte IP-/MAC-Adressen live erkennen: wer hat welche IP gerade beansprucht (Netzscan, Router-Listen)
    """
    CREATE TABLE ip_claims(
        profile_id INTEGER NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
        ip TEXT NOT NULL,
        mac TEXT NOT NULL,
        source TEXT NOT NULL DEFAULT '',
        device_id INTEGER REFERENCES devices(id) ON DELETE SET NULL,
        first_seen REAL NOT NULL,
        last_seen REAL NOT NULL,
        PRIMARY KEY(profile_id, ip, mac));
    CREATE INDEX ip_claims_seen ON ip_claims(profile_id, last_seen);
    """,
    # Verfügbarkeitsbericht: Antwortzeit je Gerät und Tag (die Rohwerte bleiben nur wenige Tage)
    """
    CREATE TABLE rtt_daily(
        profile_id INTEGER NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
        device_id INTEGER NOT NULL REFERENCES devices(id) ON DELETE CASCADE,
        day TEXT NOT NULL,
        avg REAL NOT NULL,
        max REAL NOT NULL,
        n INTEGER NOT NULL,
        PRIMARY KEY(device_id, day));
    CREATE INDEX rtt_daily_profile ON rtt_daily(profile_id, day);
    """,
    # Dienst-Prüfungen je Gerät (HTTP, HTTPS, TCP) mit TLS-Ablauf; Wechsel up/down für die Verfügbarkeit
    """
    CREATE TABLE service_checks(
        id INTEGER PRIMARY KEY,
        profile_id INTEGER NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
        device_id INTEGER NOT NULL REFERENCES devices(id) ON DELETE CASCADE,
        name TEXT NOT NULL DEFAULT '',
        kind TEXT NOT NULL,
        host TEXT NOT NULL DEFAULT '',
        port INTEGER NOT NULL,
        path TEXT NOT NULL DEFAULT '/',
        expect TEXT NOT NULL DEFAULT '',
        keyword TEXT NOT NULL DEFAULT '',
        verify_tls INTEGER NOT NULL DEFAULT 0,
        interval_s INTEGER NOT NULL DEFAULT 60,
        enabled INTEGER NOT NULL DEFAULT 1,
        created TEXT NOT NULL,
        status TEXT, since TEXT, fails INTEGER NOT NULL DEFAULT 0,
        last_ts REAL, last_ms REAL, last_code INTEGER, last_error TEXT NOT NULL DEFAULT '',
        cert_expires TEXT, cert_subject TEXT NOT NULL DEFAULT '', cert_warned TEXT);
    CREATE INDEX service_checks_device ON service_checks(device_id);
    CREATE TABLE check_events(
        check_id INTEGER NOT NULL REFERENCES service_checks(id) ON DELETE CASCADE,
        ts TEXT NOT NULL,
        ok INTEGER NOT NULL);
    CREATE INDEX check_events_check ON check_events(check_id, ts);
    """,
    # Passive DHCP-Erkennung: zuletzt gesehene DHCP-Anfragen je Profil und MAC mit Fingerprint
    """
    CREATE TABLE dhcp_seen(
        profile_id INTEGER NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
        mac TEXT NOT NULL,
        first_seen REAL NOT NULL,
        last_seen REAL NOT NULL,
        count INTEGER NOT NULL DEFAULT 1,
        ip TEXT NOT NULL DEFAULT '',
        hostname TEXT NOT NULL DEFAULT '',
        vendor TEXT NOT NULL DEFAULT '',
        prl TEXT NOT NULL DEFAULT '',
        os TEXT NOT NULL DEFAULT '',
        type TEXT,
        confidence INTEGER NOT NULL DEFAULT 0,
        msg TEXT NOT NULL DEFAULT '',
        PRIMARY KEY(profile_id, mac));
    """,
    # Regeln: Auslöser (Gerät offline / Dienst-Prüfung gestört) -> Aktion, mit Bremsen
    """
    CREATE TABLE rules(
        id INTEGER PRIMARY KEY,
        profile_id INTEGER NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
        trigger TEXT NOT NULL,
        trigger_device_id INTEGER NOT NULL REFERENCES devices(id) ON DELETE CASCADE,
        check_id INTEGER REFERENCES service_checks(id) ON DELETE CASCADE,
        delay_min INTEGER NOT NULL DEFAULT 3,
        device_id INTEGER NOT NULL REFERENCES devices(id) ON DELETE CASCADE,
        integration_id INTEGER REFERENCES integrations(id) ON DELETE CASCADE,
        kind TEXT NOT NULL,
        params TEXT NOT NULL DEFAULT '{}',
        label TEXT NOT NULL DEFAULT '',
        port INTEGER NOT NULL DEFAULT 0,
        cooldown_min INTEGER NOT NULL DEFAULT 30,
        max_per_day INTEGER NOT NULL DEFAULT 3,
        enabled INTEGER NOT NULL DEFAULT 1,
        created TEXT NOT NULL,
        created_by INTEGER,
        state TEXT NOT NULL DEFAULT 'ok',
        fired_for TEXT,
        last_run TEXT,
        last_result TEXT,
        runs_today INTEGER NOT NULL DEFAULT 0,
        runs_day TEXT);
    CREATE INDEX rules_profile ON rules(profile_id);
    """,
    # Regeln für neue Geräte (Hersteller, Name, MAC, Netz … -> Art, Standort, Tags, Gruppe, Quarantäne)
    """
    CREATE TABLE device_rules(
        id INTEGER PRIMARY KEY,
        profile_id INTEGER NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
        name TEXT NOT NULL DEFAULT '',
        position INTEGER NOT NULL DEFAULT 0,
        cond TEXT NOT NULL DEFAULT '{}',
        act TEXT NOT NULL DEFAULT '{}',
        enabled INTEGER NOT NULL DEFAULT 1,
        created TEXT NOT NULL,
        hits INTEGER NOT NULL DEFAULT 0,
        last_hit TEXT);
    CREATE INDEX device_rules_profile ON device_rules(profile_id, position);
    """,
    # Integrationen parallel abfragen: laufende Abfrage (Beginn, Quelle) und Dauer der letzten
    """
    ALTER TABLE integrations ADD COLUMN poll_started REAL;
    ALTER TABLE integrations ADD COLUMN poll_by TEXT NOT NULL DEFAULT '';
    ALTER TABLE integrations ADD COLUMN poll_ms INTEGER;
    ALTER TABLE integrations ADD COLUMN hung_since REAL;
    """,
    # Auffälligkeiten: gelernte Normalwerte je Messreihe/Stunde, Funde, Merkposten
    """
    CREATE TABLE anomaly_base(
        profile_id INTEGER NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
        key TEXT NOT NULL,
        slot INTEGER NOT NULL,
        n INTEGER NOT NULL DEFAULT 0,
        mean REAL NOT NULL DEFAULT 0,
        var REAL NOT NULL DEFAULT 0,
        updated REAL NOT NULL DEFAULT 0,
        PRIMARY KEY(profile_id, key, slot));
    CREATE TABLE anomalies(
        id INTEGER PRIMARY KEY,
        profile_id INTEGER NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
        kind TEXT NOT NULL,
        key TEXT NOT NULL,
        device_id INTEGER REFERENCES devices(id) ON DELETE CASCADE,
        first_ts REAL NOT NULL,
        last_ts REAL NOT NULL,
        closed_ts REAL,
        value REAL,
        expected REAL,
        upper REAL,
        unit TEXT NOT NULL DEFAULT '',
        detail TEXT NOT NULL DEFAULT '{}',
        status TEXT NOT NULL DEFAULT 'pending',
        hits INTEGER NOT NULL DEFAULT 1);
    CREATE INDEX anomalies_profile ON anomalies(profile_id, status, last_ts);
    CREATE TABLE anomaly_seen(
        profile_id INTEGER NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
        key TEXT NOT NULL,
        value TEXT NOT NULL,
        PRIMARY KEY(profile_id, key));
    """,
    # Link Aggregation (LACP/statisch): weitere Leitungen einer Verbindung hängen an der Hauptleitung (lag_of)
    """
    ALTER TABLE links ADD COLUMN lag_of INTEGER REFERENCES links(id) ON DELETE CASCADE;
    ALTER TABLE links ADD COLUMN lag TEXT NOT NULL DEFAULT '';
    CREATE INDEX links_lag ON links(lag_of);
    """,
    # alte Verbindungen ohne Zeitstempel: ab jetzt 7 Tage Frist, bevor ihre Ports freigegeben werden
    """
    UPDATE links SET confirmed=CAST(strftime('%s','now') AS REAL) WHERE COALESCE(confirmed, 0)=0 AND source<>'manual';
    """,
    # Darstellung je Benutzer ('' = Standard „HUD“)
    """
    ALTER TABLE users ADD COLUMN theme TEXT NOT NULL DEFAULT '';
    """,
    # letzter Online/Offline-Stand je Gerät nach dem Löschen des Verlaufs: bleibt für die Verfügbarkeit, steht aber nicht mehr im Verlauf
    """
    ALTER TABLE status_events ADD COLUMN baseline INTEGER NOT NULL DEFAULT 0;
    """,
    # Profilbild: Bild in eigener Tabelle (bleibt aus Listenabfragen heraus), profiles.photo = Stand (für Cache/URL)
    """
    CREATE TABLE profile_photos(
        profile_id INTEGER PRIMARY KEY REFERENCES profiles(id) ON DELETE CASCADE,
        mime TEXT NOT NULL,
        data BLOB NOT NULL);
    ALTER TABLE profiles ADD COLUMN photo TEXT NOT NULL DEFAULT '';
    """,
    # Passkeys (WebAuthn): öffentliche Schlüssel je Konto, kurzlebige Challenges, zufällige Benutzerkennung für den Authenticator
    """
    CREATE TABLE passkeys(
        id INTEGER PRIMARY KEY,
        user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
        cred_id TEXT NOT NULL UNIQUE,
        public_key BLOB NOT NULL,
        sign_count INTEGER NOT NULL DEFAULT 0,
        name TEXT NOT NULL DEFAULT '',
        rp_id TEXT NOT NULL DEFAULT '',
        transports TEXT NOT NULL DEFAULT '',
        created TEXT NOT NULL,
        last_used TEXT);
    CREATE INDEX passkeys_user ON passkeys(user_id);
    CREATE TABLE webauthn_challenges(
        id TEXT PRIMARY KEY,
        user_id INTEGER,
        kind TEXT NOT NULL,
        challenge TEXT NOT NULL,
        expires REAL NOT NULL);
    ALTER TABLE users ADD COLUMN webauthn_handle TEXT NOT NULL DEFAULT '';
    """,
    # VLANs, die nur für die Planung angelegt wurden (früher auch ohne „geplant“-Kennzeichen), aus IPAM heraushalten
    """
    UPDATE vlans SET planned=1 WHERE planned=0 AND vid<>1
      AND json_extract((SELECT settings FROM profiles p WHERE p.id=vlans.profile_id), '$.vlan_plan') IS NOT NULL
      AND id NOT IN (SELECT vlan_id FROM port_vlans)
      AND description NOT LIKE 'vom Switch gelesen%' AND description NOT LIKE 'aus % gelesen';
    """,
    # Rack: halbe Breite (links/rechts), z. B. Mini-PCs nebeneinander auf einer Ablage
    """
    ALTER TABLE rack_items ADD COLUMN side TEXT NOT NULL DEFAULT '';
    """,
    # Patchfeld: Anordnung der Ports (0 automatisch, 1 alle nebeneinander, 2 zwei Reihen)
    """
    ALTER TABLE patch_panels ADD COLUMN rows INTEGER NOT NULL DEFAULT 0;
    """,
    # Weltkarte: Zugriffe auf díktyo je Absender (zusammengefasst, 30 Tage)
    """
    CREATE TABLE access_sources(
        ip TEXT NOT NULL,
        kind TEXT NOT NULL,
        agent TEXT NOT NULL DEFAULT '',
        cc TEXT NOT NULL DEFAULT '',
        hits INTEGER NOT NULL DEFAULT 0,
        fails INTEGER NOT NULL DEFAULT 0,
        first REAL NOT NULL,
        last REAL NOT NULL,
        PRIMARY KEY(ip, kind, agent));
    """,
]


def connect():
    con = sqlite3.connect(DB_PATH, timeout=15)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys=ON")
    return con


@contextlib.contextmanager
def db():
    con = connect()
    try:
        yield con
        con.commit()
    except BaseException:
        con.rollback()
        raise
    finally:
        con.close()


def migrate():
    # Web-App und Hintergrunddienst starten gleichzeitig: nur einer darf migrieren.
    with open(DATA / ".migrate.lock", "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        _migrate()
        from . import catalog
        con = connect()
        try:
            catalog.network_ports_once(con)
            con.commit()
        finally:
            con.close()


def _migrate():
    con = connect()
    try:
        con.execute("PRAGMA journal_mode=WAL")
        have = con.execute("PRAGMA user_version").fetchone()[0]
        for n, sql in enumerate(MIGRATIONS[have:], start=have + 1):
            con.executescript(f"BEGIN;\n{sql}\nPRAGMA user_version={n};\nCOMMIT;")
    finally:
        con.close()


def now():
    """Ortszeit mit Zeitzonen-Angabe, damit der Browser sie richtig umrechnet (der Container läuft oft in UTC)."""
    return datetime.datetime.now().astimezone().isoformat(timespec="seconds")


def parse_ts(s):
    d = datetime.datetime.fromisoformat(s)
    return d if d.tzinfo else d.astimezone()


def get_setting(c, key, default=None):
    r = c.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
    return json.loads(r["value"]) if r else default


def set_setting(c, key, value):
    c.execute("INSERT INTO settings(key, value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
              (key, json.dumps(value, ensure_ascii=False)))


def audit(c, action, user_id=None, profile_id=None, detail=None):
    c.execute("INSERT INTO audit_log(ts, user_id, profile_id, action, detail) VALUES(?,?,?,?,?)",
              (now(), user_id, profile_id, action, json.dumps(detail, ensure_ascii=False) if detail is not None else None))
