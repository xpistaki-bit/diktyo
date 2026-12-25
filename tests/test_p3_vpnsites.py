"""VPN-Standorte (Tailscale per SSH): überwachte Standort-Verbindungen mit tailscale ping (Laufzeit, direkt/Relay),
Datenmenge je Teilnehmer aus RxBytes/TxBytes, Wegwechsel im Verlauf, Meldungen vpn_link, Übersicht und Gerätedialog."""
import copy
import json

from app import integrations, notify, sshcfg
from app.db import db, now
from app.drivers import overlay
from tests.test_m6 import H, login

BASE = {"Version": "1.106.6-t", "CurrentTailnet": {"Name": "example.org"},
        "Self": {"ID": "n1", "HostName": "ts-home", "DNSName": "ts-home.tail0.ts.net.", "TailscaleIPs": ["100.64.0.1"], "OS": "linux", "Online": True,
                 "PrimaryRoutes": ["192.0.2.0/24"]},
        "Peer": {"k2": {"ID": "n2", "HostName": "ferienhaus-pi", "DNSName": "ferienhaus-pi.tail0.ts.net.", "TailscaleIPs": ["100.64.0.2"], "OS": "linux",
                        "Online": True, "CurAddr": "198.51.100.7:41641", "Relay": "fra", "RxBytes": 1000, "TxBytes": 500,
                        "PrimaryRoutes": ["198.51.100.0/24"]},
                 "k3": {"ID": "n3", "HostName": "handy", "TailscaleIPs": ["100.64.0.3"], "OS": "android", "Online": True, "CurAddr": "",
                        "Relay": "ams", "RxBytes": 0, "TxBytes": 0}}}


def pong(n, via):
    return "".join(f"pong from ferienhaus-pi (100.64.0.2) via {via} in {ms}ms\n" for ms in (10, 20, 30)[:n])


def fake_run(status, pings):
    """sshcfg.run-Ersatz: merkt sich den Befehl, liefert Status-JSON und je Ziel die Ping-Ausgabe."""
    seen = {}

    def run(host, port, user, password, command, known=None, timeout=15, pkey=None, mode="auto"):
        seen.update(command=command, timeout=timeout)
        out = json.dumps(status)
        for target, text in pings.items():
            if f"tailscale ping -c 3 --until-direct=false --timeout 2s {target}" in command:
                out += f"\n{overlay.PING_MARK}{target}\n{text}"
        return out, "SHA256:fp"
    return run, seen


def test_sites_parsing():
    assert overlay.parse_sites("ferienhaus-pi=Ferienhaus, 100.64.0.9; $(reboot)=x, a b, ferienhaus-pi") == [
        ("ferienhaus-pi", "Ferienhaus"), ("100.64.0.9", "100.64.0.9")]
    cmd = overlay.ping_command(["ferienhaus-pi", "x;rm -rf /"])
    assert cmd.count("tailscale ping") == 1 and "rm -rf" not in cmd
    p = overlay.parse_pings(f"{overlay.PING_MARK}a\n{pong(2, '198.51.100.7:41641')}{overlay.PING_MARK}b\n"
                            f"pong from b (100.64.0.5) via DERP(fra) in 40ms\n{overlay.PING_MARK}c\nping \"100.64.0.6\" timed out\nno reply\n")
    assert p["a"] == dict(rtt=15.0, sent=3, got=2, loss=33, via="direct", relay="", endpoint="198.51.100.7:41641")
    assert p["b"]["via"] == "relay" and p["b"]["relay"] == "fra" and p["b"]["rtt"] == 40.0
    assert p["c"]["got"] == 0 and p["c"]["loss"] == 100 and p["c"]["rtt"] is None


def test_driver_sites_and_rates(monkeypatch):
    conf = dict(kind="tailscale_ssh", host="192.0.2.10", username="root", password="x", sites="ferienhaus-pi=Ferienhaus, fehlt")
    run, seen = fake_run(BASE, {"ferienhaus-pi": pong(3, "198.51.100.7:41641")})
    monkeypatch.setattr(sshcfg, "run", run)
    res, values, st = overlay.poll(conf, {})
    assert "--timeout 2s ferienhaus-pi" in seen["command"] and "--timeout 2s fehlt" in seen["command"] and seen["timeout"] == 31
    fh, missing = res["info"]["sites"]
    assert fh["status"] == "direct" and fh["rtt"] == 20.0 and fh["label"] == "Ferienhaus" and fh["key"] == "ts-n2" and fh["loss"] == 0
    assert missing["status"] == "offline" and not missing["found"]
    assert "rx" not in values and st["ctr"]["ts-n2"][1:] == [1000, 500]  # erste Abfrage: noch keine Rate
    # zweite Abfrage 60 s später: Rate aus der Differenz
    st["ctr"]["ts-n2"][0] -= 60
    st["ctr"]["ts-n3"][0] -= 60
    status = copy.deepcopy(BASE)
    status["Peer"]["k2"].update(RxBytes=1000 + 7500, TxBytes=500 + 750)
    monkeypatch.setattr(sshcfg, "run", fake_run(status, {"ferienhaus-pi": pong(3, "DERP(fra)")})[0])
    res, values, st = overlay.poll(conf, st)
    fh = res["info"]["sites"][0]
    assert fh["status"] == "relay" and fh["relay"] == "fra"
    assert abs(fh["rx_bps"] - 1000) <= 20 and abs(fh["tx_bps"] - 100) <= 5 and abs(values["rx"] - 1000) <= 20
    # ohne Ping (Option aus): Zustand aus CurAddr
    res, _, _ = overlay.poll(dict(conf, ping="no"), st)
    assert res["info"]["sites"][0]["status"] == "direct" and res["info"]["sites"][0]["pinged"] is False
    # Zähler zurückgesetzt (tailscaled neu gestartet): keine negative Rate
    status["Peer"]["k2"].update(RxBytes=10, TxBytes=10)
    monkeypatch.setattr(sshcfg, "run", fake_run(status, {})[0])
    res, _, _ = overlay.poll(dict(conf, ping="no"), st)
    assert res["nodes"][1]["rx_bps"] is None


