"""Topologie: Baum aus den Verbindungen (Uplinks) mit Positionen für Oberfläche und PDF.

Darstellung von links nach rechts: Spalte = Tiefe im Baum, Zeile = Reihenfolge der Blätter. WLAN-Clients und VMs eines
Geräts werden ab einer Mindestzahl zu einer Gruppe zusammengefasst, die sich aufklappen lässt. Wahlweise bilden eigene
Gruppen, Standort, Tag oder VLAN die Boxen (siehe topogroups.py); Geräte ohne Angabe fallen auf WLAN/VM zurück.
"""
import math

from . import inventory, topogroups

COLW, ROWH = 280, 64           # Abstand der Spalten und Zeilen (Einheiten der Zeichnung)
NODE_W, NODE_H = 220, 48
INET_GAP = 110                 # zusätzlicher Platz für die Traffic-Anzeige an der Internet-Leitung
COLLAPSE = ("wlan", "virtual", "radio", "vpn")  # Verbindungsarten, die zusammengefasst werden (Schwellwerte in topogroups.DEFAULTS)
GRID_MIN, GRID_MIN_ROWS, GRID_GAP = 8, 6, 40  # ab so vielen Endgeräten an einem Gerät: Raster mit mindestens so vielen Zeilen je Spalte
ROOT_ORDER = ("modem", "router", "firewall", "switch", "mesh", "ap", "hypervisor", "server", "nas")


def _rank(d):
    return (ROOT_ORDER.index(d["type"]) if d["type"] in ROOT_ORDER else len(ROOT_ORDER), inventory.natural(d["name"]))


INFRA_TYPES = ("modem", "router", "firewall", "switch", "ap", "mesh", "repeater", "powerline", "hypervisor", "server", "nas")
FILTER_KINDS = ("infra", "offline", "location", "vlan", "group", "tag")


def _loc_tree(c, pid, lid):
    """Standort mit allen Unter-Standorten."""
    kids = {}
    for r in c.execute("SELECT id, parent_id FROM locations WHERE profile_id=?", (pid,)):
        kids.setdefault(r["parent_id"], []).append(r["id"])
    out, todo = set(), [lid]
    while todo:
        x = todo.pop()
        if x not in out:
            out.add(x)
            todo += kids.get(x, [])
    return out


def filter_options(c, pid, devs):
    """Was sich als Filter wählen lässt (nur Werte, die bei Geräten vorkommen)."""
    locs = {}
    for d in devs.values():
        if d.get("location_id"):
            locs[d["location_id"]] = d["location"]
    vl = {}
    for key, label, _ in topogroups.keys(c, pid, devs, "vlan").values():
        vl[key[1:]] = label
    tags = sorted({str(t) for d in devs.values() for t in d.get("tags") or [] if str(t).strip()}, key=str.lower)
    groups = [dict(id=g["id"], name=g["name"]) for g in topogroups.list_groups(c, pid) if g["members"]]
    return dict(location=[dict(value=str(k), label=v) for k, v in sorted(locs.items(), key=lambda x: x[1].lower())],
                vlan=[dict(value=k, label=v) for k, v in sorted(vl.items(), key=lambda x: int(x[0]))],
                group=[dict(value=str(g["id"]), label=g["name"]) for g in groups], tag=[dict(value=t, label=t) for t in tags])


def matches(c, pid, devs, kind, value):
    """Geräte, die der Filter trifft. -> set(device_id)"""
    if kind == "infra":
        return {i for i, d in devs.items() if d["type"] in INFRA_TYPES}
    if kind == "offline":
        return {i for i, d in devs.items() if d["online"] == 0}
    if kind == "location":
        try:
            lids = _loc_tree(c, pid, int(value))
        except ValueError:
            return set()
        return {i for i, d in devs.items() if d.get("location_id") in lids}
    if kind == "vlan":
        return {i for i, (key, _, _) in topogroups.keys(c, pid, devs, "vlan").items() if key == f"v{value}"}
    if kind == "group":
        g = next((g for g in topogroups.list_groups(c, pid) if str(g["id"]) == str(value)), None)
        return set(g["members"]) & set(devs) if g else set()
    if kind == "tag":
        return {i for i, d in devs.items() if value in [str(t) for t in d.get("tags") or []]}
    return set(devs)


