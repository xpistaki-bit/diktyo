"""Doppelte IP-/MAC-Adressen: live aus Netzscan und Router-Listen (ip_claims), DHCP-Wechsel ist kein Konflikt, Repeater zählen
nicht, geklonte MAC, Meldung (einmal, Bestand beim ersten Lauf), IPAM, Übersicht, Quittieren. Webhook mit Signatur."""
import hashlib
import hmac
import json
import time

import httpx

from app import addrconflict, notify
from app.security import MASK
from app.db import db, now
from app.scan import ident, runner
from tests.test_m2 import host
from tests.test_m6 import H, login


def _events(pid, kind):
    with db() as c:
        return [json.loads(r["data"]) for r in c.execute("SELECT data FROM events WHERE profile_id=? AND kind=?", (pid, kind))]


def test_live_ip_and_mac_conflicts():
    cl = login("addr@x.de")
    pid = cl.post("/api/profiles", json={"name": "Adressen"}, headers=H).json()["profile"]["id"]
    P = f"/api/profiles/{pid}"
    cl.post(f"{P}/devices", json={"name": "Drucker", "type": "printer", "mac": "02:00:00:00:00:01", "ips": [{"address": "192.0.2.40"}]}, headers=H)
    cl.post(f"{P}/devices", json={"name": "Repeater", "type": "repeater", "mac": "02:00:00:00:00:09", "ips": [{"address": "192.0.2.9"}]}, headers=H)
    with db() as c:  # erster Lauf: Bestand
        assert addrconflict.process(c, pid, "Adressen") == 0

    # Netzscan sieht zwei Geräte mit derselben IP (eins davon neu)
    a = host(ip="192.0.2.40", mac="02:00:00:00:00:01")
    b = host(ip="192.0.2.40", mac="02:00:00:00:00:02", hostname="laptop-gast")
    with db() as c:
        rules, index = ident.load_rules(c), ident.catalog_index(c)
        for h in (a, b):
            h["ident"] = ident.identify(rules, index, h)
        jid = c.execute("INSERT INTO jobs(profile_id, kind, status, created) VALUES(?, 'scan', 'done', ?)", (pid, now())).lastrowid
        runner.merge(c, pid, jid, [a, b])
        live = addrconflict.live(c, pid)
        assert [x["code"] for x in live] == ["live_ip"] and live[0]["ip"] == "192.0.2.40" and live[0]["macs"] == ["02:00:00:00:00:01", "02:00:00:00:00:02"]
        assert addrconflict.process(c, pid, "Adressen") == 1
        assert addrconflict.process(c, pid, "Adressen") == 0  # nur einmal
    ev = _events(pid, "ip_conflict")
    assert len(ev) == 1 and ev[0]["ip"] == "192.0.2.40" and "Drucker (02:00:00:00:00:01)" in ev[0]["who"] and ev[0]["live"]
    assert notify.line("ip_conflict", ev[0], "en").startswith("IP conflict: 192.0.2.40 – Drucker")

    # sichtbar im IPAM und in der Übersicht, quittierbar
    conf = cl.get(f"{P}/subnets").json()["conflicts"]
    lc = next(x for x in conf if x["code"] == "live_ip")
    assert {p["device"] for p in lc["parties"]} >= {"Drucker"}
    dash = cl.get(f"{P}/dashboard").json()["addr"]
    assert dash[0]["code"] == "live_ip" and dash[0]["ip"] == "192.0.2.40"
    cl.post(f"{P}/hints/ack", json={"keys": [lc["key"]], "ack": True}, headers=H)
    assert cl.get(f"{P}/dashboard").json()["addr"] == []
    cl.post(f"{P}/hints/ack", json={"keys": [lc["key"]], "ack": False}, headers=H)

    t0 = time.time()
    with db() as c:
        c.execute("DELETE FROM ip_claims WHERE profile_id=?", (pid,))
        # DHCP-Wechsel: alte Zuordnung endet, bevor die neue beginnt -> kein Konflikt
        addrconflict.claim(c, pid, "192.0.2.50", "02:00:00:00:00:03", "fritzbox", ts=t0 - 600)
        addrconflict.claim(c, pid, "192.0.2.50", "02:00:00:00:00:04", "fritzbox", ts=t0 - 60)
        # Repeater antwortet stellvertretend (Proxy-ARP) -> kein Konflikt
        addrconflict.claim(c, pid, "192.0.2.60", "02:00:00:00:00:05", "fritzbox", ts=t0 - 30)
        addrconflict.claim(c, pid, "192.0.2.60", "02:00:00:00:00:09", "scan", ts=t0 - 30)
        # alte Beobachtungen zählen nicht
        addrconflict.claim(c, pid, "192.0.2.70", "02:00:00:00:00:06", "scan", ts=t0 - 5000)
        addrconflict.claim(c, pid, "192.0.2.70", "02:00:00:00:00:07", "scan", ts=t0 - 5000)
        assert addrconflict.live(c, pid, now=t0) == []
        # geklonte MAC: dieselbe MAC gleichzeitig mit zwei IPs im selben Netz
        addrconflict.claim(c, pid, "192.0.2.80", "02:00:00:00:00:08", "asuswrt", ts=t0 - 120)
        addrconflict.claim(c, pid, "192.0.2.81", "02:00:00:00:00:08", "scan", ts=t0 - 100)
        addrconflict.claim(c, pid, "192.0.2.80", "02:00:00:00:00:08", "asuswrt", ts=t0 - 10)
        live = addrconflict.live(c, pid, now=t0)
        assert [(x["code"], x["mac"], x["ips"]) for x in live] == [("live_mac", "02:00:00:00:00:08", ["192.0.2.80", "192.0.2.81"])]
        assert addrconflict.process(c, pid, "Adressen") == 1
        # aufräumen
        c.execute("UPDATE ip_claims SET last_seen=? WHERE profile_id=?", (t0 - addrconflict.KEEP_CLAIMS_S - 10, pid))
        assert addrconflict.prune(c) >= 1
    assert _events(pid, "mac_conflict")[0]["who"].endswith("192.0.2.80, 192.0.2.81")

    # doppelt eingetragen (Dokumentation) wird ebenfalls gemeldet
    cl.post(f"{P}/devices", json={"name": "NAS", "type": "nas", "ips": [{"address": "192.0.2.12"}]}, headers=H)
    cl.post(f"{P}/devices", json={"name": "NAS alt", "type": "nas", "ips": [{"address": "192.0.2.12"}]}, headers=H)
    with db() as c:
        assert addrconflict.process(c, pid, "Adressen") == 1
    assert any(e["code"] == "dup_ip" and e["ip"] == "192.0.2.12" for e in _events(pid, "ip_conflict"))


