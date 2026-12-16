"""Treiber Funknetze über MQTT: Zigbee2MQTT und Z-Wave JS UI. Nur lesend.

Zigbee2MQTT (Basisthema, Standard „zigbee2mqtt“):
- <basis>/bridge/devices und <basis>/bridge/info (gehalten/retained): Geräte mit IEEE-Adresse, Rolle (Koordinator,
  Router, Endgerät), Hersteller/Modell/Beschreibung, Stromversorgung;
- <basis>/<gerät>/availability (gehalten, wenn in Zigbee2MQTT „availability“ an ist): online/offline;
- <basis>/<gerät> (Zustand, falls gehalten): linkquality;
- auf Wunsch die Netzkarte (<basis>/bridge/request/networkmap, „raw“): wer hängt an welchem Router, mit LQI. Sie
  belastet das Funknetz kurz und dauert bis zu einer Minute – daher nur alle map_hours Stunden.
Z-Wave JS UI (MQTT-Gateway, Präfix Standard „zwave“, Gateway-Name Standard „zwave-js-ui“): API-Aufruf getNodes über
<präfix>/_CLIENTS/ZWAVE_GATEWAY-<name>/api/getNodes/set; Knoten mit Status (Alive/Dead/Asleep), Hersteller, Produkt.
Matter-Server (python-matter-server, in Home Assistant das Add-on „Matter Server“; WebSocket ws://<host>:5580/ws):
Befehl get_nodes; je Knoten Basic Information (0/40: Hersteller, Produkt, Bezeichnung, Firmware), Network Commissioning
(0/49 FeatureMap: WLAN/Thread/Ethernet), Thread-Diagnose (0/53: Rolle, Kanal, Netzname, RLOC16, Nachbartabelle mit
RSSI) und General Diagnostics (0/51/0: Netzwerkschnittstellen mit MAC und IP).
- Thread-Geräte werden Funkgeräte wie bei Zigbee: Endgeräte hängen an ihrem Thread-Router (RLOC16 des Elternteils =
  eigene RLOC16 & 0xFC00), Router am Knoten „Thread-Netz“; rssi = mittleres Signal zum Elternteil (dBm).
- Matter-Geräte über WLAN/Ethernet tragen MAC und IP; díktyo ordnet sie vorhandenen Geräten zu (role="ip").
- Bridges sind Typ „hub“; die Geräte dahinter (Endpunkte mit Bridged Device
  Basic Information, Cluster 57, z. B. ein Türschloss hinter einem SwitchBot Hub) werden eigene Geräte am Bridge-Knoten
  (role="bridged", key matter-<knoten>-<endpunkt>). Endpunkte, die die Bridge selbst beschreiben (gleiche MAC wie der
  Knoten, z. B. Tasmota), zählen nicht als eigenes Gerät.
Ergebnis: info, nodes=[{key, name, type, vendor, model, description, role, power, lqi, online, parent, parent_lqi,
  (Matter:) rssi, transport, thread_role, mac, ips, firmware}]; role auch "ip" (Matter über WLAN/LAN) und "bridged".
"""
import json
import re
import threading
import time

from .controller import DriverError

NAME = "Zigbee2MQTT / Z-Wave JS / Matter (Thread)"
DEFAULT_INTERVAL = 300
FIELDS = [
    dict(key="kind", label="Funknetz", type="select", default="zigbee2mqtt", options=[["zigbee2mqtt", "Zigbee2MQTT"], ["zwavejs", "Z-Wave JS UI (MQTT-Gateway)"],
                                                                                    ["matter", "Matter / Thread (Matter-Server)"]]),
    dict(key="host", label="MQTT-Broker bzw. Matter-Server (Adresse)", type="text", default="", required=True, placeholder="z. B. 192.168.1.9"),
    dict(key="port", label="Port (MQTT 1883, Matter-Server 5580)", type="number", default=1883),
    dict(key="username", label="MQTT-Benutzer", type="text", default="", show=dict(kind=["zigbee2mqtt", "zwavejs"])),
    dict(key="password", label="MQTT-Passwort", type="password", default="", secret=True, show=dict(kind=["zigbee2mqtt", "zwavejs"])),
    dict(key="topic", label="Basisthema (leer = zigbee2mqtt bzw. zwave)", type="text", default="", show=dict(kind=["zigbee2mqtt", "zwavejs"])),
    dict(key="gateway", label="Gateway-Name in Z-Wave JS UI", type="text", default="zwave-js-ui", show=dict(kind="zwavejs")),
    dict(key="map_hours", label="Netzkarte (wer hängt an welchem Router, LQI) abfragen", type="select", default="6", show=dict(kind="zigbee2mqtt"),
         options=[["0", "nie (alle Geräte direkt am Koordinator)"], ["6", "alle 6 Stunden"], ["24", "täglich"]]),
    dict(key="confirm", label="Funkgeräte", type="select", default="yes", options=[["yes", "gleich in die Geräteliste übernehmen"], ["no", "in den Posteingang"]]),
]
CAN_BACKUP = False
WAIT_RETAINED, WAIT_MAP, WAIT_API = 2.5, 60, 10


