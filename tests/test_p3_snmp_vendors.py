"""SNMP-Profile HPE Aruba, D-Link und Ubiquiti EdgeSwitch: Erkennung und herstellereigene Werte (nachgebildete Geräte)."""
from app.drivers import snmplib, snmpprofiles as sp

ENT = sp.ENT


class Fake:
    def __init__(self, table):
        self.t = table

    def get(self, *oids):
        return {o: self.t[o] for o in oids if o in self.t}

    def walk(self, base, max_rep=25, limit=20000):
        out = {o: v for o, v in self.t.items() if o.startswith(base + ".")}
        if not out and base.startswith("1.3.6.1.4.1.99"):
            raise snmplib.SNMPError("kein Teilbaum")
        return out


def chassis(model, serial, sw):
    return {f"{sp.ENT_CLASS}.1": 3, f"{sp.ENT_MODEL}.1": model.encode(), f"{sp.ENT_SERIAL}.1": serial.encode(), f"{sp.ENT_SW}.1": sw.encode()}


def test_detect_by_enterprise_and_descr():
    assert sp.detect("1.3.6.1.4.1.11.2.3.7.11.181") == "aruba"        # ProCurve/AOS-S
    assert sp.detect("1.3.6.1.4.1.47196.4.1.1.1.200") == "aruba"      # AOS-CX
    assert sp.detect("1.3.6.1.4.1.14823.1.2.1") == "aruba"            # Aruba Instant
    assert sp.detect("1.3.6.1.4.1.171.10.153.1.1") == "dlink"
    assert sp.detect("1.3.6.1.4.1.4413") == "ubiquiti"
    assert sp.detect("", "HP J9773A 2530-24G-PoEP Switch") == "aruba"
    assert sp.detect("", "DGS-1210-28 Gigabit Ethernet Switch") == "dlink"
    assert sp.detect("", "EdgeSwitch 24-Port Lite") == "ubiquiti"
    assert sp.detect("", "Cisco IOS Software") == "cisco" and sp.detect("1.3.6.1.4.1.4526.100") == "netgear"
    assert sp.detect("1.3.6.1.4.1.99999.1", "irgendwas") == "generic"
    assert sp.detect("1.3.6.1.4.1.171.1", "", "generic") == "generic"   # ausdrücklich gewählt gewinnt
    for k in ("aruba", "dlink", "ubiquiti"):
        assert sp.hint(k, "enable") and sp.hint(k, "write")
    assert [c[0] for c in sp.CHOICES][:1] == ["auto"] and {"aruba", "dlink", "ubiquiti"} <= {c[0] for c in sp.CHOICES}


def test_aruba_extra():
    t = chassis("JL075A", "SG00000001", "YC.16.10.0010")
    t[sp.HP_CPU] = 9
    t[f"{sp.ARUBA_CX_TEMP}.1"], t[f"{sp.ARUBA_CX_TEMP}.2"] = 41500, 47250   # Milligrad
    out = sp.extra(Fake(t), "aruba")
    assert out == {"model": "JL075A", "serial": "SG00000001", "firmware": "YC.16.10.0010", "cpu": 9, "temperature": 47}


def test_dlink_extra():
    t = chassis("DGS-1210-28", "R0000001", "6.10.007")
    t[sp.DLINK_CPU], t[f"{sp.DLINK_TEMP}.1.1"] = 4, 36
    out = sp.extra(Fake(t), "dlink")
    assert out["cpu"] == 4 and out["temperature"] == 36 and out["model"] == "DGS-1210-28"
    t[sp.DLINK_CPU] = 250   # unplausibel -> Standard-MIB, hier keine
    assert "cpu" not in sp.extra(Fake(t), "dlink")


def test_ubiquiti_edgeswitch_fastpath():
    base = sp.UBNT_BASES[0]
    t = {f"{base}.1.1.1.3.0": b"ES-24-Lite", f"{base}.1.1.1.4.0": b"F09FC2000001", f"{base}.1.1.1.13.0": b"1.9.3",
         f"{base}.43.1.8.1.5.1.0": 44, f"{base}.43.1.8.1.5.1.1": 51, f"{sp.HR_CPU}.1": 12}
    out = sp.extra(Fake(t), "ubiquiti")
    assert out == {"model": "ES-24-Lite", "serial": "F09FC2000001", "firmware": "1.9.3", "temperature": 51, "cpu": 12}
