"""Cisco Catalyst über SNMP: Profil-Erkennung (Enterprise 9), VLANs aus CISCO-VTP-MIB/vmVlan (Trunk + Zugangsports),
MAC-Tabelle je VLAN über „community@vid“ bzw. SNMPv3-Kontext „vlan-<vid>“, CDP-Nachbarn, Temperatur und CPU."""
from app.drivers import snmp, snmplib, snmpprofiles

B = "1.3.6.1.2.1"
SEEN = []


def table(community):
    """OID -> Wert eines nachgebildeten 4-Port-Catalyst (ifIndex 10101–10104, Gi1/0/1–4)."""
    vid = community.split("@")[1] if "@" in community else None
    t = {f"{B}.1.1.0": b"Cisco IOS Software, C2960X Software", f"{B}.1.2.0": "1.3.6.1.4.1.9.1.1208", f"{B}.1.3.0": 100,
         f"{B}.1.5.0": b"sw-core", f"{B}.1.6.0": b""}
    if vid:  # Bridge-MIB nur im VLAN-Kontext
        if vid == "1":
            t[f"{snmp.BASE_PORT_IF}.1"] = 10101
            t[f"{snmp.FDB_PORT}.0.17.34.51.68.1"] = 1   # 00:11:22:33:44:01 an Gi1/0/1
        if vid == "20":
            t[f"{snmp.BASE_PORT_IF}.3"] = 10103
            t[f"{snmp.FDB_PORT}.0.17.34.51.68.2"] = 3   # 00:11:22:33:44:02 an Gi1/0/3
        return t
    for n in range(1, 5):
        i = 10100 + n
        t[f"{snmp.IF_TYPE}.{i}"], t[f"{snmp.IF_OPER}.{i}"], t[f"{snmp.IF_NAME}.{i}"] = 6, 1 if n != 4 else 2, f"Gi1/0/{n}".encode()
    t[f"{snmp.IF_TYPE}.5001"], t[f"{snmp.IF_NAME}.5001"] = 53, b"Vlan1"
    for vid, name in ((1, b"default"), (20, b"IoT"), (1002, b"fddi-default")):
        t[f"{snmp.VTP_NAME}.1.{vid}"], t[f"{snmp.VTP_STATE}.1.{vid}"], t[f"{snmp.VTP_TYPE}.1.{vid}"] = name, 1, 1 if vid < 1000 else 2
    t[f"{snmp.TRUNK_STATUS}.10101"], t[f"{snmp.TRUNK_NATIVE}.10101"] = 1, 1
    t[f"{snmp.TRUNK_ENABLED}.10101"] = bytes([0x40, 0x00, 0x08]) + bytes(125)   # VLAN 1 und 20
    for n, v in ((2, 1), (3, 20)):
        t[f"{snmp.TRUNK_STATUS}.{10100 + n}"], t[f"{snmp.VM_VLAN}.{10100 + n}"] = 2, v
    t[f"{snmp.CDP_DEVICE}.10101.1"], t[f"{snmp.CDP_PORT}.10101.1"], t[f"{snmp.CDP_ADDR}.10101.1"] = b"router.lan(FOC123)", b"GigabitEthernet0/1", bytes([192, 0, 2, 1])
    t[f"{snmpprofiles.CISCO_TEMP}.1006"], t[f"{snmpprofiles.CISCO_CPU}.1"] = 38, 7
    return t


class Fake(snmplib.Client):
    def __init__(self, host, community="public", port=161, timeout=2.0, retries=1):
        super().__init__(host, community, port, timeout, retries)
        SEEN.append(community)

    def get(self, *oids):
        t = table(self.community)
        return {o: t[o] for o in oids if o in t}

    def walk(self, base, max_rep=25, limit=20000):
        t = table(self.community)
        return {o: v for o, v in t.items() if o.startswith(base + ".")}


def test_cisco_poll(monkeypatch):
    monkeypatch.setattr(snmplib, "Client", Fake)
    SEEN.clear()
    res, metrics, state = snmp.poll(dict(host="192.0.2.10", password="ro"), {})
    assert state["profile"] == "cisco" and res["info"]["vendor"] == "Cisco"
    assert [p["name"] for p in res["ports"]] == ["Gi1/0/1", "Gi1/0/2", "Gi1/0/3", "Gi1/0/4"]
    vl = res["vlans"]
    assert [(v["vid"], v["name"]) for v in vl["vlans"]] == [(1, "default"), (20, "IoT")]
    assert vl["ports"][1] == dict(untagged=1, tagged=[20]) and vl["ports"][2] == dict(untagged=1, tagged=[])
    assert vl["ports"][3] == dict(untagged=20, tagged=[]) and vl["ports"][4] == dict(untagged=None, tagged=[])
    assert res["ports"][0]["macs"] == ["00:11:22:33:44:01"] and res["ports"][2]["macs"] == ["00:11:22:33:44:02"]
    assert {"ro@1", "ro@20"} <= set(SEEN) and "ro@1002" not in SEEN
    assert res["ports"][0]["lldp"] == dict(name="router.lan", port="GigabitEthernet0/1", chassis="", ip="192.0.2.1", proto="cdp")
    assert metrics["temperature"] == 38 and metrics["cpu"] == 7


def test_vlan_bits_and_v3_context():
    assert snmp._vbits(bytes([0x40, 0x00, 0x08])) == {1, 20}
    assert snmp._vbits(bytes([0x80]), 1024) == {1024}
    c = snmplib.ClientV3("192.0.2.10", "u", "SHA", "authpass1", "AES", "privpass1")
    c.engine_id, c.k_auth, c.k_priv = b"\x80\x00\x00\x09\x03abc", b"k" * 20, b"p" * 20
    c.context = b"vlan-20"
    assert b"vlan-20" not in c._build(b"\xa0\x00", 1)  # verschlüsselt: Kontext steckt im AES-Teil
    c.priv_proto = ""
    assert b"vlan-20" in c._build(b"\xa0\x00", 1)


def test_cisco_detect():
    assert snmpprofiles.detect("1.3.6.1.4.1.9.6.1.95.10.4", "") == "cisco"
    assert snmpprofiles.detect("", "Cisco IOS Software") == "cisco"
    assert snmpprofiles.hint("cisco", "enable").startswith("Cisco IOS")
