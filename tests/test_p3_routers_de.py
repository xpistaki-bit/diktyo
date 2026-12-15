"""Speedport, Vodafone Station (Sercomm/Technicolor) und TP-Link Deco/Archer gegen simulierte Geräte (nur Platzhalter-Adressen)."""
import base64
import hashlib
import json
import urllib.parse

import httpx
import pytest
from cryptography.hazmat.primitives.asymmetric import padding, rsa

from app import integrations
from app.db import db, now
from app.drivers import speedport, tplink, vodafone
from app.drivers.controller import DriverError
from tests.test_m6 import H, login

REAL = httpx.Client

CH = "ab" * 32  # Challenge des Speedport = Schlüssel für geschützte Seiten


def _kv(d):
    out = []
    for k, v in d.items():
        if isinstance(v, list):
            out += [{"varid": k, "varvalue": [{"varid": a, "varvalue": b} for a, b in x.items()]} for x in v]
        else:
            out.append({"varid": k, "varvalue": v})
    return out


def _speedport(monkeypatch, pw_ok=True, locked=False):
    seen = []

    def handler(req):
        path = req.url.path
        seen.append(path)
        if path == "/data/Status.json":
            return httpx.Response(200, text=speedport.encode(json.dumps(_kv(dict(device_name="Speedport Smart 4", firmware_version="010139.4.8.001.0", serial_number="S000000001",
                                                                                   dsl_downstream="250000", dsl_upstream="40000", onlinestatus="online", use_wlan="1", wlan_ssid="Testnetz")))))
        if path == "/data/DeviceList.json":
            return httpx.Response(200, text=speedport.encode(json.dumps(_kv(dict(
                addmlandevice=[dict(mdevice_mac="02:00:00:00:00:01", mdevice_ipv4="192.0.2.10", mdevice_name="NAS", mdevice_connected="1", mdevice_type="0")],
                addmwlandevice=[dict(mdevice_mac="02:00:00:00:00:02", mdevice_ipv4="192.0.2.11", mdevice_name="Handy", mdevice_connected="1", mdevice_type="1", mdevice_rssi="-61")],
                addmwlan5device=[dict(mdevice_mac="02:00:00:00:00:03", mdevice_ipv4="0.0.0.0", mdevice_name="Laptop", mdevice_connected="0", mdevice_type="2")],
            )))))
        if path in ("/", "/html/content/internet/con_ipdata.html"):
            return httpx.Response(200, text="<script>var httoken = 4711;</script>")
        if path == "/data/Login.json" and req.method == "POST":
            plain = _sp_plain(req.content.decode())
            if plain.startswith("getChallenge=1"):
                assert "httoken=4711" in plain
                return httpx.Response(200, text=speedport.encode(json.dumps(_kv(dict(challenge=CH)))))
            want = hashlib.sha256(f"{CH}:geheim".encode()).hexdigest()
            ok = pw_ok and plain == f"showpw=0&password={want}"
            res = dict(login="success") if ok else dict(login="failed", login_locked="120" if locked else "")
            return httpx.Response(200, text=speedport.encode(json.dumps(_kv(res))))
        if path == "/data/IPData.json":
            assert req.url.params.get("_tn") == "4711"
            return httpx.Response(200, text=speedport.encode(json.dumps(_kv(dict(public_ip_v4="198.51.100.7"))), CH))
        return httpx.Response(404)

    real = REAL
    monkeypatch.setattr(speedport.httpx, "Client", lambda **kw: real(transport=httpx.MockTransport(handler), **{k: v for k, v in kw.items() if k != "verify"}))
    return seen


def _sp_plain(hexdata):
    from cryptography.hazmat.primitives.ciphers.aead import AESCCM
    k = bytes.fromhex(speedport.DEFAULT_KEY)
    return AESCCM(k, tag_length=16).decrypt(k[:8], bytes.fromhex(hexdata), None).decode()


def test_speedport_crypto_roundtrip():
    data = json.dumps([{"varid": "a", "varvalue": "1"}])
    assert speedport.decode(speedport.encode(data)) == [{"varid": "a", "varvalue": "1"}]
    assert speedport.decode('[{"varid":"x","varvalue":"y"}]') == [{"varid": "x", "varvalue": "y"}]  # ältere Modelle: unverschlüsselt
    with pytest.raises(DriverError):
        speedport.decode("zz-kein-hex")