def build(c, pid, expanded=(), status="confirmed", traffic=False, filt=None):
    """filt = (Art, Wert) aus FILTER_KINDS: nur passende Geräte und ihre Uplink-Kette (als context markiert) zeigen;
    die Anordnung entsteht dann neu (von Hand verschobene Positionen gelten nur ohne Filter)."""
    COLW = globals()["COLW"] + (90 if traffic else 0)  # Platz für die Durchsatz-Angaben an den Linien
    devs = {d["id"]: d for d in inventory.list_devices(c, pid, status)}
    _root_at_gateway(devs, _gateway(c, pid, devs))
    options = filter_options(c, pid, devs)
    context, fstate = set(), None
    if filt and filt[0] in FILTER_KINDS:
        hit = matches(c, pid, devs, *filt)
        keep = set(hit)
        for i in hit:  # Uplink-Kette bis zur Wurzel, damit der Baum zusammenhängt
            u, seen = devs[i].get("uplink"), set()
            while u and u["device_id"] in devs and u["device_id"] not in seen:
                seen.add(u["device_id"])
                keep.add(u["device_id"])
                u = devs[u["device_id"]].get("uplink")
        context = keep - hit
        fstate = dict(kind=filt[0], value=filt[1], matched=len(hit), total=len(devs))
        devs = {i: d for i, d in devs.items() if i in keep}
    children = {}
    for d in devs.values():
        u = d.get("uplink")
        if u and u["device_id"] in devs:
            children.setdefault(u["device_id"], []).append(d)
    roots = [d for d in devs.values() if not (d.get("uplink") and d["uplink"]["device_id"] in devs)]
    linked = [d for d in roots if children.get(d["id"])] + [d for d in roots if not children.get(d["id"]) and d["type"] in ROOT_ORDER[:5]]
    loose = [d for d in roots if d not in linked]
    expanded = {str(x) for x in expanded}
    gs = topogroups.settings(c, pid)
    limit = {"wlan": gs["min_wlan"], "virtual": gs["min_virtual"], "radio": gs["min_wlan"], "vpn": gs["min_wlan"]}
    attr = topogroups.keys(c, pid, devs, gs["group_by"]) if gs["group_by"] != "medium" else {}

    nodes, edges = [], []
    row = [0]
    import json as _json
    radio = {r["id"]: (_json.loads(r["data"] or "{}").get("radio") or {}) for r in c.execute(
        "SELECT id, data FROM devices WHERE profile_id=? AND json_extract(data,'$.radio') IS NOT NULL", (pid,))}
    from . import clienttraffic
    sig = {}
    smap = clienttraffic.signals(c, pid)
    if smap:
        for r in c.execute("""SELECT i.device_id, i.mac FROM interfaces i JOIN devices d ON d.id=i.device_id
                              WHERE d.profile_id=? AND i.mac<>''""", (pid,)):
            v = smap.get(r["mac"].upper())
            if v and (r["device_id"] not in sig or v["dbm"] > sig[r["device_id"]]["dbm"]):
                sig[r["device_id"]] = v

    def node_of(d, depth):
        return dict(id=f"d{d['id']}", device_id=d["id"], kind="device", name=d["name"], type=d["type"], ip=(d["ips"] or [{}])[0].get("address", ""),
                    mac=d["mac"], online=d["online"], last_seen=d["last_seen"], model=" ".join(x for x in (d["manufacturer"], d["model"]) if x),
                    ports_total=d["ports_total"], ports_used=d["ports_used"], location=d["location"], depth=depth, fw_update=d.get("fw_update", False),
                    context=d["id"] in context, hostname=d.get("hostname") or "", lqi=(radio.get(d["id"]) or {}).get("lqi"),
                    signal=(sig.get(d["id"]) or {}).get("dbm", (radio.get(d["id"]) or {}).get("rssi")),
                    signal_src=(sig.get(d["id"]) or {}).get("source") or ("Thread" if (radio.get(d["id"]) or {}).get("rssi") is not None else None))

    def place(d, depth):
        n = node_of(d, depth)
        nodes.append(n)
        kids = sorted(children.get(d["id"], []), key=_rank)
        # Zuordnung Kind -> Gruppe: zuerst eigene Gruppe/Standort/Tag/VLAN (nur Endgeräte), sonst WLAN/virtuell
        cand = {}
        for k in kids:
            a = attr.get(k["id"]) if not children.get(k["id"]) else None
            if a:
                cand.setdefault(a[0], dict(label=a[1], color=a[2], kind=gs["group_by"], members=[]))["members"].append(k)
        groups = {key: g for key, g in cand.items() if gs["min_group"] and len(g["members"]) >= gs["min_group"]}
        member_of = {k["id"]: key for key, g in groups.items() for k in g["members"]}
        rest = {}
        for k in kids:
            m = k["uplink"]["medium"]
            if k["id"] not in member_of and m in COLLAPSE:
                rest.setdefault(m, []).append(k)
        for m, ks in rest.items():
            if limit[m] and len(ks) >= limit[m]:
                groups[m] = dict(label="", color="", kind="medium", members=ks)
                for k in ks:
                    member_of[k["id"]] = m
        collapsed = set() if "*" in expanded else {key for key in groups if f"{d['id']}:{key}" not in expanded}  # *: alles aufgeklappt (Topologie B)
        ys = []
        shown = [k for k in kids if member_of.get(k["id"]) not in collapsed]
        leaf_ids = {k["id"] for k in shown if not children.get(k["id"])}
        grid = leaf_ids if len(leaf_ids) > GRID_MIN else set()
        n["expanded_groups"] = sorted(key for key in groups if key not in collapsed)
        for k in kids:
            key = member_of.get(k["id"])
            if key in collapsed:
                g = groups[key]
                if k is g["members"][0]:  # die Gruppe einmal anstelle ihrer Mitglieder
                    gid = f"g{d['id']}:{key}"
                    ms = g["members"]
                    media = {x["uplink"]["medium"] for x in ms}
                    m = media.pop() if len(media) == 1 else "lan"
                    on = sum(1 for x in ms if x["online"] == 1)
                    gn = dict(id=gid, kind="group", key=key, group_kind=g["kind"], label=g["label"], color=g["color"], medium=m,
                              parent=d["id"], count=len(ms), online_count=on, depth=depth + 1,
                              names=[x["name"] for x in ms][:40], member_ids=[x["id"] for x in ms], x=(depth + 1) * COLW, y=row[0] * ROWH,
                              search=" ".join(" ".join([x["name"], x.get("hostname") or "", x["mac"] or ""] + [i["address"] for i in x["ips"] or []])
                                              for x in ms).lower()[:4000])
                    row[0] += 1
                    nodes.append(gn)
                    edges.append(dict(source=n["id"], target=gid, medium=m, label=""))
                    ys.append(gn["y"])
                continue
            if grid and k["id"] in grid:
                continue  # Endgeräte im Raster, siehe unten
            child = place(k, depth + 1)
            edges.append(_edge(c, n["id"], child["id"], k["uplink"]))
            ys.append(child["y"])
        if grid:
            # viele Endgeräte am selben Gerät: in mehreren Spalten nebeneinander statt einer langen Liste (Bildschirme sind breiter als hoch)
            leaves = [k for k in kids if k["id"] in grid]
            per_col = max(GRID_MIN_ROWS, math.ceil(math.sqrt(len(leaves) * 3)))
            start = row[0]
            for i, k in enumerate(leaves):
                col, r = divmod(i, per_col)
                child = node_of(k, depth + 1)
                child.update(x=(depth + 1) * COLW + col * (NODE_W + GRID_GAP), y=(start + r) * ROWH, children=0, grid_col=col)
                nodes.append(child)
                edges.append(_edge(c, n["id"], child["id"], k["uplink"]))
                if col == 0:
                    ys.append(child["y"])
            row[0] = start + min(len(leaves), per_col)
        n["x"] = depth * COLW
        if ys:
            n["y"] = (min(ys) + max(ys)) / 2
        else:
            n["y"] = row[0] * ROWH
            row[0] += 1
        n["children"] = len(kids)
        return n

    for r in sorted(linked, key=_rank):
        place(r, 0)
        row[0] += 0.4  # etwas Luft zwischen getrennten Bäumen
    loose_start = row[0]
    if loose:
        row[0] += 0.6
        for d in sorted(loose, key=_rank):
            place(d, 0)
    internet = _internet(c, pid, devs, [d for d in linked if d["type"] in ("modem", "router", "firewall")])
    if internet:
        # Internet als eigene Spalte vor dem WAN-Router; alles andere rückt eine Spalte nach rechts
        for n in nodes:
            n["x"] += COLW + INET_GAP
            n["depth"] += 1
        wan_nodes = [n for n in nodes if n.get("device_id") in internet["routers"]]
        y = (min(n["y"] for n in wan_nodes) + max(n["y"] for n in wan_nodes)) / 2 if wan_nodes else 0
        nodes.insert(0, dict(id="internet", kind="internet", name="Internet", x=0, y=y, depth=0, online=internet["connected"],
                             rx_bps=internet["rx_bps"], tx_bps=internet["tx_bps"], max_down=internet["max_down"], max_up=internet["max_up"],
                             source=internet["source"], uptime=internet["uptime"], updated=internet["updated"], isp=_isp(c, pid)))
        for n in wan_nodes:
            edges.insert(0, dict(source="internet", target=n["id"], medium="wan", label="", connected=internet["connected"],
                                 rx_bps=internet["rx_bps"], tx_bps=internet["tx_bps"], child_label=_wan_port(c, n["device_id"])))
    if traffic:
        _add_traffic(c, pid, edges, nodes)
    for n in nodes:
        n.pop("member_ids", None)
    for e in edges:
        e.pop("port_id", None)
        e.pop("local_port_id", None)
    width = max((max([n["depth"] for n in nodes] or [0]) + 1) * COLW + (INET_GAP if internet else 0),
                max([n["x"] + NODE_W + 60 for n in nodes] or [0]))
    height = max(row[0], 1) * ROWH
    # von Hand verschobene Knoten
    pos = {} if fstate else {r["node"]: (r["x"], r["y"]) for r in c.execute("SELECT node, x, y FROM topo_positions WHERE profile_id=?", (pid,))}
    for n in nodes:
        if n["id"] in pos:
            n["x"], n["y"] = pos[n["id"]]
            n["pinned"] = True
    if pos:
        width = max(width, max(n["x"] for n in nodes) + COLW)
        height = max(height, max(n["y"] for n in nodes) + ROWH)
    # tatsächlich belegte Fläche (verschobene Knoten können links/oberhalb des Ursprungs liegen)
    bbox = [min([n["x"] for n in nodes] or [0]), min([n["y"] - NODE_H / 2 for n in nodes] or [0]),
            max([n["x"] + NODE_W for n in nodes] or [0]), max([n["y"] + NODE_H / 2 for n in nodes] or [0])]
    return dict(nodes=nodes, edges=edges, width=width, height=height, node_w=NODE_W, node_h=NODE_H,
                loose_from=(loose_start + 0.6) * ROWH if loose and not any(n.get("pinned") for n in nodes) else None, total=len(devs),
                pinned=sum(1 for n in nodes if n.get("pinned")), bbox=bbox, grouping=gs, filter=fstate, filters=options)


