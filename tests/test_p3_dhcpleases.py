"""DHCP-Leases: Formate dnsmasq, ISC dhcpd, Kea-CSV und Kea-API; Abruf per SSH (nachgebildet), Übernahme in den Bestand
(neu im Posteingang, IP/Hostname aktuell, Online-Status unberührt), Pi-hole-Leases; Scan-Beobachtungen bleiben bei
Integrationsabfragen erhalten."""
import json
import time

import httpx

from app import integrations, sshcfg
from app.db import db, now
from app.drivers import dhcpleases, dnsfilter
from app.drivers.dhcpleases import DriverError
from tests.test_m6 import H, login

T = 1_800_000_000
DNSMASQ = f"""{T + 3600} 02:00:00:00:01:01 192.0.2.101 laptop-anna 01:02:00:00:00:01:01
0 02:00:00:00:01:02 192.0.2.102 * *
{T - 10} 02:00:00:00:01:03 192.0.2.103 alt *
"""
ISC = """# The format of this file is documented in the dhcpd.leases(5) manual page.
lease 192.0.2.110 {
  starts 4 2027/01/14 20:00:00;
  ends 4 2027/01/14 22:00:00;
  binding state active;
  hardware ethernet 02:00:00:00:01:10;
  client-hostname "nas";
}
lease 192.0.2.111 {
  ends never;
  binding state active;
  hardware ethernet 02:00:00:00:01:11;
  set vendor-class-identifier = "MSFT 5.0";
  client-hostname "PC-BUERO";
}
lease 192.0.2.112 {
  ends 4 2027/01/14 22:00:00;
  binding state free;
  hardware ethernet 02:00:00:00:01:12;
}
lease 192.0.2.110 {
  ends epoch 1800010000;
  binding state active;
  hardware ethernet 02:00:00:00:01:10;
  client-hostname "nas-neu";
}
"""
KEA = f"""address,hwaddr,client_id,valid_lifetime,expire,subnet_id,fqdn_fwd,fqdn_rev,hostname,state,user_context
192.0.2.120,02:00:00:00:01:20,,3600,{T + 1000},1,0,0,drucker.,0,
192.0.2.121,02:00:00:00:01:21,,3600,{T + 1000},1,0,0,tv,0,
192.0.2.121,02:00:00:00:01:21,,3600,{T + 1000},1,0,0,tv,2,
"""


def test_parsers():
    assert dhcpleases.detect(DNSMASQ) == "dnsmasq" and dhcpleases.detect(ISC) == "isc" and dhcpleases.detect(KEA) == "kea"
    assert dhcpleases.detect("irgendwas") is None
    fmt, ls = dhcpleases.parse(DNSMASQ, now=T)
    assert fmt == "dnsmasq" and ls == [dict(ip="192.0.2.101", mac="02:00:00:00:01:01", hostname="laptop-anna", expires=T + 3600),
                                       dict(ip="192.0.2.102", mac="02:00:00:00:01:02", hostname="", expires=None)]
    _, ls = dhcpleases.parse(ISC, now=T)
    assert {x["ip"]: (x["hostname"], x["expires"], x["vendor"]) for x in ls} == {"192.0.2.110": ("nas-neu", 1800010000, ""),
                                                                               "192.0.2.111": ("PC-BUERO", None, "MSFT 5.0")}
    _, ls = dhcpleases.parse(KEA, now=T)
    assert ls == [dict(ip="192.0.2.120", mac="02:00:00:00:01:20", hostname="drucker", expires=T + 1000)]  # tv: zuletzt zurückgenommen
    api = [{"result": 0, "arguments": {"leases": [
        {"ip-address": "192.0.2.130", "hw-address": "02:00:00:00:01:30", "hostname": "cam.", "cltt": T, "valid-lft": 3600, "state": 0},
        {"ip-address": "192.0.2.131", "hw-address": "02:00:00:00:01:31", "cltt": T - 7200, "valid-lft": 3600, "state": 0}]}}]
    assert dhcpleases.parse_kea_api(api, now=T) == [dict(ip="192.0.2.130", mac="02:00:00:00:01:30", hostname="cam", expires=T + 3600)]
    assert dhcpleases.parse_kea_api([{"result": 3, "text": "0 IPv4 lease(s) found."}]) == []
    try:
        dhcpleases.parse_kea_api([{"result": 1, "text": "unbekannter Befehl"}])
        raise AssertionError
    except DriverError as ex:
        assert "unbekannter Befehl" in str(ex)


