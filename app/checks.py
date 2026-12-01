"""Dienst-Prüfungen je Gerät: HTTP, HTTPS oder TCP-Port statt nur Ping – mit Antwortzeit, Statuscode, optionalem
Suchwort und Ablaufdatum des TLS-Zertifikats.

- Ziel ist die aktuelle IP des Geräts (folgt IP-Wechseln) oder ein eigener Hostname (z. B. für Zertifikate mit Namen).
- Eine Prüfung gilt nach FAIL_AFTER Fehlschlägen hintereinander als „down“ (Ereignis check_down, nicht wenn das Gerät
  selbst offline ist – das meldet schon device_offline), beim ersten Erfolg wieder „up“ (check_up).
- HTTPS: Zertifikat wird ohne Prüfung der Kette gelesen (Heimgeräte nutzen oft selbst signierte); läuft es in
  CERT_WARN_DAYS Tagen ab, Ereignis cert_expiring (einmal je Ablaufdatum). Mit verify_tls muss die Kette gültig sein.
- Verlauf: Wechsel up/down in check_events (für die Verfügbarkeit), Antwortzeit als Messreihe „k<ID>:ms“.
"""
import asyncio
import datetime as dt
import json
import re
import ssl
import time

from .db import db, now, parse_ts

KINDS = ("http", "https", "tcp")
INTERVALS = (30, 60, 300, 900)
FAIL_AFTER = 2
CERT_WARN_DAYS = 14
TIMEOUT = 8
MAX_BODY = 256 * 1024
FIELDS = ("name", "kind", "host", "port", "path", "expect", "keyword", "verify_tls", "interval_s", "enabled")


class CheckError(Exception):
    pass


def _expect_ok(expect, code):
    """expect: „200-399“, „200,401“ oder leer (= 200–399)."""
    for part in (expect or "200-399").replace(" ", "").split(","):
        if not part:
            continue
        a, _, b = part.partition("-")
        try:
            if int(a) <= code <= int(b or a):
                return True
        except ValueError:
            continue
    return False


def clean(body, old=None):
    """Eingaben prüfen. -> dict mit FIELDS"""
    o = dict(old or {})
    o.update({k: body[k] for k in FIELDS if k in body})
    kind = str(o.get("kind") or "https")
    if kind not in KINDS:
        raise CheckError("Unbekannte Art der Prüfung")
    try:
        port = int(o.get("port") or {"http": 80, "https": 443}.get(kind) or 0)
    except (TypeError, ValueError):
        port = 0
    if not 1 <= port <= 65535:
        raise CheckError("Port bitte zwischen 1 und 65535 angeben")
    path = str(o.get("path") or "/").strip()[:300]
    if not path.startswith("/"):
        path = "/" + path
    expect = str(o.get("expect") or "").strip()[:60]
    if expect and not re.fullmatch(r"\d{3}(-\d{3})?(,\d{3}(-\d{3})?)*", expect.replace(" ", "")):
        raise CheckError("Erwarteter Status bitte wie „200-399“ oder „200,401“ angeben")
    host = str(o.get("host") or "").strip()[:200]
    if host and not re.fullmatch(r"[A-Za-z0-9.\-:\[\]]+", host):
        raise CheckError("Hostname enthält ungültige Zeichen")
    iv = int(o.get("interval_s") or 60)
    return dict(name=str(o.get("name") or "").strip()[:80], kind=kind, host=host, port=port, path=path if kind != "tcp" else "/",
                expect=expect.replace(" ", ""), keyword=str(o.get("keyword") or "")[:100] if kind != "tcp" else "",
                verify_tls=1 if o.get("verify_tls") and kind == "https" else 0, interval_s=iv if iv in INTERVALS else 60,
                enabled=0 if o.get("enabled") in (False, 0, "0") else 1)


def target(c, chk):
    """Adresse für die Prüfung: eigener Hostname oder erste IPv4 des Geräts."""
    if chk["host"]:
        return chk["host"]
    r = c.execute("SELECT address FROM ip_addresses WHERE device_id=? AND address NOT LIKE '%:%' ORDER BY id LIMIT 1", (chk["device_id"],)).fetchone()
    return r["address"] if r else ""


def url_of(chk, host):
    h = f"[{host}]" if ":" in host and not host.startswith("[") else host
    default = {"http": 80, "https": 443}[chk["kind"]]
    return f"{chk['kind']}://{h}{'' if chk['port'] == default else ':' + str(chk['port'])}{chk['path']}"