def test_speedport_poll_without_password(monkeypatch):
    seen = _speedport(monkeypatch)
    res, m, _ = speedport.poll({"host": "192.0.2.1"}, {})
    assert "/data/Login.json" not in seen  # ohne Passwort keine Anmeldung
    assert res["info"]["model"] == "Speedport Smart 4" and res["info"]["vendor"] == "Telekom"
    assert res["wan"] == {"connected": True, "max_down": 250_000_000, "max_up": 40_000_000}
    by = {c["name"]: c for c in res["clients"]}
    assert by["NAS"]["medium"] == "lan" and by["Handy"]["band"] == "2.4 GHz" and by["Handy"]["signal"] == "-61 dBm"
    assert by["Laptop"]["band"] == "5 GHz" and not by["Laptop"]["online"] and by["Laptop"]["ip"] == ""
    assert m == {"clients": 2}


def test_speedport_login_ipdata_and_lock(monkeypatch):
    _speedport(monkeypatch)
    st = {}
    res, _, st = speedport.poll({"host": "192.0.2.1", "password": "geheim"}, st)
    assert res["wan"]["ip"] == "198.51.100.7" and "login_note" not in res
    _speedport(monkeypatch, pw_ok=False, locked=True)
    seen = []
    res, _, st = speedport.poll({"host": "192.0.2.1", "password": "falsch"}, st)
    assert "gesperrt" in res["login_note"] and st["login_paused_until"]
    # in der Pause kein weiterer Anmeldeversuch (Sperre am Gerät nicht verlängern)
    seen = _speedport(monkeypatch, pw_ok=False)
    speedport.poll({"host": "192.0.2.1", "password": "falsch"}, st)
    assert "/data/Login.json" not in seen
    with pytest.raises(DriverError):
        speedport.test({"host": "192.0.2.1", "password": "falsch"})


# ------------------------------------------------------------ Vodafone
def _vf_mock(monkeypatch, kind, already=False, bad=False):
    calls = []

    def handler(req):
        path = req.url.path
        calls.append((req.method, path))
        if kind == "technicolor":
            if path == "/api/v1/login_conf":
                return httpx.Response(200, json={"error": "ok", "data": {"ModelName": "TG3442DE"}})
            if path == "/api/v1/session/login":
                f = dict(urllib.parse.parse_qsl(req.content.decode()))
                if f["password"] == "seeksalthash":
                    return httpx.Response(200, json={"error": "error", "message": "MSG_LOGIN_150"} if already else {"error": "ok", "salt": "s1", "saltwebui": "s2"})
                ok = f["password"] == vodafone.technicolor_hash("geheim", "s1", "s2")
                return httpx.Response(200, json={"error": "ok" if ok else "error", "message": "" if ok else "MSG_LOGIN_1"})
            if path == "/api/v1/session/menu":
                return httpx.Response(200, json={})
            if path == "/api/v1/host/hostTbl":
                return httpx.Response(200, json={"data": {"hostTbl": [
                    {"physaddress": "02:00:00:00:00:21", "ipaddress": "192.0.2.21", "hostname": "TV", "active": "true", "layer1interface": "Ethernet"},
                    {"physaddress": "02:00:00:00:00:22", "ipaddress": "192.0.2.22", "hostname": "Tablet", "active": "false", "layer1interface": "WiFi 5G"}]}})
            if path == "/api/v1/sta_status":
                return httpx.Response(200, json={"data": {"serialnumber": "T0001", "firmwareversion": "01.05.063.13", "hardwaretype": "TG3442DE", "CMStatus": "OPERATIONAL"}})
            if path == "/api/v1/session/logout":
                return httpx.Response(200, json={})
            return httpx.Response(404)
        # Sercomm
        if path == "/api/v1/login_conf":
            return httpx.Response(404, text="nope")
        if path == "/login.html":
            return httpx.Response(200, text="<script>var csrf_token = 'tok123';</script>")
        assert req.url.params.get("csrf_token") == "tok123"
        if path == "/data/user_lang.json":
            return httpx.Response(200, json=[{"encryption_key": "k3y"}, {"salt": "x"}])
        if path == "/data/reset.json":
            return httpx.Response(200, text="1")
        if path == "/data/login.json":
            f = dict(urllib.parse.parse_qsl(req.content.decode()))
            if already:
                return httpx.Response(200, text="2")
            ok = f["LoginName"] == vodafone.sercomm_hash("admin", "k3y") and f["LoginPWD"] == vodafone.sercomm_hash("geheim", "k3y") and not bad
            return httpx.Response(200, text="1" if ok else "3")
        if path == "/data/overview.json":
            return httpx.Response(200, json=[{"wifi_user": "on|Smartphone|Handy|02:00:00:00:00:31|192.0.2.31|x|5GHz;"}, {"wifi_guest": "on|Laptop|Gast|02:00:00:00:00:32|192.0.2.32|x|2.4GHz;"},
                                             {"ethernet": "Desktop|PC|02:00:00:00:00:33|192.0.2.33|||;"}, {"wan_status": "up"}])
        if path == "/data/user_data.json":
            return httpx.Response(200, json=[{"sys_firmware_version": "AR01.04.105.09_082722_7245.SIP.10.LG.X1"}, {"sys_serial_number": "V0001"}])
        if path == "/data/statussupportstatus.json":
            return httpx.Response(200, json=[{"sys_hardware_version": "SHG3000"}])
        return httpx.Response(404)

    real = REAL
    monkeypatch.setattr(vodafone, "_client", lambda base: real(base_url=base, transport=httpx.MockTransport(handler), headers=vodafone.HEADERS))
    return calls


