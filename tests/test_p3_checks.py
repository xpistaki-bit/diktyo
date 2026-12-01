"""Dienst-Prüfungen: HTTP (Status, Suchwort), HTTPS mit selbst signiertem, bald ablaufendem Zertifikat, TCP; up/down erst nach
zwei Fehlschlägen, Meldungen, Verfügbarkeit, Übersicht, Prometheus, Eingabeprüfung, Rechte, Sicherung."""
import datetime as dt
import http.server
import json
import socket
import ssl
import threading

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import NameOID

from app import checks
from app.db import db
from tests.test_m6 import H, login


class _H(http.server.BaseHTTPRequestHandler):
    status = 200

    def do_GET(self):  # noqa: N802
        self.send_response(_H.status)
        self.send_header("Content-Type", "text/html")
        self.end_headers()
        self.wfile.write(b"<title>NAS Login</title>")

    def log_message(self, *a):
        pass


def _server(tls_dir=None):
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _H)
    if tls_dir:
        key = ec.generate_private_key(ec.SECP256R1())
        name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "nas.test")])
        now = dt.datetime.now(dt.timezone.utc)
        cert = (x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(key.public_key()).serial_number(1)
                .not_valid_before(now - dt.timedelta(days=1)).not_valid_after(now + dt.timedelta(days=5, hours=2)).sign(key, hashes.SHA256()))
        (tls_dir / "c.pem").write_bytes(cert.public_bytes(serialization.Encoding.PEM))
        (tls_dir / "k.pem").write_bytes(key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()))
        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        ctx.minimum_version = ssl.TLSVersion.TLSv1_2  # keine veralteten TLS-Versionen, auch nicht im Test
        ctx.load_cert_chain(tls_dir / "c.pem", tls_dir / "k.pem")
        srv.socket = ctx.wrap_socket(srv.socket, server_side=True)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv


def _free_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    return p


def _events(pid, kind):
    with db() as c:
        return [json.loads(r["data"]) for r in c.execute("SELECT data FROM events WHERE profile_id=? AND kind=?", (pid, kind))]