def test_site_monitoring(monkeypatch):
    cl = login("vpnsite@x.de")
    pid = cl.post("/api/profiles", json={"name": "Standorte"}, headers=H).json()["profile"]["id"]
    P = f"/api/profiles/{pid}"
    cl.post(f"{P}/devices", json={"name": "Router", "type": "router", "ips": [{"address": "192.0.2.1"}]}, headers=H)
    with db() as c:
        iid = c.execute("INSERT INTO integrations(profile_id, driver, name, host, username, secret, options, created) VALUES(?,?,?,?,?,?,?,?)",
                        (pid, "overlay", "Tailscale", "192.0.2.10", "root", integrations.security.encrypt(json.dumps({"password": "x"})),
                         json.dumps({"kind": "tailscale_ssh", "sites": "ferienhaus-pi=Ferienhaus"}), now())).lastrowid
    status = copy.deepcopy(BASE)

    def step(pings, **peer):
        status["Peer"]["k2"].update(peer)
        monkeypatch.setattr(sshcfg, "run", fake_run(status, {"ferienhaus-pi": pings})[0])
        return integrations.poll(iid)

    def age(seconds):  # Beginn des aktuellen Zustands zurückdatieren
        with db() as c:
            st = json.loads(c.execute("SELECT state FROM integrations WHERE id=?", (iid,)).fetchone()["state"])
            st["vpn_sites"]["ferienhaus-pi"]["since"] -= seconds
            c.execute("UPDATE integrations SET state=? WHERE id=?", (json.dumps(st), iid))

    def events():
        with db() as c:
            return [json.loads(r["data"])["text_de"] for r in c.execute("SELECT data FROM events WHERE profile_id=? AND kind='vpn_link' ORDER BY id", (pid,))]

    s = step(pong(3, "198.51.100.7:41641"))
    assert s["sites"] == 1 and s["sites_ok"] == 1
    did = cl.get(f"{P}/devices").json()["devices"]
    did = next(d["id"] for d in did if d["name"] == "ferienhaus-pi")
    # Wechsel auf Relay: Verlauf, nach 30 min Meldung (nur einmal)
    step(pong(3, "DERP(fra)"), CurAddr="")
    hist = [x for x in cl.get(f"{P}/history?device_id={did}").json()["items"] if x.get("field") == "vpn"]
    assert hist and hist[0]["old"] == "direkt (198.51.100.7)" and hist[0]["new"] == "Relay fra" and hist[0]["source"] == "tailscale_ssh"
    assert events() == []
    age(integrations.SITE_RELAY_S)
    step(pong(3, "DERP(fra)"))
    step(pong(3, "DERP(fra)"))
    assert len(events()) == 1 and events()[0].startswith("seit 30 min nur über Relay fra")
    # getrennt: schlimmer als gemeldet -> nach 5 min eigene Meldung
    step("ping \"100.64.0.2\" timed out\nno reply\n", Online=False)
    age(integrations.SITE_DOWN_S)
    step("no reply\n", Online=False)
    assert events()[-1].startswith("getrennt seit 5 min")
    dash = cl.get(f"{P}/dashboard").json()
    site = dash["vpn_sites"][0]
    assert site["status"] == "offline" and site["label"] == "Ferienhaus" and site["device_id"] == did
    assert any(x["id"] == "vpn" for x in dash["layout"]["items"])
    # wieder direkt: Entwarnung mit Laufzeit
    step(pong(3, "198.51.100.7:41641"), Online=True, CurAddr="198.51.100.7:41641")
    assert events()[-1] == "wieder verbunden (direkt, 20 ms)" and len(events()) == 3
    with db() as c:
        ev = c.execute("SELECT device_id, data FROM events WHERE profile_id=? AND kind='vpn_link' ORDER BY id DESC", (pid,)).fetchone()
    assert ev["device_id"] == did and json.loads(ev["data"])["name"] == "Ferienhaus"
    # Messreihen und Gerätedialog
    q = cl.get(f"{P}/metrics?keys=d{did}:vpn_rtt&since=3600").json()["series"][f"d{did}:vpn_rtt"]
    assert q and q[-1][1] == 20.0
    hv = cl.get(f"{P}/devices/{did}/health").json()["vpn"]
    assert hv["site"] == "Ferienhaus" and hv["direct"] is True and hv["rtt"] is True and hv["traffic"] is True
    assert cl.get(f"{P}/dashboard").json()["vpn_sites"][0]["spark"]


def test_notify_kind():
    assert "vpn_link" in notify.KINDS and "vpn_link" in notify.DEFAULT_KINDS
    de, en, _, _ = notify.KINDS["vpn_link"]
    assert de.format(service="Tailscale", name="Ferienhaus", text_de="getrennt seit 5 min") == "Tailscale-Standort Ferienhaus: getrennt seit 5 min"
    assert en.format(service="Tailscale", name="Ferienhaus", text_en="x") == "Tailscale site Ferienhaus: x"