def test_vodafone_sercomm(monkeypatch):
    _vf_mock(monkeypatch, "sercomm")
    st = {}
    res, m, st = vodafone.poll({"host": "192.0.2.1", "username": "admin", "password": "geheim"}, st)
    assert st["variant"] == "sercomm" and res["info"]["variant"] == "Sercomm" and res["info"]["vendor"] == "Vodafone"
    assert res["info"]["serial"] == "V0001" and res["firmware"]["installed"].startswith("AR01") and res["wan"]["connected"] is True
    by = {c["name"]: c for c in res["clients"]}
    assert by["Handy"]["medium"] == "wlan" and by["Handy"]["band"] == "5 GHz" and by["Gast"]["guest"] and by["PC"]["medium"] == "lan" and by["PC"]["ip"] == "192.0.2.33"
    assert m == {"clients": 3}


def test_vodafone_sercomm_errors(monkeypatch):
    _vf_mock(monkeypatch, "sercomm", already=True)
    with pytest.raises(DriverError, match="schon jemand"):
        vodafone.poll({"host": "192.0.2.1", "password": "geheim"}, {})
    _vf_mock(monkeypatch, "sercomm", bad=True)
    with pytest.raises(DriverError, match="abgelehnt"):
        vodafone.poll({"host": "192.0.2.1", "password": "geheim"}, {})
    with pytest.raises(DriverError, match="Passwort"):
        vodafone.poll({"host": "192.0.2.1"}, {})


def test_vodafone_technicolor(monkeypatch):
    calls = _vf_mock(monkeypatch, "technicolor")
    res, m, st = vodafone.poll({"host": "192.0.2.1", "username": "admin", "password": "geheim"}, {})
    assert st["variant"] == "technicolor" and res["info"]["model"] == "Vodafone Station TG3442DE" and res["info"]["serial"] == "T0001"
    assert ("POST", "/api/v1/session/logout") in calls and res["wan"]["connected"] is True
    by = {c["name"]: c for c in res["clients"]}
    assert by["TV"]["medium"] == "lan" and by["Tablet"]["medium"] == "wlan" and not by["Tablet"]["online"] and m == {"clients": 1}
    _vf_mock(monkeypatch, "technicolor", already=True)
    with pytest.raises(DriverError, match="schon jemand"):
        vodafone.poll({"host": "192.0.2.1", "password": "geheim"}, {})


