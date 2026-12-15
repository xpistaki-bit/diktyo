"""Treiber VMware ESXi (auch vCenter) über die vSphere-Web-Services-API (SOAP, https://host/sdk).

Ablauf: RetrieveServiceContent (Version, sessionManager, propertyCollector, viewManager, rootFolder) → Login →
CreateContainerView für HostSystem und VirtualMachine → RetrievePropertiesEx (mit ContinueRetrievePropertiesEx bei
vielen Objekten) → DestroyView → Logout.
- Hosts: Name, Produkt (ESXi-Version), Hersteller/Modell der Hardware, Verbindungszustand, Management-IP (vmk) und
  die Portgruppen mit VLAN-ID (für den VLAN-Plan);
- VMs: Name, Einschaltzustand, Gastbetriebssystem, Netzwerkkarten mit MAC und Portgruppe (aus der Konfiguration) und
  IP-Adressen (aus den VMware Tools bzw. open-vm-tools); Vorlagen werden übersprungen.
Das Ergebnis hat dieselbe Form wie bei Proxmox (nodes, guests) und wird genauso übernommen. Nur lesend; für díktyo
genügt ein Benutzer mit der Rolle „Nur lesen“ (Read-only).
Die Antworten werden mit ElementTree gelesen; Dokumente mit DOCTYPE werden abgelehnt (keine Entitäten).
"""
import ipaddress
import re
import xml.etree.ElementTree as ET

import httpx

from .controller import DriverError

NAME = "VMware ESXi / vCenter"
DEFAULT_INTERVAL = 600
FIELDS = [
    dict(key="host", label="Adresse", type="text", default="", required=True, placeholder="z. B. esxi.lan oder 192.168.1.20"),
    dict(key="username", label="Benutzer", type="text", default="root", placeholder="z. B. diktyo (Rolle „Nur lesen“)"),
    dict(key="password", label="Passwort", type="password", default="", secret=True),
]
CAN_BACKUP = False
ENV = ('<?xml version="1.0" encoding="UTF-8"?><soapenv:Envelope xmlns:soapenv="http://schemas.xmlsoap.org/soap/envelope/" '
       'xmlns:xsd="http://www.w3.org/2001/XMLSchema" xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance"><soapenv:Body>{}</soapenv:Body></soapenv:Envelope>')
VM_PROPS = ("name", "runtime.powerState", "runtime.host", "guest.net", "guest.guestFullName", "config.guestFullName", "config.hardware.device", "config.template")
HOST_PROPS = ("name", "summary.config.product.fullName", "summary.hardware.vendor", "summary.hardware.model", "runtime.connectionState",
              "config.network.portgroup", "config.network.vnic")


def _esc(s):
    return (s or "").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")


def parse_xml(text):
    if "<!DOCTYPE" in (text or "")[:2000].upper():
        raise DriverError("Unerwartete Antwort von ESXi (DOCTYPE)")
    try:
        root = ET.fromstring(text)
    except ET.ParseError:
        raise DriverError("Unerwartete Antwort von ESXi (kein XML)")
    for el in root.iter():
        el.tag = el.tag.split("}", 1)[-1]
        for k in list(el.attrib):
            if "}" in k:
                el.attrib[k.split("}", 1)[-1]] = el.attrib.pop(k)
    return root


def _t(el, path, default=""):
    x = el.find(path) if el is not None else None
    return (x.text or "").strip() if x is not None and x.text else default


def _mac(v):
    v = re.sub(r"[^0-9A-Fa-f]", "", v or "")
    return ":".join(v[i:i + 2] for i in range(0, 12, 2)).upper() if len(v) == 12 else ""


def _usable(ip):
    try:
        a = ipaddress.ip_address(ip)
    except ValueError:
        return False
    return not (a.is_loopback or a.is_link_local or a.is_multicast or a.is_unspecified)