def test_webhook_payload_signature_and_test(monkeypatch):
    sent = []

    class R:
        status_code = 204
        text = ""

    def fake_post(url, content=None, headers=None, timeout=None, follow_redirects=None, **kw):
        sent.append(dict(url=url, body=content, headers=headers))
        return R()
    monkeypatch.setattr(httpx, "post", fake_post)
    cl = login("hook@x.de")
    pid = cl.post("/api/profiles", json={"name": "Webhook"}, headers=H).json()["profile"]["id"]
    P = f"/api/profiles/{pid}/notify"
    assert cl.put(P, json={"webhook": True, "webhook_url": "ftp://x"}, headers=H).status_code == 400
    assert cl.put(P, json={"webhook": True, "webhook_url": ""}, headers=H).status_code == 400
    s = cl.put(P, json={"webhook": True, "webhook_url": "http://192.0.2.5:8123/api/webhook/diktyo", "webhook_secret": "geheim",
                        "kinds": ["ip_conflict", "new_device"]}, headers=H).json()
    assert s["webhook"] and s["webhook_secret"] == MASK
    # Testnachricht
    res = cl.post(f"{P}/test", json={"webhook": True, "webhook_url": "http://192.0.2.5:8123/api/webhook/diktyo"}, headers=H).json()
    assert res == {"webhook": "ok"} and json.loads(sent[-1]["body"])["test"] is True
    # echte Meldung über deliver: JSON mit Ereignissen, Signatur stimmt
    with db() as c:
        runner.event(c, pid, "ip_conflict", None, name="Webhook", ip="192.0.2.40", who="A (02:00:00:00:00:01) ↔ B (02:00:00:00:00:02)")
        runner.event(c, pid, "device_offline", None, name="nicht gewählt")
    assert notify.deliver(pid, force=True) == 1
    h = sent[-1]
    body = json.loads(h["body"])
    assert body["source"] == "diktyo" and body["profile"]["name"] == "Webhook" and [e["kind"] for e in body["events"]] == ["ip_conflict"]
    assert body["events"][0]["message"].startswith("IP-Konflikt: 192.0.2.40") and body["events"][0]["data"]["ip"] == "192.0.2.40"
    assert h["headers"]["X-Diktyo-Event"] == "ip_conflict"
    assert h["headers"]["X-Diktyo-Signature"] == "sha256=" + hmac.new(b"geheim", h["body"], hashlib.sha256).hexdigest()
    # Geheimnis bleibt beim Speichern ohne Änderung erhalten
    cl.put(P, json={"webhook": True, "webhook_url": "http://192.0.2.5:8123/api/webhook/diktyo", "webhook_secret": MASK}, headers=H)
    with db() as c:
        runner.event(c, pid, "ip_conflict", None, name="Webhook", ip="192.0.2.41", who="x")
    notify.deliver(pid, force=True)
    assert sent[-1]["headers"]["X-Diktyo-Signature"] == "sha256=" + hmac.new(b"geheim", sent[-1]["body"], hashlib.sha256).hexdigest()

    class Bad:
        status_code = 500
        text = "kaputt"
    monkeypatch.setattr(httpx, "post", lambda *a, **k: Bad())
    with db() as c:
        runner.event(c, pid, "ip_conflict", None, name="Webhook", ip="192.0.2.42", who="y")
    notify.deliver(pid, force=True)
    assert "Webhook meldet HTTP 500" in cl.get(P).json()["last_error"]
