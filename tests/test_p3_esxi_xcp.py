"""VMware ESXi (vSphere SOAP) und XCP-ng (XAPI JSON-RPC) gegen nachgebildete Hypervisoren; Übernahme wie bei Proxmox."""
import json
import re

import httpx
import pytest

from app import integrations
from app.db import db, now
from app.drivers import esxi, xcpng
from app.drivers.controller import DriverError
from tests.test_m6 import H, login

REAL = httpx.Client
NS = 'xmlns:soapenv="http://schemas.xmlsoap.org/soap/envelope/" xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance" xmlns="urn:vim25"'


def soap(inner):
    return f'<?xml version="1.0" encoding="UTF-8"?><soapenv:Envelope {NS}><soapenv:Body>{inner}</soapenv:Body></soapenv:Envelope>'


VM1 = ('<objects><obj type="VirtualMachine">1</obj><propSet><name>name</name><val xsi:type="xsd:string">web</val></propSet>'
       '<propSet><name>runtime.powerState</name><val xsi:type="VirtualMachinePowerState">poweredOn</val></propSet>'
       '<propSet><name>runtime.host</name><val type="HostSystem" xsi:type="ManagedObjectReference">ha-host</val></propSet>'
       '<propSet><name>guest.guestFullName</name><val xsi:type="xsd:string">Debian GNU/Linux 12 (64-bit)</val></propSet>'
       '<propSet><name>config.hardware.device</name><val xsi:type="ArrayOfVirtualDevice"><VirtualDevice xsi:type="VirtualDisk"><key>2000</key></VirtualDevice>'
       '<VirtualDevice xsi:type="VirtualVmxnet3"><key>4000</key><deviceInfo><label>Network adapter 1</label></deviceInfo>'
       '<backing xsi:type="VirtualEthernetCardNetworkBackingInfo"><deviceName>IoT</deviceName></backing><macAddress>00:50:56:aa:00:01</macAddress></VirtualDevice></val></propSet>'
       '<propSet><name>guest.net</name><val xsi:type="ArrayOfGuestNicInfo"><GuestNicInfo><network>IoT</network><ipAddress>fe80::1</ipAddress><ipAddress>192.0.2.101</ipAddress>'
       '<macAddress>00:50:56:aa:00:01</macAddress></GuestNicInfo></val></propSet></objects>')
VM2 = ('<objects><obj type="VirtualMachine">2</obj><propSet><name>name</name><val>tmpl</val></propSet><propSet><name>config.template</name><val>true</val></propSet></objects>'
       '<objects><obj type="VirtualMachine">3</obj><propSet><name>name</name><val>db</val></propSet><propSet><name>runtime.powerState</name><val>poweredOff</val></propSet>'
       '<propSet><name>runtime.host</name><val>ha-host</val></propSet><propSet><name>config.hardware.device</name><val><VirtualDevice xsi:type="VirtualE1000">'
       '<deviceInfo><label>Network adapter 1</label></deviceInfo><backing><deviceName>VM Network</deviceName></backing><macAddress>00:50:56:aa:00:03</macAddress></VirtualDevice></val></propSet></objects>')
HOST = ('<objects><obj type="HostSystem">ha-host</obj><propSet><name>name</name><val>esx01.lan</val></propSet>'
        '<propSet><name>summary.config.product.fullName</name><val>VMware ESXi 8.0.2 build-22380479</val></propSet>'
        '<propSet><name>summary.hardware.vendor</name><val>Intel Corporation</val></propSet><propSet><name>summary.hardware.model</name><val>NUC11TNHi5</val></propSet>'
        '<propSet><name>runtime.connectionState</name><val>connected</val></propSet>'
        '<propSet><name>config.network.portgroup</name><val><HostPortGroup><spec><name>VM Network</name><vlanId>0</vlanId></spec></HostPortGroup>'
        '<HostPortGroup><spec><name>IoT</name><vlanId>30</vlanId></spec></HostPortGroup></val></propSet>'
        '<propSet><name>config.network.vnic</name><val><HostVirtualNic><device>vmk0</device><spec><ip><ipAddress>192.0.2.20</ipAddress></ip></spec></HostVirtualNic></val></propSet></objects>')