# ------------------------------------------------------------ TP-Link
class FakeTP:
    """Simuliert die verschlüsselte LuCI-Anmeldung: RSA-Schlüssel, AES-Rumpf, Signatur mit k/i/h/s."""

    def __init__(self, deco=True, pw="geheim"):
        self.deco, self.pw = deco, pw
        self.kp = rsa.generate_private_key(public_exponent=65537, key_size=1024)
        self.ks = rsa.generate_private_key(public_exponent=65537, key_size=1024)
        self.crypto, self.logged_out = None, False
        self.block = "result" if deco else "data"

    @staticmethod
    def _pub(k):
        n = k.public_key().public_numbers()
        return [format(n.n, "x"), format(n.e, "x")]

    def _sign(self, sign):
        raw = bytes.fromhex(sign)
        return b"".join(self.ks.decrypt(raw[i:i + 128], padding.PKCS1v15()) for i in range(0, len(raw), 128)).decode()

    def _reply(self, obj, cookie=None):
        return httpx.Response(200, json={"data": self.crypto.aes_encrypt(json.dumps(obj))}, headers={"set-cookie": cookie} if cookie else {})

    def __call__(self, req):
        raw = urllib.parse.unquote(req.url.raw_path.decode())
        form = req.url.params.get("form")
        if ";stok=/login" in raw and form == "keys":
            return httpx.Response(200, json={self.block: {"password": self._pub(self.kp)}})
        if ";stok=/login" in raw and form == "auth":
            return httpx.Response(200, json={self.block: {"seq": 100, "key": self._pub(self.ks)}})
        f = dict(urllib.parse.parse_qsl(req.content.decode()))
        sig = dict(urllib.parse.parse_qsl(self._sign(f["sign"])))
        if ";stok=/login" in raw and form == "login":
            self.crypto = tplink.Crypto(sig["k"].encode(), sig["i"].encode())
            assert int(sig["s"]) == 100 + len(f["data"])
            body = self.crypto.aes_decrypt(f["data"])
            crypted = json.loads(body)["params"]["password"] if self.deco else dict(urllib.parse.parse_qsl(body))["password"]
            ok = self.kp.decrypt(bytes.fromhex(crypted), padding.PKCS1v15()).decode() == self.pw
            assert not ok or sig["h"] == hashlib.md5(("admin" + self.pw).encode()).hexdigest()
            if not ok:
                return httpx.Response(200, json={"data": self.crypto.aes_encrypt(json.dumps({"error_code": -5002}))})
            return self._reply({"error_code": 0, "success": True, self.block: {"stok": "st0k"}}, "sysauth=abc123; path=/")
        assert ";stok=st0k/" in raw and req.headers.get("cookie") == "sysauth=abc123" and "k" not in sig
        payload = json.loads(self.crypto.aes_decrypt(f["data"]))
        ok = {"error_code": 0} if self.deco else {"success": True}
        if "form=logout" in raw:
            self.logged_out = True
            return self._reply({**ok, self.block: {}})
        data = {}
        if form == "device_list":
            data = {"device_list": [
                {"mac": "02-00-00-00-00-41", "device_ip": "192.0.2.41", "nickname": base64.b64encode("Wohnzimmer".encode()).decode(), "device_model": "X50", "role": "master",
                 "software_ver": "1.2.3 Build 2024", "hardware_ver": "1.0", "group_status": "connected"},
                {"mac": "02-00-00-00-00-42", "device_ip": "192.0.2.42", "nickname": base64.b64encode("Keller".encode()).decode(), "device_model": "X50", "role": "slave",
                 "previous": "02-00-00-00-00-41", "group_status": "connected", "software_ver": "1.2.3"}]}
        elif form == "client_list":
            assert payload["params"]["device_mac"] == "default"
            data = {"client_list": [
                {"mac": "02-00-00-00-00-51", "ip": "192.0.2.51", "name": base64.b64encode("Handy".encode()).decode(), "online": True, "wire_type": "wireless",
                 "connection_type": "band5", "interface": "main", "access_host": "02-00-00-00-00-42"},
                {"mac": "02-00-00-00-00-52", "ip": "192.0.2.52", "name": "TkFT", "online": True, "wire_type": "wired"}]}
        elif form == "wan_ipv4":
            data = {"wan": {"ip_info": {"ip": "198.51.100.9"}}}
        elif form == "all":
            assert "operation=read" in raw  # Archer: Parameter zusätzlich in der Adresse
            data = {"lan_macaddr": "02-00-00-00-00-61", "wan_ipv4_ipaddr": "198.51.100.10",
                    "access_devices_wired": [{"macaddr": "02-00-00-00-00-62", "ipaddr": "192.0.2.62", "hostname": "PC", "wire_type": "wired"}],
                    "access_devices_wireless_host": [{"macaddr": "02-00-00-00-00-63", "ipaddr": "192.0.2.63", "hostname": "Handy", "wire_type": "5G"}],
                    "access_devices_wireless_guest": [{"macaddr": "02-00-00-00-00-64", "ipaddr": "192.0.2.64", "hostname": "Gast", "wire_type": "2.4G"}]}
        elif form == "upgrade":
            data = {"model": "AX55", "firmware_version": "1.1.0 Build 20230101", "hardware_version": "Archer AX55 v1.0"}
        return self._reply({**ok, self.block: data})