class Session:
    def __init__(self, conf):
        if not conf.get("password"):
            raise DriverError("Passwort angeben")
        self.conf = conf
        self.cl = httpx.Client(base_url=f"https://{conf['host'].strip()}", timeout=20, verify=False)
        self.sc = {}

    def call(self, body):
        try:
            r = self.cl.post("/sdk", content=ENV.format(body).encode(), headers={"Content-Type": "text/xml; charset=utf-8", "SOAPAction": "urn:vim25/7.0"})
        except httpx.HTTPError as ex:
            raise DriverError(f"ESXi nicht erreichbar ({ex.__class__.__name__})")
        if r.status_code == 404:
            raise DriverError("Unter dieser Adresse läuft keine vSphere-API (/sdk fehlt)")
        root = parse_xml(r.text)
        fault = root.find(".//Fault")
        if fault is not None:
            msg = _t(fault, "faultstring")
            if "InvalidLogin" in ET.tostring(fault, encoding="unicode") or "incorrect user name or password" in msg.lower():
                raise DriverError("Anmeldung an ESXi abgelehnt – Benutzer und Passwort prüfen")
            if "NotAuthenticated" in ET.tostring(fault, encoding="unicode"):
                raise DriverError("ESXi: Sitzung abgelaufen bzw. nicht angemeldet")
            raise DriverError(f"ESXi meldet einen Fehler: {msg[:120]}")
        body_el = root.find("Body")
        return body_el[0] if body_el is not None and len(body_el) else root

    def __enter__(self):
        sc = self.call('<RetrieveServiceContent xmlns="urn:vim25"><_this type="ServiceInstance">ServiceInstance</_this></RetrieveServiceContent>')
        rv = sc.find("returnval")
        self.sc = {k: _t(rv, k) for k in ("sessionManager", "propertyCollector", "viewManager", "rootFolder")}
        self.sc.update(version=_t(rv, "about/version"), full=_t(rv, "about/fullName"), api=_t(rv, "about/apiType"))
        if not self.sc["sessionManager"]:
            raise DriverError("Unerwartete Antwort von ESXi (ServiceContent)")
        self.call(f'<Login xmlns="urn:vim25"><_this type="SessionManager">{_esc(self.sc["sessionManager"])}</_this>'
                  f'<userName>{_esc(self.conf.get("username") or "root")}</userName><password>{_esc(self.conf["password"])}</password></Login>')
        return self

    def __exit__(self, *a):
        try:
            self.call(f'<Logout xmlns="urn:vim25"><_this type="SessionManager">{_esc(self.sc.get("sessionManager", ""))}</_this></Logout>')
        except DriverError:
            pass
        self.cl.close()

    def objects(self, typ, props):
        view = _t(self.call(f'<CreateContainerView xmlns="urn:vim25"><_this type="ViewManager">{_esc(self.sc["viewManager"])}</_this>'
                            f'<container type="Folder">{_esc(self.sc["rootFolder"])}</container><type>{typ}</type><recursive>true</recursive></CreateContainerView>'),
                  "returnval")
        spec = (f'<specSet><propSet><type>{typ}</type><all>false</all>{"".join(f"<pathSet>{p}</pathSet>" for p in props)}</propSet>'
                f'<objectSet><obj type="ContainerView">{_esc(view)}</obj><skip>true</skip><selectSet xsi:type="TraversalSpec"><name>v</name>'
                f'<type>ContainerView</type><path>view</path><skip>false</skip></selectSet></objectSet></specSet>')
        pc = _esc(self.sc["propertyCollector"])
        out = []
        res = self.call(f'<RetrievePropertiesEx xmlns="urn:vim25"><_this type="PropertyCollector">{pc}</_this>{spec}<options/></RetrievePropertiesEx>')
        for _ in range(50):
            rv = res.find("returnval")
            if rv is None:
                break
            for o in rv.findall("objects"):
                props_ = {p.findtext("name"): p.find("val") for p in o.findall("propSet")}
                out.append((_t(o, "obj"), props_))
            token = _t(rv, "token")
            if not token:
                break
            res = self.call(f'<ContinueRetrievePropertiesEx xmlns="urn:vim25"><_this type="PropertyCollector">{pc}</_this><token>{_esc(token)}</token></ContinueRetrievePropertiesEx>')
        try:
            self.call(f'<DestroyView xmlns="urn:vim25"><_this type="ContainerView">{_esc(view)}</_this></DestroyView>')
        except DriverError:
            pass
        return out