def test_ssh_source_and_apply(monkeypatch):
    calls = []

    def fake_run(host, port, user, password, command, known=None, timeout=15, pkey=None, mode="auto"):
        calls.append(dict(host=host, port=port, user=user, command=command, mode=mode))
        text = DNSMASQ.replace(str(T + 3600), str(int(time.time()) + 3600)).replace(str(T - 10), str(int(time.time()) - 10))
        return "### /tmp/dhcp.leases\n" + text, "SHA256:abc"
    monkeypatch.setattr(sshcfg, "run", fake_run)
    cl = login("leases@x.de")
    pid = cl.post("/api/profiles", json={"name": "Leases"}, headers=H).json()["profile"]["id"]
    P = f"/api/profiles/{pid}"
    # bekanntes Gerät mit alter IP und Scan-Beobachtungen
    known = cl.post(f"{P}/devices", json={"name": "Laptop", "type": "laptop", "status": "confirmed", "mac": "02:00:00:00:01:01",
                                          "ips": [{"address": "192.0.2.50", "kind": "dhcp"}]}, headers=H).json()["id"]
    with db() as c:
        c.execute("UPDATE devices SET online=0, data=? WHERE id=?", (json.dumps({"seen": {"ports": [22, 443], "mdns_names": ["laptop"]},
                                                                              "ident": {"label": "Laptop", "confidence": 80, "type": "laptop"}}), known))
        iid = c.execute("""INSERT INTO integrations(profile_id, driver, name, host, username, secret, options, created) VALUES(?,?,?,?,?,?,?,?)""",
                        (pid, "dhcpleases", "OpenWrt-Leases", "192.0.2.1", "root", integrations.security.encrypt(json.dumps({"password": "x"})),
                         json.dumps({"source": "ssh", "cfg_schedule": "no"}), now())).lastrowid
    s = integrations.poll(iid)
    assert s == dict(leases=2, new=1, known=1), s
    assert calls[0]["mode"] == "exec" and "/tmp/dhcp.leases" in calls[0]["command"] and "/var/lib/kea/kea-leases4.csv" in calls[0]["command"]
    d = cl.get(f"{P}/devices/{known}").json()
    assert [i["address"] for i in d["ips"]] == ["192.0.2.101"] and d["hostname"] == "laptop-anna"
    assert d["online"] == 0  # Lease sagt nichts über die Erreichbarkeit
    assert d["seen"]["ports"] == [22, 443] and d["seen"]["mdns_names"] == ["laptop"]  # Scan-Beobachtungen bleiben
    assert d["lease"]["source"] == "OpenWrt-Leases" and d["lease"]["expires"]
    new = [x for x in cl.get(f"{P}/devices").json()["devices"] if x["status"] == "discovered"]
    assert [x["name"] for x in new] and new[0]["mac"] == "02:00:00:00:01:02"
    with db() as c:
        st = json.loads(c.execute("SELECT state FROM integrations WHERE id=?", (iid,)).fetchone()["state"])
        ev = c.execute("SELECT data FROM events WHERE profile_id=? AND kind='new_device'", (pid,)).fetchone()
    assert st["ssh_hostkey"] == "SHA256:abc" and st["result"]["info"]["format"] == "dnsmasq" and len(st["result"]["leases"]) == 2
    assert json.loads(ev["data"])["source"] == "dhcpleases"
    # eigener Pfad: nur dieser wird gelesen; ungültige Zeichen werden abgelehnt
    conf = dict(host="192.0.2.1", username="root", password="x", source="ssh", path="/srv/leases")
    dhcpleases.poll(conf, {})
    assert "for f in /srv/leases;" in calls[-1]["command"]
    try:
        dhcpleases.poll(dict(conf, path="/x; rm -rf /"), {})
        raise AssertionError
    except DriverError as ex:
        assert "ungültige Zeichen" in str(ex)
    monkeypatch.setattr(sshcfg, "run", lambda *a, **k: ("", "SHA256:abc"))
    try:
        dhcpleases.poll(dict(conf, path=""), {})
        raise AssertionError
    except DriverError as ex:
        assert "Keine lesbare Lease-Datei" in str(ex)


def test_kea_api_and_pihole_leases(monkeypatch):
    sent = {}

    class R:
        status_code = 200

        def json(self):
            return [{"result": 0, "arguments": {"leases": [{"ip-address": "192.0.2.140", "hw-address": "02:00:00:00:01:40", "hostname": "kamera",
                                                              "cltt": int(time.time()), "valid-lft": 3600, "state": 0}]}}]

    def fake_post(url, json=None, auth=None, timeout=None, verify=None):
        sent.update(url=url, body=json, auth=auth)
        return R()
    monkeypatch.setattr(httpx, "post", fake_post)
    res, metrics, _ = dhcpleases.poll(dict(source="kea", host="192.0.2.2", username="kea", password="pw"), {})
    assert sent["url"] == "http://192.0.2.2:8000/" and sent["body"]["command"] == "lease4-get-all" and sent["auth"] == ("kea", "pw")
    assert res["leases"][0]["hostname"] == "kamera" and metrics == {"leases": 1}

    # Pi-hole v6: Leases über die Pi-hole-Integration in den Posteingang
    cl = login("pihole-leases@x.de")
    pid = cl.post("/api/profiles", json={"name": "Pi-Leases"}, headers=H).json()["profile"]["id"]
    res = dict(info=dict(kind="pihole", version="6.0", blocking=True, window="24 h"), summary=dict(queries=0, blocked=0, pct=0, listed=0),
               clients=[], top_domains=[], leases=[dict(ip="192.0.2.150", mac="02:00:00:00:01:50", hostname="tablet", expires=int(time.time()) + 600)])
    monkeypatch.setattr(dnsfilter, "poll", lambda conf, state: (res, {}, state))
    with db() as c:
        iid = c.execute("""INSERT INTO integrations(profile_id, driver, name, host, secret, options, created) VALUES(?,?,?,?,?,?,?)""",
                        (pid, "dnsfilter", "Pi-hole", "192.0.2.53", integrations.security.encrypt(json.dumps({"password": "x"})),
                         json.dumps({"kind": "pihole"}), now())).lastrowid
    s = integrations.poll(iid)
    assert s["leases"] == 1 and s["new"] == 1
    devs = cl.get(f"/api/profiles/{pid}/devices").json()["devices"]
    assert devs[0]["mac"] == "02:00:00:00:01:50" and devs[0]["status"] == "discovered"
    # ausgeschaltet: nur Namen wie bisher
    with db() as c:
        c.execute("UPDATE integrations SET options=? WHERE id=?", (json.dumps({"kind": "pihole", "leases": "no"}), iid))
    res["leases"] = [dict(ip="192.0.2.151", mac="02:00:00:00:01:51", hostname="neu", expires=None)]
    s = integrations.poll(iid)
    assert "leases" not in s and len(cl.get(f"/api/profiles/{pid}/devices").json()["devices"]) == 1