def _edge(c, src, dst, u):
    """Kante zum übergeordneten Gerät; bei Link Aggregation mit allen Leitungen (Ports, Geschwindigkeiten)."""
    e = dict(source=src, target=dst, medium=u["medium"], label=u["port_name"] or "", child_label=u["local_port_name"] or "",
             port_id=u.get("port_id"), local_port_id=u.get("local_port_id"))
    if u.get("lag"):
        ms = [u] + u["lag"]
        e.update(lag=len(ms), lag_mode=u.get("lag_mode") or "lacp",
                 label="+".join(m["port_name"] for m in ms if m["port_name"]), child_label="+".join(m["local_port_name"] for m in ms if m["local_port_name"]),
                 lag_ports=[m["port_id"] for m in ms if m["port_id"]], lag_local_ports=[m["local_port_id"] for m in ms if m["local_port_id"]])
        sp = [r["speed"] for r in (c.execute("SELECT speed FROM interfaces WHERE id=?", (i,)).fetchone() for i in e["lag_ports"]) if r]
        e["lag_speeds"] = [x for x in sp if x]
    return e


def save_positions(c, pid, positions):
    """positions = {knoten_id: [x, y]}; null entfernt die Position eines Knotens."""
    import re
    for node, xy in list(positions.items())[:2000]:
        if not re.fullmatch(r"d\d+|g\d+:(wlan|virtual|[clv]\d+|t[0-9a-f]{10})|internet", str(node)):
            continue
        if xy is None:
            c.execute("DELETE FROM topo_positions WHERE profile_id=? AND node=?", (pid, node))
            continue
        x, y = (max(-100000.0, min(100000.0, float(v))) for v in xy[:2])
        c.execute("INSERT INTO topo_positions(profile_id, node, x, y) VALUES(?,?,?,?) "
                  "ON CONFLICT(profile_id, node) DO UPDATE SET x=excluded.x, y=excluded.y", (pid, node, x, y))


