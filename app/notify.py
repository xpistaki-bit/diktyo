"""Benachrichtigungen per E-Mail und ntfy – unabhängig von Home Assistant.

Quelle sind die Ereignisse (Tabelle events). Der Hintergrunddienst bündelt neue Ereignisse eines Profils höchstens
einmal pro Minute (BATCH_S) zu einer Nachricht je Kanal. Was schon verschickt ist, merkt notify_state.last_id; beim
Einschalten zählen nur Ereignisse ab dann. Einstellungen je Profil unter settings["notify"], das ntfy-Token verschlüsselt.
"""
import json
import time

import httpx

from . import mailer, security
from .db import db

BATCH_S = 60
MAX_LINES = 25
KINDS = {  # Art -> (deutsch, englisch, ntfy-Priorität, ntfy-Tag)
    "device_offline": ("{name} ist offline", "{name} is offline", 4, "red_circle"),
    "device_online": ("{name} ist wieder online", "{name} is back online", 2, "green_circle"),
    "new_device": ("Neues Gerät: {name} {ip}", "New device: {name} {ip}", 3, "new"),
    "quarantined": ("In Quarantäne: {name} {ip}", "Quarantined: {name} {ip}", 4, "no_entry"),
    "firmware_update": ("Firmware-Update für {name}: {installed} → {latest}", "Firmware update for {name}: {installed} → {latest}", 2, "arrow_up"),
    "action_undo_failed": ("Zurückschalten fehlgeschlagen: {label} – {message}", "Undo failed: {label} – {message}", 5, "warning"),
    "schedule_failed": ("Zeitplan fehlgeschlagen: {label} – {message}", "Schedule failed: {label} – {message}", 4, "warning"),
    "speed_slow": ("Internet langsam: ↓ {down} (Leitung ↓ {line})", "Internet slow: ↓ {down} (line ↓ {line})", 3, "turtle"),
    "backup_failed": ("Konfigurations-Backup fehlgeschlagen: {name} – {message}", "Configuration backup failed: {name} – {message}", 3, "floppy_disk"),
    "integration_failed": ("Integration gestört: {name} – {message}", "Integration failing: {name} – {message}", 3, "warning"),
    "line_degraded": ("Leitung: {name} – {msg_de}", "Line: {name} – {msg_en}", 3, "chart_with_downwards_trend"),
    "port_forward_new": ("Neue Portfreigabe: {proto} {ext} → {target} {desc} ({name})", "New port forward: {proto} {ext} → {target} {desc} ({name})", 4, "door"),
    "watch_change": ("Wachliste: {name} – {label_de} {old} → {new}", "Watchlist: {name} – {label_en} {old} → {new}", 5, "rotating_light"),
    "security_finding": ("Sicherheits-Check: {title_de}", "Security check: {title_en}", 4, "shield"),
    "ip_conflict": ("IP-Konflikt: {ip} – {who}", "IP conflict: {ip} – {who}", 5, "warning"),
    "mac_conflict": ("Doppelte MAC-Adresse: {mac} – {who}", "Duplicate MAC address: {mac} – {who}", 4, "warning"),
    "check_down": ("Dienst gestört: {name} – {error}", "Service down: {name} – {error}", 4, "red_circle"),
    "check_up": ("Dienst wieder erreichbar: {name}", "Service back up: {name}", 3, "green_circle"),
    "vpn_key_expiring": ("{service}: Schlüssel von {name} läuft in {days} Tagen ab", "{service}: key of {name} expires in {days} days", 4, "key"),
    "vpn_link": ("{service}-Standort {name}: {text_de}", "{service} site {name}: {text_en}", 4, "link"),
    "nas_problem": ("NAS {name}: {text}", "NAS {name}: {text}", 4, "floppy_disk"),
    "supply_low": ("Drucker {name}: {supply} nur noch {level} %", "Printer {name}: {supply} only {level} % left", 3, "printer"),
    "ups_power": ("USV {name}: {text_de}", "UPS {name}: {text_en}", 5, "battery"),
    "rule_fired": ("Regel ausgelöst: {name} {what} → {label}: {message}", "Rule fired: {name} {what} → {label}: {message}", 4, "robot"),
    "net_quality": ("Verbindungsqualität: {target} – {loss} % Verlust, {rtt} ms", "Connection quality: {target} – {loss} % loss, {rtt} ms", 4, "chart_with_downwards_trend"),
    "anomaly": ("Auffällig: {text_de}", "Unusual: {text_en}", 4, "mag"),
    "cert_expiring": ("Zertifikat läuft ab: {name} – noch {days} Tage (bis {expires})", "Certificate expiring: {name} – {days} days left (until {expires})", 4, "lock"),
}
DEFAULT_KINDS = ["device_offline", "new_device", "quarantined", "action_undo_failed", "schedule_failed", "speed_slow", "backup_failed",
                 "integration_failed", "line_degraded", "port_forward_new", "watch_change", "security_finding", "ip_conflict", "mac_conflict",
                 "check_down", "cert_expiring", "net_quality", "rule_fired", "nas_problem", "vpn_key_expiring", "anomaly", "supply_low", "ups_power", "vpn_link"]