class _Session:
    """Kurze MQTT-Sitzung: abonnieren, gehaltene Nachrichten sammeln, optional eine Anfrage senden und auf die Antwort warten."""

    def __init__(self, conf):
        from .. import mqtt
        mconf = dict(mqtt_host=conf["host"], mqtt_port=conf.get("port") or 1883, mqtt_user=conf.get("username") or "",
                     mqtt_pass=conf.get("password") or "", profile_id=f"radio-{int(time.time() * 1000) % 100000}")
        try:
            self.c = mqtt._connect(mconf)
        except mqtt.MQTTError as ex:
            raise DriverError(str(ex))
        self.msgs, self.lock, self.wanted, self.got = {}, threading.Lock(), None, threading.Event()
        self.c.on_message = self._on

    def _on(self, client, userdata, msg):
        with self.lock:
            self.msgs[msg.topic] = msg.payload
        if self.wanted and msg.topic == self.wanted:
            self.got.set()

    def sub(self, *topics):
        for t in topics:
            self.c.subscribe(t, qos=0)

    def request(self, topic, payload, response, wait):
        self.wanted = response
        self.got.clear()
        self.sub(response)
        time.sleep(0.3)
        self.c.publish(topic, json.dumps(payload), qos=0)
        self.got.wait(wait)
        return self.json(response)

    def json(self, topic):
        with self.lock:
            raw = self.msgs.get(topic)
        if raw is None:
            return None
        try:
            return json.loads(raw)
        except ValueError:
            return raw.decode("utf-8", "replace")

    def close(self):
        try:
            self.c.disconnect()
        finally:
            self.c.loop_stop()


# ------------------------------------------------------------ Gerätearten
TYPE_RULES = [(r"\blight|bulb|lamp|led\b|leuchte|lampe|dimmer", "light"), (r"plug|socket|outlet|steckdose|relay|switch|schalter", "plug"),
              (r"thermostat|radiator|trv|heiz|climate|valve", "thermostat"), (r"door ?bell|klingel", "doorbell"),
              (r"sensor|motion|occupancy|contact|door|window|temperature|humidity|leak|water|smoke|vibration|illuminance|button|remote", "sensor")]


def guess_type(text, role):
    if role == "coordinator":
        return "hub"
    for rx, t in TYPE_RULES:
        if re.search(rx, text or "", re.I):
            return t
    return "iot"