def _esxi(monkeypatch, pw="geheim"):
    seen = []

    def handler(req):
        b = req.content.decode()
        op = re.search(r"<soapenv:Body><(\w+)", b).group(1)
        seen.append(op)
        if op == "RetrieveServiceContent":
            return httpx.Response(200, text=soap('<RetrieveServiceContentResponse><returnval><rootFolder type="Folder">ha-folder-root</rootFolder>'
                                                 '<propertyCollector type="PropertyCollector">ha-property-collector</propertyCollector><viewManager type="ViewManager">ViewManager</viewManager>'
                                                 '<about><fullName>VMware ESXi 8.0.2</fullName><version>8.0.2</version><apiType>HostAgent</apiType></about>'
                                                 '<sessionManager type="SessionManager">ha-sessionmgr</sessionManager></returnval></RetrieveServiceContentResponse>'))
        if op == "Login":
            if f"<password>{pw}</password>" not in b:
                return httpx.Response(500, text=soap('<soapenv:Fault><faultcode>ServerFaultCode</faultcode><faultstring>Cannot complete login due to an incorrect user name or password.</faultstring>'
                                                     '<detail><InvalidLoginFault xsi:type="InvalidLogin"/></detail></soapenv:Fault>'))
            return httpx.Response(200, text=soap("<LoginResponse><returnval><key>52</key></returnval></LoginResponse>"), headers={"set-cookie": 'vmware_soap_session="abc"; Path=/'})
        assert "vmware_soap_session" in req.headers.get("cookie", "")
        if op == "CreateContainerView":
            typ = re.search(r"<type>(\w+)</type>", b).group(1)
            return httpx.Response(200, text=soap(f'<CreateContainerViewResponse><returnval type="ContainerView">view-{typ}</returnval></CreateContainerViewResponse>'))
        if op == "RetrievePropertiesEx":
            if "view-HostSystem" in b:
                return httpx.Response(200, text=soap(f"<RetrievePropertiesExResponse><returnval>{HOST}</returnval></RetrievePropertiesExResponse>"))
            return httpx.Response(200, text=soap(f"<RetrievePropertiesExResponse><returnval><token>t1</token>{VM1}</returnval></RetrievePropertiesExResponse>"))
        if op == "ContinueRetrievePropertiesEx":
            return httpx.Response(200, text=soap(f"<ContinueRetrievePropertiesExResponse><returnval>{VM2}</returnval></ContinueRetrievePropertiesExResponse>"))
        return httpx.Response(200, text=soap(f"<{op}Response/>"))

    monkeypatch.setattr(esxi.httpx, "Client", lambda **kw: REAL(transport=httpx.MockTransport(handler), **{k: v for k, v in kw.items() if k != "verify"}))
    return seen


def test_esxi_poll(monkeypatch):
    seen = _esxi(monkeypatch)
    res, m, _ = esxi.poll({"host": "192.0.2.20", "username": "diktyo", "password": "geheim"}, {})
    assert seen.count("DestroyView") == 2 and seen[-1] == "Logout" and "ContinueRetrievePropertiesEx" in seen
    assert res["info"] == {"version": "8.0.2", "product": "ESXi", "nodes": 1}
    assert res["nodes"] == [dict(name="esx01.lan", ip="192.0.2.20", online=True, product="VMware ESXi 8.0.2 build-22380479", vendor="Intel Corporation", model="NUC11TNHi5")]
    g = {x["name"]: x for x in res["guests"]}
    assert set(g) == {"web", "db"}   # Vorlage übersprungen
    assert g["web"]["running"] and g["web"]["node"] == "esx01.lan" and g["web"]["ips"] == ["192.0.2.101"] and g["web"]["os"].startswith("Debian")
    assert g["web"]["nets"] == [dict(key="Network adapter 1", mac="00:50:56:AA:00:01", bridge="IoT", tag="30", ip="192.0.2.101")]
    assert not g["db"]["running"] and g["db"]["nets"][0]["tag"] == "" and m == {"guests": 2, "running": 1}


def test_esxi_errors(monkeypatch):
    _esxi(monkeypatch, pw="anders")
    with pytest.raises(DriverError, match="abgelehnt"):
        esxi.poll({"host": "192.0.2.20", "password": "geheim"}, {})
    with pytest.raises(DriverError, match="DOCTYPE"):
        esxi.parse_xml('<?xml version="1.0"?><!DOCTYPE x [<!ENTITY a "b">]><x>&a;</x>')