def _add_traffic(c, pid, edges, nodes=()):
    """Durchsatz an den Verbindungen, aus Sicht des angeschlossenen Geräts (down_bps/up_bps):
    1. kabelgebunden aus den Port-Daten (SNMP, MikroTik, OPNsense, Controller) – am Port des übergeordneten Geräts ist „out“ der Download;
    2. sonst die Live-Rate je Client aus den Integrationen (Omada, UniFi, MikroTik, OPNsense, Proxmox), traffic_src nennt die Quelle;
    3. sonst bei WLAN die Datenmenge der letzten 24 Stunden (ASUS Traffic Analyzer) als today_bytes.
    Zusammengefasste Gruppen (WLAN, virtuell) bekommen die Summe ihrer Mitglieder."""
    from . import clienttraffic
    from .integrations import live_ports
    cache = {}

    def port(iid):
        if not iid:
            return None, None
        r = c.execute("SELECT device_id, port_no FROM interfaces WHERE id=?", (iid,)).fetchone()
        if not r or r["port_no"] is None:
            return None, None
        if r["device_id"] not in cache:
            cache[r["device_id"]] = live_ports(c, r["device_id"])
        return cache[r["device_id"]].get(r["port_no"]), r

    live, today = clienttraffic.collect(c, pid)
    members = {n["id"]: n.get("member_ids") or [] for n in nodes if n.get("kind") == "group"}
    mac_of = {}

    def per_device(ids):
        lv, td = [], []
        for did in ids:
            if did not in mac_of:
                mac_of[did] = clienttraffic.macs_of(c, did)
            a, b = clienttraffic.device(live, today, mac_of[did])
            lv += [a] if a else []
            td += [b] if b else []
        return lv, td

    def lag_sum(ids, swap):
        vals = [port(i)[0] for i in ids]
        vals = [v for v in vals if v and v.get("in_bps") is not None]
        if not vals:
            return None
        a, b = sum(v.get("out_bps") or 0 for v in vals), sum(v.get("in_bps") or 0 for v in vals)
        return (b, a) if swap else (a, b)

    for e in edges:
        if e.get("medium") == "wan":
            continue
        if e.get("lag"):  # Bündel: Summe über alle Leitungen
            v = lag_sum(e.get("lag_ports") or [], False) or lag_sum(e.get("lag_local_ports") or [], True)
            if v:
                e["down_bps"], e["up_bps"] = v
                continue
        lp, _ = port(e.get("port_id"))            # Port am übergeordneten Gerät
        if lp and lp.get("in_bps") is not None:
            e["down_bps"], e["up_bps"] = lp.get("out_bps"), lp.get("in_bps")
            continue
        lp, _ = port(e.get("local_port_id"))      # Uplink-Port am Gerät selbst (z. B. Switch hinter Switch)
        if lp and lp.get("in_bps") is not None:
            e["down_bps"], e["up_bps"] = lp.get("in_bps"), lp.get("out_bps")
            continue
        if not (live or today):
            continue
        tgt = str(e["target"])
        ids = members.get(tgt) if tgt.startswith("g") else [int(tgt[1:])] if tgt.startswith("d") else []
        lv, td = per_device(ids or [])
        if lv:
            e["down_bps"], e["up_bps"] = sum(x["down"] for x in lv), sum(x["up"] for x in lv)
            e["traffic_src"] = lv[0]["source"]
        elif td:
            e["today_bytes"] = sum(x["rx"] + x["tx"] for x in td)