# ------------------------------------------------------------ Zigbee2MQTT
def parse_zigbee(devices, info, avail, states, netmap=None, parents=None):
    """devices: Inhalt von bridge/devices; avail: {name: "online"/"offline"}; states: {name: payload}; netmap: networkmap-Antwort;
    parents: {ieee: [eltern-ieee, lqi]} aus einer früheren Netzkarte."""
    nodes, by_ieee = [], {}
    for d in devices or []:
        if not isinstance(d, dict) or not d.get("ieee_address"):
            continue
        role = {"Coordinator": "coordinator", "Router": "router", "EndDevice": "end"}.get(d.get("type"), "end")
        df = d.get("definition") or {}
        name = d.get("friendly_name") or d["ieee_address"]
        exposes = " ".join(str(e.get("type", "")) + " " + str(e.get("name", "")) for e in df.get("exposes") or [] if isinstance(e, dict))
        st = states.get(name) if isinstance(states.get(name), dict) else {}
        a = avail.get(name)
        if isinstance(a, dict):
            a = a.get("state")
        n = dict(key=d["ieee_address"].lower(), name=name, role=role, vendor=df.get("vendor") or d.get("manufacturer") or "",
                 model=df.get("model") or d.get("model_id") or "", description=df.get("description") or "",
                 type=guess_type(" ".join([df.get("description") or "", exposes, df.get("model") or ""]), role),
                 power=d.get("power_source") or "", lqi=st.get("linkquality"), online=None if a is None else a == "online",
                 parent=None, parent_lqi=None, disabled=bool(d.get("disabled")))
        if role == "coordinator":
            n["name"] = "Zigbee-Koordinator"
            n["model"] = ((info or {}).get("coordinator") or {}).get("type") or "Koordinator"
            n["online"] = True
        nodes.append(n)
        by_ieee[n["key"]] = n
    coord = next((n for n in nodes if n["role"] == "coordinator"), None)
    if netmap:
        links = ((netmap.get("data") or {}).get("value") or {}).get("links") or []
        nodes_m = {str(x.get("ieeeAddr", "")).lower(): x for x in ((netmap.get("data") or {}).get("value") or {}).get("nodes") or []}
        depth = {k: (v.get("depth") if isinstance(v, dict) else None) for k, v in nodes_m.items()}
        for n in nodes:
            if n["role"] == "coordinator":
                continue
            best = None
            for ln in links:
                src = str(ln.get("sourceIeeeAddr") or (ln.get("source") or {}).get("ieeeAddr") or "").lower()
                tgt = str(ln.get("targetIeeeAddr") or (ln.get("target") or {}).get("ieeeAddr") or "").lower()
                lqi = ln.get("linkquality", ln.get("lqi"))
                rel = ln.get("relationship")
                cand = None
                if src == n["key"] and rel == 1:      # Eintrag in der Nachbartabelle von tgt: n ist Kind von tgt
                    cand = (3, tgt)
                elif tgt == n["key"] and rel == 0:    # in der Tabelle von n: src ist Elternteil von n
                    cand = (3, src)
                elif src == n["key"] and tgt in by_ieee and by_ieee[tgt]["role"] in ("router", "coordinator"):
                    cand = (1, tgt)
                if cand and cand[1] in by_ieee and cand[1] != n["key"]:
                    score = (cand[0], lqi or 0)
                    if not best or score > best[0]:
                        best = (score, cand[1], lqi)
            if best:
                n["parent"], n["parent_lqi"] = best[1], best[2]
                if n["lqi"] is None:
                    n["lqi"] = best[2]
    elif parents:
        for n in nodes:
            p_ = parents.get(n["key"])
            if n["role"] != "coordinator" and p_ and p_[0] in by_ieee and p_[0] != n["key"]:
                n["parent"], n["parent_lqi"] = p_[0], p_[1]
                if n["lqi"] is None:
                    n["lqi"] = p_[1]
    if netmap or parents:
        _break_cycles(nodes, by_ieee, coord)
    for n in nodes:
        if n["role"] != "coordinator" and not n["parent"] and coord:
            n["parent"] = coord["key"]
    return dict(kind="zigbee2mqtt", version=(info or {}).get("version", ""), coordinator=coord["model"] if coord else "",
                devices=len(nodes), online=sum(1 for n in nodes if n["online"]), mapped=bool(netmap)), nodes


def _break_cycles(nodes, by_key, coord):
    """Eltern-Ketten ohne Ringe: wer im Kreis hängt, kommt direkt an den Koordinator."""
    for n in nodes:
        seen, x = set(), n
        while x and x["parent"]:
            if x["key"] in seen:
                n["parent"] = coord["key"] if coord else None
                break
            seen.add(x["key"])
            x = by_key.get(x["parent"])