def test_service_checks(tmp_path):
    web, tls = _server(), _server(tmp_path)
    try:
        cl = login("checks@x.de")
        pid = cl.post("/api/profiles", json={"name": "Prüfungen"}, headers=H).json()["profile"]["id"]
        P = f"/api/profiles/{pid}"
        nas = cl.post(f"{P}/devices", json={"name": "NAS", "type": "nas", "status": "confirmed", "ips": [{"address": "127.0.0.1"}]}, headers=H).json()["id"]
        with db() as c:
            c.execute("UPDATE devices SET online=1, data=? WHERE id=?", (json.dumps({"seen": {"ports": [443, 22]}}), nas))
        D = f"{P}/devices/{nas}/checks"
        r = cl.get(D).json()
        assert r["checks"] == [] and r["suggest"] == [{"kind": "https", "port": 443}, {"kind": "tcp", "port": 22}]
        # Eingabeprüfung
        assert cl.post(D, json={"kind": "ftp", "port": 21}, headers=H).status_code == 400
        assert cl.post(D, json={"kind": "tcp", "port": 70000}, headers=H).status_code == 400
        assert cl.post(D, json={"kind": "http", "port": 80, "expect": "abc"}, headers=H).status_code == 400

        # HTTP mit Suchwort: wird beim Anlegen sofort geprüft
        h1 = cl.post(D, json={"kind": "http", "port": web.server_port, "keyword": "NAS Login", "name": "Weboberfläche"}, headers=H).json()
        assert h1["status"] == "up" and h1["last_code"] == 200 and h1["target"] == f"http://127.0.0.1:{web.server_port}/" and h1["label"] == "Weboberfläche"
        # HTTPS: selbst signiert geht ohne strenge Prüfung, Zertifikat läuft in 5 Tagen ab -> Meldung einmal
        h2 = cl.post(D, json={"kind": "https", "port": tls.server_port}, headers=H).json()
        assert h2["status"] == "up" and h2["cert_days"] == 5 and h2["cert_subject"] == "nas.test"
        assert len(_events(pid, "cert_expiring")) == 1 and _events(pid, "cert_expiring")[0]["days"] == "5"
        cl.post(f"{P}/checks/{h2['id']}/run", headers=H)
        assert len(_events(pid, "cert_expiring")) == 1
        # streng: Kette ungültig -> Fehler
        h3 = cl.post(D, json={"kind": "https", "port": tls.server_port, "verify_tls": True}, headers=H).json()
        assert h3["status"] is None and "Zertifikat ungültig" in h3["last_error"]
        # TCP auf geschlossenem Port
        closed = _free_port()
        t1 = cl.post(D, json={"kind": "tcp", "port": closed}, headers=H).json()
        assert t1["status"] is None and "abgelehnt" in t1["last_error"]
        assert cl.post(f"{P}/checks/{t1['id']}/run", headers=H).json()["status"] == "down"  # zweiter Fehlschlag

        # Statuscode: 503 ist ein Fehler, nach zwei Fehlschlägen „down“ mit Meldung, danach wieder „up“
        _H.status = 503
        x = cl.post(f"{P}/checks/{h1['id']}/run", headers=H).json()
        assert x["status"] == "up" and x["last_error"] == "HTTP 503 (erwartet 200-399)"
        x = cl.post(f"{P}/checks/{h1['id']}/run", headers=H).json()
        assert x["status"] == "down"
        down = _events(pid, "check_down")
        assert len(down) == 1 and down[0]["name"] == "NAS · Weboberfläche" and "503" in down[0]["error"]
        # erwarteter Status erweitert: 503 zählt (z. B. Wartungsseite)
        x = cl.put(f"{P}/checks/{h1['id']}", json={"expect": "200-399,503"}, headers=H).json()
        assert x["status"] == "up" and len(_events(pid, "check_up")) == 1
        _H.status = 200
        # Suchwort fehlt
        x = cl.put(f"{P}/checks/{h1['id']}", json={"keyword": "gibt es nicht"}, headers=H).json()
        assert x["last_error"] == "Suchwort „gibt es nicht“ nicht gefunden"
        cl.put(f"{P}/checks/{h1['id']}", json={"keyword": ""}, headers=H)

        # Liste, Übersicht, Verfügbarkeit, Prometheus (Wechsel eine Stunde zurück, sonst unter einer Minute Messzeit)
        with db() as c:
            for r in c.execute("SELECT rowid, ts FROM check_events WHERE check_id=?", (h1["id"],)).fetchall():
                c.execute("UPDATE check_events SET ts=? WHERE rowid=?",
                          ((dt.datetime.fromisoformat(r["ts"]) - dt.timedelta(hours=1)).isoformat(timespec="seconds"), r["rowid"]))
        lst = cl.get(f"{P}/checks").json()["checks"]
        assert lst[0]["status"] == "down" and lst[0]["device"] == "NAS"  # gestörte zuerst
        assert next(x for x in lst if x["id"] == h1["id"])["a24"] is not None
        dash = cl.get(f"{P}/dashboard").json()["checks"]
        assert {x["kind"] for x in dash} == {"down", "cert"}
        from app import prometheus
        with db() as c:
            txt = prometheus.render(c, pid)
        assert 'diktyo_check_up{id="%d"' % nas in txt and "diktyo_cert_expiry_days" in txt and "diktyo_check_response_milliseconds" in txt
        # Gerät offline: kein check_down zusätzlich zu device_offline
        with db() as c:
            c.execute("UPDATE devices SET online=0 WHERE id=?", (nas,))
        web.shutdown()
        web.server_close()
        cl.post(f"{P}/checks/{h1['id']}/run", headers=H)
        cl.post(f"{P}/checks/{h1['id']}/run", headers=H)
        assert len(_events(pid, "check_down")) == 1
        # löschen
        assert cl.delete(f"{P}/checks/{t1['id']}", headers=H).json() == {"ok": True}
        assert cl.get(f"{P}/checks/{t1['id']}").status_code in (404, 405)
        # Sicherung enthält die Prüfungen
        with db() as c:
            rows = checks.export_rows(c)["service_checks"]
        assert any(x["device_id"] == nas and x["kind"] == "https" for x in rows)
    finally:
        tls.shutdown()
        tls.server_close()