DEFAULTS = dict(email=False, email_to="", ntfy=False, ntfy_url="https://ntfy.sh", ntfy_topic="", ntfy_token="", kinds=DEFAULT_KINDS,
                lang="de", only_infra_offline=False, webhook=False, webhook_url="", webhook_secret="", monthly_report=False, monthly_from="")
SECRETS = ("ntfy_token", "webhook_secret")


class NotifyError(Exception):
    pass


def settings(profile_row, reveal=False):
    s = json.loads(profile_row["settings"] or "{}").get("notify") or {}
    out = {**DEFAULTS, **{k: v for k, v in s.items() if k in DEFAULTS}}
    out["kinds"] = [k for k in out["kinds"] if k in KINDS]
    if s and not s.get("seen_watch") and "watch_change" not in out["kinds"]:  # vor 0.27 gespeichert: Wachliste mit an
        out["kinds"].append("watch_change")
    for k in SECRETS:
        if not reveal:
            out[k] = security.MASK if out[k] else ""
        elif out[k]:
            try:
                out[k] = security.decrypt(out[k])
            except Exception:
                out[k] = ""
    return out


def save_settings(c, profile_row, body):
    st = json.loads(profile_row["settings"] or "{}")
    old = settings(profile_row, reveal=False)
    s = dict(old)
    for k in ("email", "ntfy", "only_infra_offline", "webhook", "monthly_report"):
        if k in body:
            s[k] = bool(body[k])
    if s["monthly_report"] and not old["monthly_report"]:  # erster Bericht für den Monat, in dem er eingeschaltet wurde
        import datetime as _dt
        s["monthly_from"] = _dt.date.today().strftime("%Y-%m")
    for k, n in (("email_to", 300), ("ntfy_url", 200), ("ntfy_topic", 120), ("webhook_url", 500)):
        if k in body:
            s[k] = str(body[k] or "").strip()[:n]
    if body.get("lang") in ("de", "en"):
        s["lang"] = body["lang"]
    if "kinds" in body and isinstance(body["kinds"], list):
        s["kinds"] = [k for k in body["kinds"] if k in KINDS]
    for k in SECRETS:
        raw_old = (st.get("notify") or {}).get(k, "")
        v = body.get(k)
        s[k] = raw_old if v in (None, security.MASK) else (security.encrypt(v) if v else "")
    if s["ntfy_url"] and not s["ntfy_url"].startswith(("http://", "https://")):
        raise NotifyError("ntfy-Server bitte mit http:// oder https:// angeben")
    if s["webhook_url"] and not s["webhook_url"].startswith(("http://", "https://")):
        raise NotifyError("Webhook-Adresse bitte mit http:// oder https:// angeben")
    if s["webhook"] and not s["webhook_url"]:
        raise NotifyError("Webhook-Adresse fehlt")
    was_on = old["email"] or old["ntfy"] or old["webhook"]
    st["notify"] = dict(s, seen_watch=True)
    c.execute("UPDATE profiles SET settings=? WHERE id=?", (json.dumps(st, ensure_ascii=False), profile_row["id"]))
    if (s["email"] or s["ntfy"] or s["webhook"]) and not was_on:  # ab jetzt melden, nicht rückwirkend
        last = c.execute("SELECT COALESCE(MAX(id), 0) FROM events WHERE profile_id=?", (profile_row["id"],)).fetchone()[0]
        c.execute("INSERT INTO notify_state(profile_id, last_id, last_sent) VALUES(?,?,0) "
                  "ON CONFLICT(profile_id) DO UPDATE SET last_id=excluded.last_id", (profile_row["id"], last))
    return settings(c.execute("SELECT * FROM profiles WHERE id=?", (profile_row["id"],)).fetchone())


def _recipients(c, pid, s):
    if s["email_to"].strip():
        return [x.strip() for x in s["email_to"].replace(";", ",").split(",") if "@" in x][:10]
    return [r["email"] for r in c.execute("""SELECT u.email FROM profile_members m JOIN users u ON u.id=m.user_id
                                             WHERE m.profile_id=? AND m.role='owner'""", (pid,))]