def _zigbee(conf, state):
    base = (conf.get("topic") or "zigbee2mqtt").strip().strip("/")
    s = _Session(conf)
    try:
        s.sub(f"{base}/bridge/devices", f"{base}/bridge/info", f"{base}/#")
        time.sleep(WAIT_RETAINED)
        devices = s.json(f"{base}/bridge/devices")
        if not isinstance(devices, list):
            raise DriverError(f"Kein „{base}/bridge/devices“ auf dem Broker – läuft Zigbee2MQTT mit diesem Basisthema?")
        info = s.json(f"{base}/bridge/info")
        avail, states = {}, {}
        with s.lock:
            topics = list(s.msgs)
        for t in topics:
            if not t.startswith(base + "/") or t.startswith(f"{base}/bridge/"):
                continue
            rest = t[len(base) + 1:]
            if rest.endswith("/availability"):
                v = s.json(t)
                avail[rest[:-len("/availability")]] = v.get("state") if isinstance(v, dict) else v
            elif not re.search(r"/(set|get)(/|$)", rest):
                v = s.json(t)
                if isinstance(v, dict):
                    states[rest] = v
        netmap = None
        hours = int(conf.get("map_hours") or 0)
        if hours and time.time() - (state.get("map_ts") or 0) >= hours * 3600:
            netmap = s.request(f"{base}/bridge/request/networkmap", {"type": "raw", "routes": False},
                               f"{base}/bridge/response/networkmap", WAIT_MAP)
            if isinstance(netmap, dict) and netmap.get("status") == "ok":
                state["map_ts"] = time.time()
            else:
                netmap = None
    finally:
        s.close()
    if netmap:
        info_, nodes = parse_zigbee(devices, info, avail, states, netmap)
        state["parents"] = {n["key"]: [n["parent"], n["parent_lqi"]] for n in nodes if n["parent"]}  # nur die Zuordnung merken
        return info_, nodes
    return parse_zigbee(devices, info, avail, states, None, state.get("parents") if hours else None)


# ------------------------------------------------------------ Z-Wave JS UI
def parse_zwave(result):
    nodes = []
    ctrl = None
    for x in result or []:
        if not isinstance(x, dict) or x.get("id") is None:
            continue
        role = "coordinator" if x.get("isControllerNode") else ("router" if x.get("isRouting") and x.get("isListening") else "end")
        st = str(x.get("status") or "")
        n = dict(key=f"zwave-{x['id']}", name=("Z-Wave-Controller" if role == "coordinator" else x.get("name") or f"Z-Wave-Knoten {x['id']}"),
                 role=role, vendor=x.get("manufacturer") or "", model=x.get("productLabel") or "", description=x.get("productDescription") or "",
                 type=guess_type(" ".join([x.get("productDescription") or "", x.get("productLabel") or "", x.get("deviceClass", {}).get("generic", "")
                                           if isinstance(x.get("deviceClass"), dict) else ""]), role),
                 power="Batterie" if x.get("isListening") is False else "Netz", lqi=None,
                 online=True if role == "coordinator" else (None if not st else st.lower() in ("alive", "awake", "asleep")),
                 parent=None, parent_lqi=None, disabled=False, location=x.get("loc") or "")
        nodes.append(n)
        if role == "coordinator":
            ctrl = n
    for n in nodes:
        if n["role"] != "coordinator" and ctrl:
            n["parent"] = ctrl["key"]
    return dict(kind="zwavejs", version="", coordinator=ctrl["model"] if ctrl else "", devices=len(nodes),
                online=sum(1 for n in nodes if n["online"]), mapped=False), nodes


def _zwave(conf, state):
    prefix = (conf.get("topic") or "zwave").strip().strip("/")
    gw = (conf.get("gateway") or "zwave-js-ui").strip()
    base = f"{prefix}/_CLIENTS/ZWAVE_GATEWAY-{gw}"
    s = _Session(conf)
    try:
        r = s.request(f"{base}/api/getNodes/set", {"args": []}, f"{base}/api/getNodes", WAIT_API)
    finally:
        s.close()
    if not isinstance(r, dict):
        raise DriverError(f"Keine Antwort von Z-Wave JS UI auf „{base}/api/getNodes“ – MQTT-Gateway eingeschaltet, Präfix und Gateway-Name richtig?")
    if not r.get("success", True):
        raise DriverError(f"Z-Wave JS UI meldet: {r.get('message') or 'Fehler'}")
    return parse_zwave(r.get("result"))