def _xcp(monkeypatch, master_redirect=False):
    def handler(req):
        body = json.loads(req.content)
        m, p = body["method"], body["params"]
        if m == "session.login_with_password":
            if master_redirect and req.url.host == "192.0.2.22":
                return httpx.Response(200, json={"jsonrpc": "2.0", "id": body["id"], "error": {"code": 1, "message": "HOST_IS_SLAVE", "data": ["HOST_IS_SLAVE", "192.0.2.21"]}})
            if p[1] != "geheim":
                return httpx.Response(200, json={"jsonrpc": "2.0", "id": body["id"], "error": {"code": 1, "message": "SESSION_AUTHENTICATION_FAILED", "data": ["SESSION_AUTHENTICATION_FAILED", "root", "x"]}})
            return httpx.Response(200, json={"jsonrpc": "2.0", "id": body["id"], "result": "OpaqueRef:sess"})
        assert p[0] == "OpaqueRef:sess"
        recs = {
            "host.get_all_records": {"OpaqueRef:h1": {"name_label": "xcp1", "address": "192.0.2.21", "enabled": True, "software_version": {"product_brand": "XCP-ng", "product_version": "8.3.0"}}},
            "VM.get_all_records": {
                "OpaqueRef:dom0": {"name_label": "Control domain", "is_control_domain": True},
                "OpaqueRef:t": {"name_label": "Debian Template", "is_a_template": True},
                "OpaqueRef:v1": {"uuid": "u-1", "name_label": "pihole", "power_state": "Running", "resident_on": "OpaqueRef:h1", "VIFs": ["OpaqueRef:vif1"], "guest_metrics": "OpaqueRef:gm1"},
                "OpaqueRef:v2": {"uuid": "u-2", "name_label": "win", "power_state": "Halted", "resident_on": "OpaqueRef:NULL", "VIFs": ["OpaqueRef:vif2"], "guest_metrics": "OpaqueRef:NULL"}},
            "VIF.get_all_records": {"OpaqueRef:vif1": {"MAC": "aa:bb:cc:00:00:01", "device": "0", "network": "OpaqueRef:n30"},
                                    "OpaqueRef:vif2": {"MAC": "aa:bb:cc:00:00:02", "device": "0", "network": "OpaqueRef:n0"}},
            "network.get_all_records": {"OpaqueRef:n30": {"name_label": "VLAN 30 IoT", "bridge": "xapi1"}, "OpaqueRef:n0": {"name_label": "Pool-wide network", "bridge": "xenbr0"}},
            "PIF.get_all_records": {"OpaqueRef:p1": {"network": "OpaqueRef:n30", "VLAN": "30"}, "OpaqueRef:p0": {"network": "OpaqueRef:n0", "VLAN": "-1"}},
            "VM_guest_metrics.get_all_records": {"OpaqueRef:gm1": {"networks": {"0/ip": "192.0.2.53", "0/ipv4/0": "192.0.2.53", "0/ipv6/0": "fe80::1"}, "os_version": {"name": "Debian GNU/Linux 12"}}},
            "session.logout": None}
        return httpx.Response(200, json={"jsonrpc": "2.0", "id": body["id"], "result": recs[m]})

    monkeypatch.setattr(xcpng.httpx, "Client", lambda **kw: REAL(transport=httpx.MockTransport(handler), **{k: v for k, v in kw.items() if k != "verify"}))


def test_xcpng_poll_and_master_redirect(monkeypatch):
    _xcp(monkeypatch, master_redirect=True)
    res, m, _ = xcpng.poll({"host": "192.0.2.22", "username": "root", "password": "geheim"}, {})
    assert res["info"] == {"version": "8.3.0", "product": "XCP-ng", "nodes": 1} and res["nodes"][0]["name"] == "xcp1"
    g = {x["name"]: x for x in res["guests"]}
    assert set(g) == {"pihole", "win"} and g["pihole"]["running"] and g["pihole"]["node"] == "xcp1" and g["pihole"]["ips"] == ["192.0.2.53"]
    assert g["pihole"]["nets"] == [dict(key="vif0", mac="AA:BB:CC:00:00:01", bridge="VLAN 30 IoT", tag="30", ip="192.0.2.53")]
    assert g["win"]["node"] == "" and g["win"]["nets"][0]["tag"] == "" and g["pihole"]["os"] == "Debian GNU/Linux 12" and m == {"guests": 2, "running": 1}


def test_xcpng_wrong_password(monkeypatch):
    _xcp(monkeypatch)
    with pytest.raises(DriverError, match="abgelehnt"):
        xcpng.poll({"host": "192.0.2.21", "password": "falsch"}, {})


def test_hypervisor_apply(monkeypatch):
    cl = login("hv@x.de")
    pid = cl.post("/api/profiles", json={"name": "HV"}, headers=H).json()["profile"]["id"]
    with db() as c:
        ids = {d: c.execute("""INSERT INTO integrations(profile_id, driver, name, host, username, secret, options, created) VALUES(?,?,?,?,?,?,?,?)""",
                            (pid, d, d, h, "root", integrations.security.encrypt(json.dumps({"password": "geheim"})), json.dumps({}), now())).lastrowid
               for d, h in (("esxi", "192.0.2.20"), ("xcpng", "192.0.2.21"))}
    _esxi(monkeypatch)
    s1 = integrations.poll(ids["esxi"])
    _xcp(monkeypatch)
    s2 = integrations.poll(ids["xcpng"])
    assert s1["nodes"] == 1 and s1["guests"] == 2 and s1["links"] == 2 and s2["guests"] == 2
    with db() as c:
        rows = {r["name"]: r for r in c.execute("SELECT * FROM devices WHERE profile_id=?", (pid,))}
    assert rows["esx01.lan"]["type"] == "hypervisor" and rows["esx01.lan"]["manufacturer"] == "Intel Corporation"
    assert json.loads(rows["esx01.lan"]["data"])["software"].startswith("VMware ESXi 8.0.2")
    web = json.loads(rows["web"]["data"])
    assert rows["web"]["type"] == "vm" and rows["web"]["manufacturer"] == "VMware" and rows["web"]["model"] == "VMware ESXi-VM"
    assert web["proxmox"]["tag"] == "30" and web["proxmox"]["hv"] == "esxi" and "vmid" not in web["proxmox"]
    assert rows["pihole"]["manufacturer"] == "XCP-ng" and json.loads(rows["pihole"]["data"])["proxmox"]["tag"] == "30"