def label(chk, host=""):
    if chk["name"]:
        return chk["name"]
    if chk["kind"] == "tcp":
        return f"TCP {chk['port']}"
    return f"{chk['kind'].upper()}{'' if chk['port'] in (80, 443) else ' ' + str(chk['port'])}{chk['path'] if chk['path'] != '/' else ''}"


async def _cert(host, port):
    """Ablaufdatum und Name des Serverzertifikats (ohne Prüfung der Kette). -> (iso, subject) oder (None, '')"""
    from cryptography import x509
    ctx = ssl.create_default_context()
    ctx.check_hostname, ctx.verify_mode = False, ssl.CERT_NONE
    try:
        r, w = await asyncio.wait_for(asyncio.open_connection(host.strip("[]"), port, ssl=ctx,
                                                              server_hostname=host if not re.fullmatch(r"[\d.]+|[0-9a-fA-F:\[\]]+", host) else None), TIMEOUT)
    except (OSError, asyncio.TimeoutError, ssl.SSLError):
        return None, ""
    try:
        der = w.get_extra_info("ssl_object").getpeercert(binary_form=True)
    finally:
        w.close()
    if not der:
        return None, ""
    cert = x509.load_der_x509_certificate(der)
    exp = getattr(cert, "not_valid_after_utc", None) or cert.not_valid_after.replace(tzinfo=dt.timezone.utc)
    cn = next((a.value for a in cert.subject if a.oid == x509.NameOID.COMMON_NAME), "")
    return exp.astimezone().isoformat(timespec="seconds"), str(cn)[:120]


async def probe(chk, host):
    """Eine Prüfung ausführen. -> dict(ok, ms, code, error, cert_expires, cert_subject)"""
    import httpx
    out = dict(ok=False, ms=None, code=None, error="", cert_expires=None, cert_subject="")
    if not host:
        out["error"] = "Gerät hat keine IPv4-Adresse"
        return out
    t0 = time.perf_counter()
    if chk["kind"] == "tcp":
        try:
            _, w = await asyncio.wait_for(asyncio.open_connection(host.strip("[]"), chk["port"]), TIMEOUT)
            w.close()
            out.update(ok=True, ms=round((time.perf_counter() - t0) * 1000, 1))
        except asyncio.TimeoutError:
            out["error"] = f"Port {chk['port']}: keine Antwort"
        except ConnectionRefusedError:
            out["error"] = f"Port {chk['port']}: Verbindung abgelehnt"
        except OSError as ex:
            out["error"] = f"Port {chk['port']}: {ex.strerror or ex}"
        return out
    try:
        async with httpx.AsyncClient(verify=bool(chk["verify_tls"]), timeout=TIMEOUT, follow_redirects=False,
                                     headers={"User-Agent": "diktyo-check"}) as cl:
            async with cl.stream("GET", url_of(chk, host)) as r:
                body = b""
                if chk["keyword"]:
                    async for part in r.aiter_bytes():
                        body += part
                        if len(body) > MAX_BODY:
                            break
                out["ms"] = round((time.perf_counter() - t0) * 1000, 1)
                out["code"] = r.status_code
        if not _expect_ok(chk["expect"], out["code"]):
            out["error"] = f"HTTP {out['code']} (erwartet {chk['expect'] or '200-399'})"
        elif chk["keyword"] and chk["keyword"].encode() not in body:
            out["error"] = f"Suchwort „{chk['keyword']}“ nicht gefunden"
        else:
            out["ok"] = True
    except httpx.ConnectTimeout:
        out["error"] = "keine Antwort (Zeitüberschreitung)"
    except httpx.ConnectError as ex:
        msg = str(ex)
        out["error"] = ("Zertifikat ungültig: " + msg[:120]) if "CERTIFICATE" in msg.upper() else (
            "Verbindung abgelehnt" if "refused" in msg.lower() else f"nicht erreichbar: {msg[:120]}")
    except httpx.TimeoutException:
        out["error"] = "Antwort dauert zu lange"
    except httpx.HTTPError as ex:
        out["error"] = f"Fehler: {type(ex).__name__} {str(ex)[:100]}".strip()
    if chk["kind"] == "https":
        out["cert_expires"], out["cert_subject"] = await _cert(host, chk["port"])
    return out


