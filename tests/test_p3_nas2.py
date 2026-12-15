"""NAS: TrueNAS über JSON-RPC (WebSocket, Fallback auf REST, kein Schlüssel ohne TLS) und QNAP (QTS-Web-API) gegen
nachgebildete Schnittstellen."""
import base64

import httpx
import pytest

from app.drivers import nas, wsclient
from app.drivers.controller import DriverError

REAL_CLIENT = httpx.Client
TN = {"system.info": {"version": "TrueNAS-25.04.1", "hostname": "truenas", "uptime_seconds": 7200, "system_product": "Mini R"},
      "pool.query": [{"name": "tank", "status": "ONLINE", "healthy": True, "size": 1000, "allocated": 950}],
      "disk.query": [{"name": "sda", "model": "IronWolf Pro", "serial": "S1", "size": 8000}],
      "disk.temperatures": {"sda": 41},
      "alert.list": [{"level": "WARNING", "formatted": "Scrub überfällig", "dismissed": False, "uuid": "w1"}],
      "service.query": [{"service": "cifs", "state": "RUNNING", "enable": True}],
      "app.query": []}


class FakeWS:
    instances = []
    mode = "ok"

    def __init__(self, url, timeout=10, verify=True):
        if FakeWS.mode == "nows":
            raise wsclient.WSError(f"Kein WebSocket unter {url} (HTTP/1.1 404 Not Found)")
        self.url, self.sent, self.out = url, [], []
        FakeWS.instances.append(self)

    def send(self, obj):
        self.sent.append(obj)
        m, i = obj["method"], obj["id"]
        self.out.append({"jsonrpc": "2.0", "method": "collection_update", "params": {}})  # Benachrichtigung dazwischen
        if m == "auth.login_with_api_key":
            self.out.append({"jsonrpc": "2.0", "id": i, "result": obj["params"] == ["KEY"]})
        elif m == "app.query" and FakeWS.mode == "noapps":
            self.out.append({"jsonrpc": "2.0", "id": i, "error": {"code": -32601, "message": "Method not found"}})
        else:
            self.out.append({"jsonrpc": "2.0", "id": i, "result": TN[m]})

    def recv_json(self):
        return self.out.pop(0)

    def close(self):
        pass


def test_truenas_jsonrpc(monkeypatch):
    monkeypatch.setattr(wsclient, "WebSocket", FakeWS)
    FakeWS.mode, FakeWS.instances = "noapps", []
    res, metrics, _ = nas.poll(dict(kind="truenas", host="192.0.2.21", password="KEY"), {})
    ws = FakeWS.instances[0]
    assert ws.url == "wss://192.0.2.21:443/api/current" and ws.sent[0]["method"] == "auth.login_with_api_key"
    assert res["info"]["api"] == "jsonrpc" and res["info"]["model"] == "Mini R" and res["info"]["version"] == "TrueNAS-25.04.1"
    assert res["disks"][0]["temp"] == 41 and res["services"] == [dict(name="cifs", running=True)]
    assert {p["key"] for p in res["problems"]} == {"full:tank", "alert:w1"} and metrics["vol:tank:pct"] == 95.0
    # falscher Schlüssel
    with pytest.raises(DriverError, match="API-Schlüssel abgelehnt"):
        nas.poll(dict(kind="truenas", host="192.0.2.21", password="x"), {})
    # ohne HTTPS: kein Schlüssel über ws:// (TrueNAS würde ihn widerrufen)
    with pytest.raises(DriverError, match="nur über HTTPS"):
        nas.poll(dict(kind="truenas", api="jsonrpc", https="no", host="192.0.2.21", password="KEY"), {})
    # ältere Version ohne /api/current: automatisch -> REST, fest JSON-RPC -> verständlicher Fehler
    FakeWS.mode = "nows"
    with pytest.raises(DriverError, match="erst ab TrueNAS 25.04"):
        nas.poll(dict(kind="truenas", api="jsonrpc", host="192.0.2.21", password="KEY"), {})
    seen = []

    def rest(req):
        seen.append(req.url.path)
        p = req.url.path.removeprefix("/api/v2.0")
        data = {"/system/info": TN["system.info"], "/pool": TN["pool.query"]}.get(p)
        return httpx.Response(200, json=data) if data is not None else httpx.Response(404)

    monkeypatch.setattr(nas.httpx, "Client", lambda *a, **kw: REAL_CLIENT(*a, transport=httpx.MockTransport(rest), **{k: v for k, v in kw.items() if k != "verify"}))
    res, _, _ = nas.poll(dict(kind="truenas", host="192.0.2.21", password="KEY"), {})
    assert res["info"]["api"] == "rest" and "/api/v2.0/system/info" in seen


QS = {"logged_out": False}