def line(kind, data, lang="de"):
    tpl = KINDS[kind][1 if lang == "en" else 0]

    class D(dict):
        def __missing__(self, k):
            return ""
    if lang == "en":  # eingesetzte Meldungen (z. B. Fehler einer Integration) ebenfalls englisch
        from .msg_en import en
        data = {k: en(v) if isinstance(v, str) else v for k, v in data.items()}
    return " ".join(tpl.format_map(D({k: (str(v) if v is not None else "") for k, v in data.items()})).split())


def compose(profile_name, events, lang="de"):
    """-> (Titel, Text, Priorität, Tags)"""
    lines = [line(e["kind"], json.loads(e["data"] or "{}"), lang) for e in events[:MAX_LINES]]
    if len(events) > MAX_LINES:
        lines.append(f"… und {len(events) - MAX_LINES} weitere" if lang != "en" else f"… and {len(events) - MAX_LINES} more")
    prio = max(KINDS[e["kind"]][2] for e in events)
    tags = sorted({KINDS[e["kind"]][3] for e in events})[:5]
    title = f"díktyo · {profile_name}: " + (lines[0] if len(events) == 1 else
                                            (f"{len(events)} Meldungen" if lang != "en" else f"{len(events)} notifications"))
    return title, "\n".join(lines), prio, tags


def send_ntfy(s, title, text, prio=3, tags=()):
    if not s["ntfy_topic"]:
        raise NotifyError("ntfy-Thema fehlt")
    headers = {"Authorization": f"Bearer {s['ntfy_token']}"} if s.get("ntfy_token") else {}
    try:
        # als JSON an die Server-Adresse: Umlaute im Titel kommen so sicher an (HTTP-Header wären nur Latin-1)
        r = httpx.post(s["ntfy_url"].rstrip("/") + "/", json=dict(topic=s["ntfy_topic"], title=title, message=text, priority=prio, tags=list(tags)),
                       headers=headers, timeout=10)
    except httpx.HTTPError as ex:
        raise NotifyError(f"ntfy nicht erreichbar: {ex}")
    if r.status_code >= 400:
        raise NotifyError(f"ntfy meldet HTTP {r.status_code}: {r.text[:120]}")


def webhook_payload(profile_id, profile_name, events, title, text, prio, lang="de"):
    """JSON für den Webhook: Zusammenfassung wie bei ntfy plus jedes Ereignis mit Art, Zeit, Gerät, Text und Rohdaten."""
    from .version import VERSION
    return dict(source="diktyo", version=VERSION, profile=dict(id=profile_id, name=profile_name), title=title, text=text, priority=prio,
                events=[dict(id=e["id"], ts=e["ts"], kind=e["kind"], device_id=e["device_id"],
                             message=line(e["kind"], json.loads(e["data"] or "{}"), lang), data=json.loads(e["data"] or "{}")) for e in events])


def send_webhook(s, payload):
    """POST mit JSON. Mit Geheimnis: Kopfzeile X-Diktyo-Signature = sha256=<HMAC-SHA256 des Rumpfs> (wie bei GitHub)."""
    import hashlib
    import hmac
    from .version import VERSION
    if not s.get("webhook_url"):
        raise NotifyError("Webhook-Adresse fehlt")
    body = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode()
    headers = {"Content-Type": "application/json", "User-Agent": f"diktyo/{VERSION}",
               "X-Diktyo-Event": ",".join(sorted({e["kind"] for e in payload["events"]}))[:200] or "test"}
    if s.get("webhook_secret"):
        headers["X-Diktyo-Signature"] = "sha256=" + hmac.new(s["webhook_secret"].encode(), body, hashlib.sha256).hexdigest()
    try:
        r = httpx.post(s["webhook_url"], content=body, headers=headers, timeout=10, follow_redirects=False)
    except httpx.HTTPError as ex:
        raise NotifyError(f"Webhook nicht erreichbar: {ex}")
    if r.status_code >= 400:
        raise NotifyError(f"Webhook meldet HTTP {r.status_code}: {r.text[:120]}")


def send_email(c, pid, s, title, text):
    if not mailer.enabled(c):
        raise NotifyError("E-Mail-Versand ist nicht eingerichtet (Einstellungen → E-Mail-Versand)")
    to = _recipients(c, pid, s)
    if not to:
        raise NotifyError("Keine Empfänger")
    cfg = mailer.smtp_config(c)
    for addr in to:
        mailer.send(cfg, addr, title, text + "\n\n— díktyo")