def _tp(monkeypatch, fake):
    real = REAL
    monkeypatch.setattr(tplink.httpx, "Client", lambda **kw: real(transport=httpx.MockTransport(fake), **{k: v for k, v in kw.items() if k != "verify"}))


def test_tplink_deco(monkeypatch):
    fake = FakeTP(deco=True)
    _tp(monkeypatch, fake)
    res, m, _ = tplink.poll({"host": "192.0.2.41", "kind": "deco", "password": "geheim"}, {})
    assert fake.logged_out and res["info"]["vendor"] == "TP-Link" and res["info"]["model"] == "Deco X50" and res["info"]["name"] == "Wohnzimmer"
    assert [n["name"] for n in res["nodes"]] == ["Wohnzimmer", "Keller"] and res["nodes"][1]["parent_ap"] == "02:00:00:00:00:41"
    by = {c["mac"]: c for c in res["clients"]}
    assert by["02:00:00:00:00:51"]["name"] == "Handy" and by["02:00:00:00:00:51"]["band"] == "5 GHz" and by["02:00:00:00:00:51"]["parent_ap"] == "02:00:00:00:00:42"
    assert by["02:00:00:00:00:52"]["medium"] == "lan" and by["02:00:00:00:00:52"]["name"] == "NAS"
    assert res["wan"] == {"ip": "198.51.100.9", "connected": True} and m == {"clients": 2}


def test_tplink_archer_and_wrong_password(monkeypatch):
    fake = FakeTP(deco=False)
    _tp(monkeypatch, fake)
    res, _, _ = tplink.poll({"host": "192.0.2.61", "kind": "archer", "username": "admin", "password": "geheim"}, {})
    assert res["info"]["model"] == "Archer AX55" and res["info"]["mac"] == "02:00:00:00:00:61" and res["firmware"]["installed"].startswith("1.1.0")
    by = {c["name"]: c for c in res["clients"]}
    assert by["PC"]["medium"] == "lan" and by["Handy"]["band"] == "5 GHz" and by["Gast"]["guest"] and by["Gast"]["band"] == "2.4 GHz"
    _tp(monkeypatch, FakeTP(deco=True, pw="anders"))
    with pytest.raises(DriverError, match="Passwort"):
        tplink.poll({"host": "192.0.2.41", "kind": "deco", "password": "geheim"}, {})


def test_b64name():
    assert tplink.b64name(base64.b64encode("Küche".encode()).decode()) == "Küche"
    assert tplink.b64name("Laptop") == "Laptop"  # kein gültiges Base64 -> unverändert


# ------------------------------------------------------------ Übernahme in díktyo
def test_speedport_apply_and_view(monkeypatch):
    _speedport(monkeypatch)
    cl = login("speedport@x.de")
    pid = cl.post("/api/profiles", json={"name": "Telekom"}, headers=H).json()["profile"]["id"]
    with db() as c:
        iid = c.execute("""INSERT INTO integrations(profile_id, driver, name, host, username, secret, options, created) VALUES(?,?,?,?,?,?,?,?)""",
                        (pid, "speedport", "Speedport", "192.0.2.1", "", integrations.security.encrypt(json.dumps({})), json.dumps({}), now())).lastrowid
    s = integrations.poll(iid)
    assert s["device_id"] and s["new"] >= 2
    devs = cl.get(f"/api/profiles/{pid}/devices").json()
    devs = devs.get("devices", devs) if isinstance(devs, dict) else devs
    by = {d["name"]: d for d in devs}
    assert by["Speedport Smart 4"]["manufacturer"] == "Telekom" and by["Speedport Smart 4"]["type"] == "router"
    view = cl.get(f"/api/profiles/{pid}/integrations").json()
    view = view.get("integrations", view) if isinstance(view, dict) else view
    r = next(x for x in view if x["id"] == iid)["result"]
    assert r["online"] == 2 and r["wan"]["max_down"] == 250_000_000 and r["bands"].get("2.4 GHz") == 1
    dash = cl.get(f"/api/profiles/{pid}/dashboard").json()
    assert "speedport" in json.dumps(dash) or dash  # Dashboard lädt mit dem neuen WAN-Treiber