# ------------------------------------------------------------ Matter / Thread (python-matter-server)
THREAD_ROLE = {2: "sleepy", 3: "end", 4: "reed", 5: "router", 6: "leader"}
IF_TYPE = {1: "wifi", 2: "ethernet", 4: "thread"}
# Matter-Gerätetypen (Descriptor-Cluster 29, Attribut 0 je Endpunkt) -> díktyo-Typ
MATTER_TYPES = {0x0100: "light", 0x0101: "light", 0x010C: "light", 0x010D: "light", 0x010A: "plug", 0x010B: "plug",
                0x0103: "plug", 0x0301: "thermostat", 0x0015: "sensor", 0x0106: "sensor", 0x0107: "sensor", 0x0302: "sensor",
                0x0305: "sensor", 0x0307: "sensor", 0x0043: "sensor", 0x0076: "sensor", 0x000F: "sensor"}


def _ep_types(a, ep):
    v = a.get(f"{ep}/29/0")
    return [_f(e, 0, "deviceType") for e in v] if isinstance(v, list) else []


def _txt(v):
    """Text aus einem Matter-Attribut; manche Geräte füllen leere Felder mit Null-Bytes."""
    return v.replace("\x00", "").strip() if isinstance(v, str) else ""


def _matter_type(a, eps=None):
    """Erster bekannter Gerätetyp der Endpunkte (eps: nur diese)."""
    keys = sorted((k for k in a if re.fullmatch(r"[1-9]\d*/29/0", k)), key=lambda k: int(k.split("/")[0]))
    for k in keys:
        ep = k.split("/")[0]
        if eps is not None and ep not in eps:
            continue
        for t in _ep_types(a, ep):
            if MATTER_TYPES.get(t):
                return MATTER_TYPES[t]
    return None


def _bridged(a, node, vendor, product):
    """Geräte hinter einer Bridge: je Endpunkt mit Cluster 57 ein Eintrag, ohne die, die den Knoten selbst beschreiben."""
    out, seen = [], set()
    own_mac = (node.get("mac") or "").replace(":", "").upper()
    eps = sorted({k.split("/")[0] for k in a if re.fullmatch(r"[1-9]\d*/57/\d+", k)}, key=int)
    for ep in eps:
        g = lambda at: a.get(f"{ep}/57/{at}")
        b_vendor, b_product, label = _txt(g(1)) or vendor, _txt(g(3)), _txt(g(5))
        ident = " ".join(_txt(g(at)) for at in (15, 18)).replace(":", "").upper()
        if own_mac and own_mac in ident:
            continue  # beschreibt die Bridge selbst (z. B. Tasmota-Steckdose mit eigener MAC)
        if not ident.strip() and (b_vendor, b_product) == (vendor, product) and not label:
            continue
        sig = (b_vendor, b_product, label, ident)
        if sig in seen:
            continue  # mehrere Endpunkte desselben Geräts (z. B. Schalter und Messung)
        seen.add(sig)
        reach = g(17)
        out.append(dict(key=f"{node['key']}-{ep}", name=label or " ".join(x for x in (b_vendor, b_product) if x) or f"{node['name']} {ep}",
                        role="bridged", vendor=b_vendor, model=b_product, description=f"Matter über Bridge {node['name']}",
                        type=_matter_type(a, {ep}) or guess_type(" ".join([label, b_product]), "end"), power="", lqi=None,
                        online=bool(node["online"]) and reach is not False, parent=node["key"], parent_lqi=None, disabled=False, rssi=None,
                        transport="bridged", thread_role="", mac="", ips=[], firmware=_txt(g(10))))
    return out


def _f(obj, idx, name):
    """Feld einer Matter-Struktur: der Matter-Server liefert je nach Version Feldnummern ("5") oder Namen ("lqi")."""
    if not isinstance(obj, dict):
        return None
    for k in (str(idx), idx, name, name[:1].upper() + name[1:]):
        if k in obj:
            return obj[k]
    low = name.lower()
    return next((v for k, v in obj.items() if str(k).lower() == low), None)


def _mac(raw):
    """hardwareAddress: Base64 (Matter-Server), Hex oder schon „aa:bb:…“ -> „AA:BB:CC:DD:EE:FF“ (nur 6 Bytes)."""
    if not raw or not isinstance(raw, str):
        return ""
    s = raw.strip()
    if re.fullmatch(r"([0-9A-Fa-f]{2}[:-]){5}[0-9A-Fa-f]{2}", s):
        return s.replace("-", ":").upper()
    if re.fullmatch(r"[0-9A-Fa-f]{12}", s):
        b = bytes.fromhex(s)
    else:
        import base64
        try:
            b = base64.b64decode(s, validate=True)
        except ValueError:
            return ""
    return ":".join(f"{x:02X}" for x in b) if len(b) == 6 else ""