def apply(c, chk, res, ts=None):
    """Ergebnis speichern, Zustandswechsel und Zertifikat melden."""
    from . import metrics
    from .scan import runner
    ts = ts or time.time()
    fails = 0 if res["ok"] else (chk["fails"] or 0) + 1
    status = chk["status"]
    new = "up" if res["ok"] else ("down" if fails >= FAIL_AFTER else status)  # ein einzelner Fehlschlag ändert nichts
    dev = c.execute("SELECT name, online FROM devices WHERE id=?", (chk["device_id"],)).fetchone()
    name = f"{dev['name'] if dev else '?'} · {label(chk)}"
    since = chk["since"]
    if new != status and new is not None:
        since = now()
        c.execute("INSERT INTO check_events(check_id, ts, ok) VALUES(?,?,?)", (chk["id"], since, 1 if new == "up" else 0))
        if status is not None and (new == "up" or (dev and dev["online"] != 0)):
            runner.event(c, chk["profile_id"], "check_down" if new == "down" else "check_up", chk["device_id"], name=name,
                         error=res["error"], check_id=chk["id"])
    warned = chk["cert_warned"]
    if res["cert_expires"]:
        days = (parse_ts(res["cert_expires"]) - dt.datetime.now().astimezone()).days
        if days <= CERT_WARN_DAYS and warned != res["cert_expires"]:
            runner.event(c, chk["profile_id"], "cert_expiring", chk["device_id"], name=name, days=str(days),
                         expires=res["cert_expires"][:10], subject=res["cert_subject"], check_id=chk["id"])
            warned = res["cert_expires"]
    c.execute("""UPDATE service_checks SET status=?, since=?, fails=?, last_ts=?, last_ms=?, last_code=?, last_error=?,
                 cert_expires=COALESCE(?, cert_expires), cert_subject=CASE WHEN ? IS NULL THEN cert_subject ELSE ? END, cert_warned=? WHERE id=?""",
              (new, since, fails, ts, res["ms"], res["code"], res["error"][:300], res["cert_expires"], res["cert_expires"], res["cert_subject"],
               warned, chk["id"]))
    if res["ok"] and res["ms"] is not None:
        metrics.put(c, chk["profile_id"], {f"k{chk['id']}:ms": res["ms"]}, ts=ts, unit="ms")


def run_due(log=print, t=None, ids=None):
    """Fällige Prüfungen ausführen (aus dem Hintergrunddienst; ids: bestimmte sofort). -> Anzahl"""
    t = t or time.time()
    with db() as c:
        if ids:
            rows = [dict(r) for r in c.execute(f"SELECT * FROM service_checks WHERE id IN ({','.join('?' * len(ids))})", ids)]
        else:
            rows = [dict(r) for r in c.execute("SELECT * FROM service_checks WHERE enabled=1")
                    if not r["last_ts"] or t - r["last_ts"] >= r["interval_s"]][:200]
        todo = [(r, target(c, r)) for r in rows]
    if not todo:
        return 0

    async def go():
        sem = asyncio.Semaphore(32)

        async def one(r, host):
            async with sem:
                try:
                    return await probe(r, host)
                except Exception as ex:  # noqa: BLE001 – eine kaputte Prüfung darf die anderen nicht aufhalten
                    return dict(ok=False, ms=None, code=None, error=f"{type(ex).__name__}: {ex}"[:200], cert_expires=None, cert_subject="")
        return await asyncio.gather(*(one(r, h) for r, h in todo))
    results = asyncio.run(go())
    with db() as c:
        for (r, _), res in zip(todo, results):
            fresh = c.execute("SELECT * FROM service_checks WHERE id=?", (r["id"],)).fetchone()
            if fresh:
                apply(c, dict(fresh), res, t)
    return len(todo)


def availability(c, cid, hours):
    """Anteil „up“ im Zeitraum aus den Wechseln (wie health.availability). -> Prozent oder None"""
    from .health import availability_of
    evs = [(parse_ts(r["ts"]), r["ok"]) for r in c.execute("SELECT ts, ok FROM check_events WHERE check_id=? ORDER BY ts, rowid", (cid,))]
    a = availability_of(evs, hours) if evs else None
    return a["pct"] if a else None