def _wan_port(c, did):
    """Eingang des Routers für die Internet-Leitung: Port nach Art (Kabel, DSL, Glasfaser) oder Name (WAN, Internet …)."""
    import re
    best = ""
    for r in c.execute("SELECT name, kind FROM interfaces WHERE device_id=? AND role='port' ORDER BY port_no", (did,)):
        if r["kind"] in ("coax", "dsl", "fiber"):
            return r["name"] or {"coax": "Kabel", "dsl": "DSL", "fiber": "Glasfaser"}[r["kind"]]
        if not best and re.search(r"wan|internet|dsl|kabel|cable|fiber|glasfaser|uplink", r["name"] or "", re.I):
            best = r["name"]
    return best


def _gateway(c, pid, devs):
    """Gerät mit dem Internetanschluss laut Integration (FRITZ!Box, Gateway von UniFi/Omada, MikroTik, OPNsense) oder None."""
    inet = _internet(c, pid, devs, [])
    return next(iter(inet["routers"])) if inet and len(inet["routers"]) == 1 else None


def _root_at_gateway(devs, gw):
    """Baum am Internet-Gateway aufhängen: Hängt das Gateway laut Erkennung selbst an einem anderen Gerät (z. B. weil ein
    Switch am Port zur FRITZ!Box nur deren Adresse sieht), wird die Richtung auf dem Weg zur bisherigen Wurzel nur für die
    Darstellung umgedreht – der Switch hängt dann unter dem Router, und alle Linien laufen von links nach rechts."""
    if not gw or gw not in devs:
        return
    path, seen = [gw], {gw}
    while True:
        u = devs[path[-1]].get("uplink")
        if not u or u["device_id"] not in devs or u["device_id"] in seen or u.get("medium") in ("wlan", "mesh", "virtual", "radio", "vpn"):
            break
        path.append(u["device_id"])
        seen.add(u["device_id"])
    if len(path) < 2:
        return
    if any(devs[x]["type"] in ("router", "firewall", "modem") for x in path[1:]):
        return  # Router hinter einem anderen Router/Modem (doppeltes NAT): die erkannte Richtung stimmt
    new = {gw: None}
    for a, b in zip(path, path[1:]):  # a hing an b -> jetzt hängt b an a; Ports tauschen die Seite
        u = devs[a]["uplink"]
        new[b] = dict(u, device_id=a, device_name=devs[a]["name"], port_name=u.get("local_port_name") or "", local_port_name=u.get("port_name") or "",
                      port_id=u.get("local_port_id"), local_port_id=u.get("port_id"),
                      lag=[dict(port_id=m.get("local_port_id"), port_name=m.get("local_port_name") or "", local_port_id=m.get("port_id"),
                                local_port_name=m.get("port_name") or "") for m in u.get("lag") or []])
    for k, v in new.items():
        devs[k] = dict(devs[k], uplink=v)