def _ipv4(raw):
    import base64
    out = []
    for a in raw or []:
        try:
            b = base64.b64decode(a, validate=True) if isinstance(a, str) and not re.fullmatch(r"[\d.]+", a) else None
        except ValueError:
            b = None
        if b and len(b) == 4:
            out.append(".".join(str(x) for x in b))
        elif isinstance(a, str) and re.fullmatch(r"\d+\.\d+\.\d+\.\d+", a):
            out.append(a)
    return [ip for ip in out if not ip.startswith(("169.254.", "0."))]


def _rssi(entry):
    for idx, name in ((6, "averageRssi"), (7, "lastRssi")):
        v = _f(entry, idx, name)
        if isinstance(v, (int, float)) and -120 < v < 0:
            return int(v)
    return None


def parse_matter(nodes_raw, server_info=None):
    """get_nodes-Ergebnis -> (info, nodes). Thread-Knoten bekommen Eltern über die RLOC16, WLAN/Ethernet-Knoten role="ip"."""
    nodes, by_rloc, net, bridged = [], {}, {}, []
    for x in nodes_raw or []:
        if not isinstance(x, dict) or x.get("node_id") is None:
            continue
        a = x.get("attributes") or {}
        nid = x["node_id"]
        vendor, product = _txt(a.get("0/40/1")), _txt(a.get("0/40/3"))
        label = _txt(a.get("0/40/5"))
        fm = a.get("0/49/65532")
        ifs = a.get("0/51/0") if isinstance(a.get("0/51/0"), list) else []
        thread = "0/53/1" in a or "0/53/7" in a or (isinstance(fm, int) and fm & 2)
        transport = "thread" if thread else "wifi" if isinstance(fm, int) and fm & 1 else "ethernet" if isinstance(fm, int) and fm & 4 else ""
        mac, ips = "", []
        for itf in ifs:
            typ = IF_TYPE.get(_f(itf, 7, "type"))
            if typ in ("wifi", "ethernet") and _f(itf, 1, "isOperational") is not False:
                mac = mac or _mac(_f(itf, 4, "hardwareAddress"))
                ips += _ipv4(_f(itf, 5, "IPv4Addresses") or _f(itf, 5, "iPv4Addresses"))
                transport = transport or typ
        role_n = a.get("0/53/1")
        trole = THREAD_ROLE.get(role_n, "")
        role = ("router" if trole in ("router", "leader") else "end") if thread else "ip"
        text = " ".join([label, product, _txt(a.get("0/40/8"))])
        n = dict(key=f"matter-{nid}", name=label or " ".join(v for v in (vendor, product) if v) or f"Matter-Knoten {nid}", role=role,
                 vendor=vendor, model=product, description=f"Matter über {dict(thread='Thread', wifi='WLAN', ethernet='Ethernet').get(transport, '?')}",
                 type=_matter_type(a) or guess_type(text, role), power="Batterie" if trole == "sleepy" else "", lqi=None,
                 online=bool(x.get("available")), parent=None, parent_lqi=None, disabled=False, rssi=None,
                 transport=transport or "unbekannt", thread_role=trole, mac=mac, ips=list(dict.fromkeys(ips)), firmware=_txt(a.get("0/40/10")),
                 _rloc=a.get("0/53/64"), _nb=a.get("0/53/7") if isinstance(a.get("0/53/7"), list) else [])
        if thread:
            if a.get("0/53/2"):
                net["name"] = a["0/53/2"]
            if a.get("0/53/0"):
                net["channel"] = a["0/53/0"]
            if isinstance(n["_rloc"], int):
                by_rloc[n["_rloc"]] = n
        nodes.append(n)
        br = _bridged(a, n, vendor, product)
        if br:  # echte Bridge mit fremden Geräten dahinter (Tasmota meldet sich als Bridge für sich selbst)
            n["type"] = "hub"
            bridged += br
    threads = [n for n in nodes if n["role"] in ("router", "end")]
    coord = None
    if threads:
        model = " · ".join(x for x in (net.get("name") or "", f"Kanal {net['channel']}" if net.get("channel") else "") if x) or "Thread"
        coord = dict(key="matter-thread", name="Thread-Netz", role="coordinator",
                     vendor="", model=model, description="Thread-Netz (Matter)",
                     type="hub", power="", lqi=None, online=True, parent=None, parent_lqi=None, disabled=False, rssi=None,
                     transport="thread", thread_role="", mac="", ips=[], firmware="", _rloc=None, _nb=[])
        nodes.insert(0, coord)
    for n in threads:
        rloc = n["_rloc"]
        if n["role"] == "end" and isinstance(rloc, int):
            p = by_rloc.get(rloc & 0xFC00)
            if p and p is not n:
                n["parent"] = p["key"]
                e = next((e for e in n["_nb"] if _f(e, 2, "rloc16") == p["_rloc"]), None)
                n["rssi"] = _rssi(e) if e else None
                if n["rssi"] is None:  # andersherum: Eintrag des Kindes in der Tabelle des Routers
                    e = next((e for e in p["_nb"] if _f(e, 2, "rloc16") == rloc), None)
                    n["rssi"] = _rssi(e) if e else None
        if n["role"] == "end" and n["rssi"] is None and len(n["_nb"]) == 1:
            n["rssi"] = _rssi(n["_nb"][0])  # Endgeräte kennen nur ihren Elternteil
        if n["role"] == "router":  # stärkste Router-Nachbarschaft als Anhaltspunkt für die Funkverbindung
            vals = [_rssi(e) for e in n["_nb"] if not _f(e, 13, "isChild")]
            vals = [v for v in vals if v is not None]
            n["rssi"] = max(vals) if vals else None
        if not n["parent"]:
            n["parent"] = coord["key"]
    for n in nodes:
        n.pop("_rloc", None)
        n.pop("_nb", None)
    nodes += bridged
    si = server_info or {}
    info = dict(kind="matter", version=si.get("sdk_version") or "", coordinator=coord["name"] if coord else "",
                devices=sum(1 for n in nodes if n["role"] != "coordinator"), online=sum(1 for n in nodes if n["online"] and n["role"] != "coordinator"),
                mapped=bool(by_rloc), thread=len(threads), ip=sum(1 for n in nodes if n["role"] == "ip"),
                bridged=len(bridged), network=net.get("name") or "",
                channel=net.get("channel"))
    return info, nodes