def _val(props, key):
    v = props.get(key)
    return (v.text or "").strip() if v is not None and v.text else ""


def parse_hosts(objs):
    nodes, by_ref, vlans = [], {}, {}
    for ref, p in objs:
        pg = p.get("config.network.portgroup")
        for g in (pg.findall("HostPortGroup") if pg is not None else []):
            name = _t(g, "spec/name")
            if name:
                vlans[name] = _t(g, "spec/vlanId")
        ip = ""
        vn = p.get("config.network.vnic")
        for v in (vn.findall("HostVirtualNic") if vn is not None else []):
            a = _t(v, "spec/ip/ipAddress")
            if a and _usable(a):
                ip = a
                break
        name = _val(p, "name") or ref
        node = dict(name=name, ip=ip, online=_val(p, "runtime.connectionState") in ("connected", ""), product=_val(p, "summary.config.product.fullName"),
                    vendor=_val(p, "summary.hardware.vendor"), model=_val(p, "summary.hardware.model"))
        by_ref[ref] = name
        nodes.append(node)
    return nodes, by_ref, vlans


def parse_vms(objs, host_names, vlans):
    guests = []
    for ref, p in objs:
        if _val(p, "config.template") == "true":
            continue
        nets, macs = [], set()
        dev = p.get("config.hardware.device")
        for d in (dev.findall("VirtualDevice") if dev is not None else []):
            mac = _mac(_t(d, "macAddress"))
            if not mac:
                continue
            pgname = _t(d, "backing/deviceName")
            tag = vlans.get(pgname, "")
            nets.append(dict(key=_t(d, "deviceInfo/label") or f"nic{len(nets)}", mac=mac, bridge=pgname, tag="" if tag in ("", "0") else tag, ip=""))
            macs.add(mac)
        ips = []
        gn = p.get("guest.net")
        for g in (gn.findall("GuestNicInfo") if gn is not None else []):
            mac = _mac(_t(g, "macAddress"))
            got = [a.text.strip() for a in g.findall("ipAddress") if a.text and _usable(a.text.strip())]
            ips += got
            for n in nets:
                if n["mac"] == mac and got and not n["ip"]:
                    n["ip"] = next((a for a in got if ":" not in a), got[0])
            if mac and mac not in macs:
                nets.append(dict(key=f"guest{len(nets)}", mac=mac, bridge=_t(g, "network"), tag="", ip=got[0] if got else ""))
                macs.add(mac)
        ips.sort(key=lambda a: ":" in a)
        guests.append(dict(vmid=ref, name=_val(p, "name") or ref, node=host_names.get(_val(p, "runtime.host"), ""), kind="vm",
                           os=_val(p, "guest.guestFullName") or _val(p, "config.guestFullName"), running=_val(p, "runtime.powerState") == "poweredOn",
                           nets=nets, ips=list(dict.fromkeys(ips))))
    return guests


def poll(conf, state):
    with Session(conf) as s:
        nodes, by_ref, vlans = parse_hosts(s.objects("HostSystem", HOST_PROPS))
        guests = parse_vms(s.objects("VirtualMachine", VM_PROPS), by_ref, vlans)
        ver = s.sc.get("version", "")
        api = s.sc.get("api", "")
    for n in nodes:
        n["ip"] = n["ip"] or (conf["host"].strip() if len(nodes) == 1 else "")
    res = dict(info=dict(version=ver, product="vCenter" if api == "VirtualCenter" else "ESXi", nodes=len(nodes)), nodes=nodes, guests=guests)
    return res, dict(guests=len(guests), running=sum(1 for g in guests if g["running"])), state


def test(conf):
    res, m, _ = poll(conf, {})
    return dict(version=res["info"]["version"], product=res["info"]["product"], nodes=len(res["nodes"]), guests=m["guests"])


def action(conf, state, kind, params):
    raise DriverError("Diese Integration kann nur lesen")