def row_out(c, r, with_device=False):
    host = target(c, r)
    days = None
    if r["cert_expires"]:
        days = (parse_ts(r["cert_expires"]) - dt.datetime.now().astimezone()).days
    out = dict(id=r["id"], device_id=r["device_id"], label=label(r), name=r["name"], kind=r["kind"], host=r["host"], port=r["port"], path=r["path"],
               expect=r["expect"], keyword=r["keyword"], verify_tls=bool(r["verify_tls"]), interval_s=r["interval_s"], enabled=bool(r["enabled"]),
               target=(url_of(r, host) if r["kind"] != "tcp" else f"{host}:{r['port']}") if host else "", status=r["status"], since=r["since"],
               last_ts=r["last_ts"], last_ms=r["last_ms"], last_code=r["last_code"], last_error=r["last_error"],
               cert_expires=r["cert_expires"], cert_subject=r["cert_subject"], cert_days=days,
               a24=availability(c, r["id"], 24), a7=availability(c, r["id"], 168))
    if with_device:
        d = c.execute("SELECT name, type, online FROM devices WHERE id=?", (r["device_id"],)).fetchone()
        out.update(device=d["name"] if d else "", device_type=d["type"] if d else "", device_online=d["online"] if d else None)
    return out


def listing(c, pid, did=None):
    q = "SELECT * FROM service_checks WHERE profile_id=?" + (" AND device_id=?" if did else "") + " ORDER BY device_id, id"
    rows = [row_out(c, r, with_device=not did) for r in c.execute(q, (pid, did) if did else (pid,))]
    rows.sort(key=lambda x: (x["status"] != "down", not (x["cert_days"] is not None and x["cert_days"] <= CERT_WARN_DAYS), x.get("device", "").lower()))
    return rows


def suggest(c, did):
    """Vorschläge aus den beim Scan gesehenen offenen Ports: HTTPS, HTTP oder der erste offene Port."""
    r = c.execute("SELECT data FROM devices WHERE id=?", (did,)).fetchone()
    ports = (json.loads(r["data"] or "{}").get("seen") or {}).get("ports") or [] if r else []
    out = []
    for p in ports:
        if p in (443, 8443):
            out.append(dict(kind="https", port=p))
        elif p in (80, 8080, 8123, 8006, 5000, 3000, 9000):
            out.append(dict(kind="https" if p in (8006,) else "http", port=p))
        else:
            out.append(dict(kind="tcp", port=p))
    return out[:8]


def problems(c, pid):
    """Für die Übersicht: Prüfungen, die down sind, und bald ablaufende Zertifikate."""
    out = []
    for r in c.execute("SELECT s.*, d.name AS dname FROM service_checks s JOIN devices d ON d.id=s.device_id WHERE s.profile_id=? AND s.enabled=1",
                       (pid,)):
        if r["status"] == "down":
            out.append(dict(kind="down", id=r["id"], device_id=r["device_id"], device=r["dname"], label=label(r), error=r["last_error"], since=r["since"]))
        if r["cert_expires"]:
            days = (parse_ts(r["cert_expires"]) - dt.datetime.now().astimezone()).days
            if days <= CERT_WARN_DAYS:
                out.append(dict(kind="cert", id=r["id"], device_id=r["device_id"], device=r["dname"], label=label(r), days=days, expires=r["cert_expires"]))
    return out


def prune(c, keep_days=90):
    cut = (dt.datetime.now().astimezone() - dt.timedelta(days=keep_days)).isoformat(timespec="seconds")
    return c.execute("""DELETE FROM check_events WHERE ts<? AND rowid NOT IN (SELECT MAX(rowid) FROM check_events GROUP BY check_id)""", (cut,)).rowcount


def export_rows(c):
    return dict(service_checks=[{k: r[k] for k in ("id", "profile_id", "device_id", "created") + FIELDS} for r in c.execute("SELECT * FROM service_checks")])


def import_rows(c, exp, pmap, dmap):
    """-> alte Prüfungs-ID -> neue ID (für die Regeln)"""
    cmap = {}
    for x in exp.get("service_checks", []):
        if x["profile_id"] in pmap and x["device_id"] in dmap:
            cmap[x["id"]] = c.execute(f"INSERT INTO service_checks(profile_id, device_id, created, {', '.join(FIELDS)}) VALUES(?,?,?,{','.join('?' * len(FIELDS))})",
                      (pmap[x["profile_id"]], dmap[x["device_id"]], x.get("created") or now(), *[x.get(k) for k in FIELDS])).lastrowid
    return cmap