def _matter(conf, state):
    from .wsclient import WSError, WebSocket
    host = (conf.get("host") or "").strip()
    port = int(conf.get("port") or 0)
    port = 5580 if port in (0, 1883) else port
    url = host if host.startswith(("ws://", "wss://")) else f"ws://{host.split('://')[-1].rstrip('/')}:{port}/ws"
    try:
        ws = WebSocket(url, timeout=15)
    except WSError as ex:
        raise DriverError(f"Matter-Server nicht erreichbar: {ex}")
    try:
        first = ws.recv_json()  # server_info kommt unaufgefordert
        si = first.get("result", first) if isinstance(first, dict) else {}
        ws.send({"message_id": "nodes", "command": "get_nodes"})
        for _ in range(50):
            m = ws.recv_json()
            if isinstance(m, dict) and m.get("message_id") == "nodes":
                break
        else:
            raise DriverError("Matter-Server antwortet nicht auf get_nodes")
    except (WSError, ValueError) as ex:
        raise DriverError(f"Matter-Server: {ex}")
    finally:
        ws.close()
    if "error_code" in m:
        raise DriverError(f"Matter-Server meldet: {m.get('details') or m.get('error_code')}")
    if not isinstance(m.get("result"), list):
        raise DriverError("Unerwartete Antwort des Matter-Servers (keine Knotenliste)")
    return parse_matter(m["result"], si if isinstance(si, dict) else {})


def poll(conf, state):
    state = dict(state)
    info, nodes = {"zwavejs": _zwave, "matter": _matter}.get(conf.get("kind"), _zigbee)(conf, state)
    return dict(info=info, nodes=nodes), {"devices": info["devices"], "online": info["online"]}, state


def test(conf):
    res, _, _ = poll(dict(conf, map_hours="0"), {})
    return dict(kind=res["info"]["kind"], devices=res["info"]["devices"], online=res["info"]["online"], coordinator=res["info"]["coordinator"])


def action(conf, state, kind, params):
    raise DriverError("Diese Integration kann nur lesen")