def deliver(pid, log=print, force=False):
    """Neue Ereignisse eines Profils verschicken. -> Anzahl Ereignisse"""
    with db() as c:
        p = c.execute("SELECT * FROM profiles WHERE id=?", (pid,)).fetchone()
        if not p:
            return 0
        s = settings(p, reveal=True)
        if not (s["email"] or s["ntfy"] or s["webhook"]):
            return 0
        st = c.execute("SELECT * FROM notify_state WHERE profile_id=?", (pid,)).fetchone()
        last_id = st["last_id"] if st else c.execute("SELECT COALESCE(MAX(id), 0) FROM events WHERE profile_id=?", (pid,)).fetchone()[0]
        if not st:
            c.execute("INSERT INTO notify_state(profile_id, last_id, last_sent) VALUES(?,?,0)", (pid, last_id))
            return 0
        if not force and time.time() - (st["last_sent"] or 0) < BATCH_S:
            return 0
        evs = c.execute("SELECT * FROM events WHERE profile_id=? AND id>? ORDER BY id LIMIT 500", (pid, last_id)).fetchall()
        if not evs:
            return 0
        new_last = evs[-1]["id"]
        wanted = [e for e in evs if _wanted(c, e, s)]
        c.execute("UPDATE notify_state SET last_id=?, last_sent=? WHERE profile_id=?", (new_last, time.time(), pid))
        name = p["name"]
    if not wanted:
        return 0
    title, text, prio, tags = compose(name, wanted, s["lang"])
    errors = []
    if s["ntfy"]:
        try:
            send_ntfy(s, title, text, prio, tags)
        except NotifyError as ex:
            errors.append(f"ntfy: {ex}")
    if s["email"]:
        try:
            with db() as c:
                send_email(c, pid, s, title, text)
        except Exception as ex:
            errors.append(f"E-Mail: {ex}")
    if s["webhook"]:
        try:
            send_webhook(s, webhook_payload(pid, name, wanted, title, text, prio, s["lang"]))
        except NotifyError as ex:
            errors.append(f"Webhook: {ex}")
    with db() as c:
        c.execute("UPDATE notify_state SET last_error=? WHERE profile_id=?", ("; ".join(errors)[:300], pid))
    for e in errors:
        log(f"Benachrichtigung Profil {pid}: {e}")
    return len(wanted)


INFRA = ("router", "switch", "ap", "mesh", "firewall", "modem", "hypervisor", "server", "nas")


def _wanted(c, e, s):
    """Gewählte Arten; Ausfälle beobachteter Geräte (Wachliste) kommen immer mit, wenn „Wachliste“ gewählt ist."""
    if e["kind"] in ("device_offline", "device_online") and e["device_id"] and "watch_change" in s["kinds"]:
        from . import watch
        if watch.is_watched(c, e["device_id"]):
            return True
    return e["kind"] in s["kinds"] and _relevant(c, e, s)


def _relevant(c, e, s):
    if s["only_infra_offline"] and e["kind"] in ("device_offline", "device_online") and e["device_id"]:
        r = c.execute("SELECT type FROM devices WHERE id=?", (e["device_id"],)).fetchone()
        return bool(r and r["type"] in INFRA)
    return True


def test(c, pid, body):
    """Testnachricht mit den (noch ungespeicherten) Einstellungen aus dem Formular."""
    p = c.execute("SELECT * FROM profiles WHERE id=?", (pid,)).fetchone()
    s = settings(p, reveal=True)
    for k in ("ntfy_url", "ntfy_topic", "email_to", "webhook_url"):
        if k in body:
            s[k] = str(body[k] or "").strip()
    for k in SECRETS:
        if body.get(k) not in (None, security.MASK):
            s[k] = body[k]
    title = f"díktyo · {p['name']}: " + ("Testnachricht" if s["lang"] != "en" else "test message")
    text = "Benachrichtigungen funktionieren." if s["lang"] != "en" else "Notifications work."
    out = {}
    for ch in ("ntfy", "email", "webhook"):
        if not body.get(ch):
            continue
        try:
            if ch == "webhook":
                if not s["webhook_url"].startswith(("http://", "https://")):
                    raise NotifyError("Webhook-Adresse bitte mit http:// oder https:// angeben")
                send_webhook(s, dict(webhook_payload(pid, p["name"], [], title, text, 3, s["lang"]), test=True))
            else:
                send_ntfy(s, title, text, 3, ("white_check_mark",)) if ch == "ntfy" else send_email(c, pid, s, title, text)
            out[ch] = "ok"
        except Exception as ex:
            out[ch] = str(ex)
    return out


def state(c, pid):
    st = c.execute("SELECT * FROM notify_state WHERE profile_id=?", (pid,)).fetchone()
    return dict(last_error=st["last_error"] if st else "", last_sent=st["last_sent"] if st else 0)