def qnap(req):
    p, q = req.url.path, dict(req.url.params)
    if p == "/cgi-bin/authLogin.cgi":
        if q.get("user") == "zwei":
            return httpx.Response(200, text="<QDocRoot><authPassed><![CDATA[0]]></authPassed><need_2sv><![CDATA[1]]></need_2sv></QDocRoot>")
        ok = q.get("user") == "diktyo" and base64.b64decode(q["pwd"]).decode() == "geheim"
        return httpx.Response(200, text=f"<QDocRoot><authPassed><![CDATA[{1 if ok else 0}]]></authPassed>"
                                        f"<authSid><![CDATA[{'SID9' if ok else ''}]]></authSid></QDocRoot>")
    if p == "/cgi-bin/authLogout.cgi":
        QS["logged_out"] = True
        return httpx.Response(200, text="<QDocRoot/>")
    assert q.get("sid") == "SID9"
    if p == "/cgi-bin/management/manaRequest.cgi":
        return httpx.Response(200, text="""<QDocRoot><authPassed><![CDATA[1]]></authPassed>
            <model><modelName><![CDATA[TS-453D]]></modelName><displayModelName><![CDATA[TS-453D]]></displayModelName></model>
            <firmware><version><![CDATA[5.2.1]]></version><build><![CDATA[20241008]]></build></firmware>
            <func><ownContent><root><server_name><![CDATA[qnap]]></server_name><cpu_usage><![CDATA[12.5 %]]></cpu_usage>
            <total_memory><![CDATA[8000.0]]></total_memory><free_memory><![CDATA[2000.0]]></free_memory><sys_tempc>44</sys_tempc>
            <uptime_day>2</uptime_day><uptime_hour>1</uptime_hour><uptime_min>0</uptime_min><uptime_sec>5</uptime_sec></root></ownContent></func></QDocRoot>""")
    if p == "/cgi-bin/management/chartReq.cgi":
        return httpx.Response(200, text="""<QDocRoot><volumeList>
            <volume><volumeValue>1</volumeValue><volumeLabel><![CDATA[DataVol1]]></volumeLabel><volumeStatus><![CDATA[Ready]]></volumeStatus></volume>
            <volume><volumeValue>2</volumeValue><volumeLabel><![CDATA[Backup]]></volumeLabel><volumeStatus><![CDATA[Degraded]]></volumeStatus></volume>
            </volumeList><volumeUseList>
            <volumeUse><volumeValue>1</volumeValue><total_size>1000</total_size><free_size>400</free_size></volumeUse>
            <volumeUse><volumeValue>2</volumeValue><total_size>2000</total_size><free_size>1900</free_size></volumeUse>
            </volumeUseList></QDocRoot>""")
    if p == "/cgi-bin/disk/qsmart.cgi":
        return httpx.Response(200, text="""<QDocRoot><Disk_Info>
            <entry><HDNo>1</HDNo><Disk_Alias><![CDATA[Disk 1]]></Disk_Alias><Model><![CDATA[WD40EFRX]]></Model><Health><![CDATA[OK]]></Health>
              <Temperature><oC>36</oC><oF>96</oF></Temperature><Capacity><![CDATA[3.64 TB]]></Capacity></entry>
            <entry><HDNo>2</HDNo><Disk_Alias><![CDATA[Disk 2]]></Disk_Alias><Model><![CDATA[WD40EFRX]]></Model><Health><![CDATA[Warning]]></Health>
              <Temperature><oC>57</oC><oF>135</oF></Temperature><Capacity><![CDATA[3.64 TB]]></Capacity></entry>
            </Disk_Info></QDocRoot>""")
    if p == "/cgi-bin/sys/sysRequest.cgi":
        return httpx.Response(200, text="<QDocRoot><func><ownContent><newVersion><![CDATA[5.2.2.2950 build 20241114]]></newVersion></ownContent></func></QDocRoot>")
    return httpx.Response(404)


def test_qnap(monkeypatch):
    monkeypatch.setattr(nas.httpx, "Client", lambda *a, **kw: REAL_CLIENT(*a, transport=httpx.MockTransport(qnap), **{k: v for k, v in kw.items() if k != "verify"}))
    with pytest.raises(DriverError, match="Benutzer oder Passwort falsch"):
        nas.poll(dict(kind="qnap", host="192.0.2.22", username="diktyo", password="falsch"), {})
    with pytest.raises(DriverError, match="Zwei-Schritt"):
        nas.poll(dict(kind="qnap", host="192.0.2.22", username="zwei", password="x"), {})
    QS["logged_out"] = False
    res, metrics, _ = nas.poll(dict(kind="qnap", host="192.0.2.22", username="diktyo", password="geheim"), {})
    assert QS["logged_out"]
    i = res["info"]
    assert (i["model"], i["version"], i["hostname"], i["cpu"], i["mem"], i["temp"], i["uptime"]) == \
        ("TS-453D", "5.2.1 Build 20241008", "qnap", 12, 75, 44.0, 2 * 86400 + 3600 + 5)
    assert res["volumes"][0] == dict(name="DataVol1", status="Ready", healthy=True, total=1000.0, used=600.0)
    assert res["volumes"][1]["healthy"] is False
    d1, d2 = res["disks"]
    assert d1["healthy"] and d1["temp"] == 36 and round(d1["size"] / 1024 ** 4, 2) == 3.64
    assert not d2["healthy"] and d2["status"] == "Warning"
    assert res["firmware"]["update"] and res["firmware"]["latest"].startswith("5.2.2")
    assert {p["key"] for p in res["problems"]} == {"vol:Backup:Degraded", "disk:Disk 2:Warning", "temp:Disk 2"}
    assert metrics["vol:DataVol1:pct"] == 60.0 and metrics["disk_temp_max"] == 57