def _isp(c, pid):
    from . import isp
    return isp.view(isp.get(c, pid))


def _internet(c, pid, devs, root_routers):
    """Internet-Knoten: verbunden mit dem Gerät der FRITZ!Box-Integration bzw. dem Gateway von UniFi (mit WAN-Status und Traffic),
    sonst mit den Routern/Modems ohne Uplink (Status unbekannt)."""
    import json
    for r in c.execute("""SELECT * FROM integrations WHERE profile_id=? AND driver IN ('fritzbox','unifi','omada','mikrotik','opnsense','pfsense') AND enabled=1
                          ORDER BY driver<>'fritzbox', id""", (pid,)):
        st = json.loads(r["state"] or "{}")
        wan = (st.get("result") or {}).get("wan") or {}
        target = r["device_id"]
        if wan.get("mac") and r["driver"] in ("unifi", "omada"):  # Controller: WAN hängt am Gateway, nicht am Controller selbst
            m = c.execute("SELECT i.device_id FROM interfaces i JOIN devices d ON d.id=i.device_id WHERE d.profile_id=? AND i.mac=?",
                          (pid, wan["mac"])).fetchone()
            target = m["device_id"] if m else None
        if r["driver"] != "fritzbox" and not wan:
            continue
        if target in devs:
            return dict(routers={target}, connected=1 if wan.get("connected") else (0 if wan.get("connected") is False else None),
                        rx_bps=wan.get("rx_bps"), tx_bps=wan.get("tx_bps"), max_down=wan.get("max_down"), max_up=wan.get("max_up"),
                        uptime=wan.get("uptime"), source=r["name"], updated=r["last_ok"])
    if root_routers:
        return dict(routers={d["id"] for d in root_routers}, connected=None, rx_bps=None, tx_bps=None, max_down=None, max_up=None,
                    uptime=None, source="", updated=None)
    return None
