"""VLAN-Plan: welcher Port in welchem VLAN – produktiv (Ist) und geplant (Soll), mit Umstellungsliste und Prüfungen.

Produktiv steht in port_vlans. Bei Geräten mit passender Integration kommt der Stand vom Gerät bzw. Controller (nur lesend,
source = Treiber: snmp, mikrotik, opnsense, unifi, omada) und wird bei jeder Abfrage ersetzt; bei anderen Geräten pflegt man
ihn von Hand (source='manual'). SNMP liest direkt am Switch und hat Vorrang vor einem Controller.
Der Plan ist eine eigene vollständige Kopie (port_vlans_plan), angelegt aus dem produktiven Stand. Abweichungen ergeben
die Umstellungsliste; bei SNMP-Switches erledigt sie sich, sobald der Switch den neuen Stand meldet, bei anderen Geräten
übernimmt man einen Port mit „umgesetzt“. VLANs, die es nur im Plan gibt, haben planned=1.

díktyo schreibt nichts auf die Switches – umgestellt wird am Gerät.
"""
import ipaddress
import json

from .db import now

PALETTE = ["#00E5FF", "#FFB020", "#2EE59D", "#FF4D6A", "#4D8CFF", "#C77DFF", "#19F5C8", "#FF7A45", "#E6E600", "#FF66C4", "#8FB4FF", "#A3E635"]
# Netzwerkgeräte im VLAN-Plan; Endgeräte (PC, Laptop …) stehen getrennt darunter – ihr VLAN legt meist der Switch-Port fest
VLAN_TYPES = ("router", "switch", "ap", "mesh", "firewall", "modem", "repeater", "powerline", "hypervisor", "server", "nas")


class VlanError(Exception):
    pass


def color_of(v):
    return v["color"] or PALETTE[v["vid"] % len(PALETTE)]


def _settings(c, pid):
    r = c.execute("SELECT settings FROM profiles WHERE id=?", (pid,)).fetchone()
    return json.loads(r["settings"] or "{}") if r else {}


def _save_settings(c, pid, st):
    c.execute("UPDATE profiles SET settings=? WHERE id=?", (json.dumps(st, ensure_ascii=False), pid))


def plan_info(c, pid):
    return _settings(c, pid).get("vlan_plan")


# ------------------------------------------------------------ vom Switch gelesen (SNMP)
SOURCES = {"snmp": "SNMP", "mikrotik": "MikroTik", "opnsense": "OPNsense", "unifi": "UniFi", "omada": "Omada", "openwrt": "OpenWrt"}


def apply_switch(c, pid, did, vres, source="snmp"):
    """Produktiven Stand eines Geräts aus einer Integration übernehmen. vres = {"vlans": [{vid, name}], "ports": {no: {untagged, tagged}}}"""
    if not vres or not vres.get("ports"):
        return 0
    if source != "snmp" and c.execute("""SELECT 1 FROM port_vlans pv JOIN interfaces i ON i.id=pv.interface_id
                                         WHERE i.device_id=? AND pv.source='snmp' LIMIT 1""", (did,)).fetchone():
        return 0  # SNMP liest direkt am Switch – das hat Vorrang
    have = {r["vid"]: r["id"] for r in c.execute("SELECT id, vid FROM vlans WHERE profile_id=?", (pid,))}
    names = {int(v["vid"]): v.get("name") or "" for v in vres.get("vlans", [])}
    used = {int(x) for p in vres["ports"].values() for x in ([p.get("untagged")] if p.get("untagged") else []) + list(p.get("tagged") or [])}
    for vid in sorted(used):
        if vid not in have and 1 <= vid <= 4094:
            have[vid] = c.execute("INSERT INTO vlans(profile_id, vid, name, description) VALUES(?,?,?,?)",
                                  (pid, vid, names.get(vid, "")[:80], "vom Switch gelesen" if source == "snmp" else f"aus {SOURCES.get(source, source)} gelesen")).lastrowid
        elif vid in have:  # VLAN gibt es am Switch: nicht mehr nur geplant; Name ergänzen, wenn noch leer
            c.execute("UPDATE vlans SET planned=0 WHERE id=? AND planned=1", (have[vid],))
            if names.get(vid):
                c.execute("UPDATE vlans SET name=? WHERE id=? AND name=''", (names[vid][:80], have[vid]))
    ports = {r["port_no"]: r["id"] for r in c.execute("SELECT id, port_no FROM interfaces WHERE device_id=? AND role='port'", (did,))}
    c.execute(f"DELETE FROM port_vlans WHERE interface_id IN ({','.join('?' * len(ports))})", list(ports.values())) if ports else None
    n = 0
    for no, p in vres["ports"].items():
        iid = ports.get(int(no))
        if not iid:
            continue
        u = p.get("untagged")
        if u and u in have:
            c.execute("INSERT OR REPLACE INTO port_vlans(interface_id, vlan_id, tagged, source) VALUES(?,?,0,?)", (iid, have[u], source))
        for t in p.get("tagged") or []:
            if t in have and t != u:
                c.execute("INSERT OR REPLACE INTO port_vlans(interface_id, vlan_id, tagged, source) VALUES(?,?,1,?)", (iid, have[t], source))
        n += 1
    return n


# ------------------------------------------------------------ Zuordnung ändern
def _table(mode):
    if mode not in ("prod", "plan"):
        raise VlanError("Unbekannter Modus")
    return "port_vlans" if mode == "prod" else "port_vlans_plan"


def snmp_devices(c, pid):
    """Geräte, deren produktiven Stand eine Integration liefert -> {device_id: Quelle} (Name historisch: zuerst nur SNMP)."""
    return {r["device_id"]: r["source"] for r in c.execute("""SELECT i.device_id, MIN(pv.source) AS source FROM port_vlans pv
                                                 JOIN interfaces i ON i.id=pv.interface_id JOIN devices d ON d.id=i.device_id
                                                 WHERE d.profile_id=? AND pv.source<>'manual' GROUP BY i.device_id""", (pid,))}


def set_ports(c, pid, mode, iface_ids, untagged="keep", tagged=None):
    """Mehrere Ports auf einmal: untagged = "keep" | None (kein VLAN) | vlan_id; tagged = {vlan_id: True/False} (fehlend = unverändert)."""
    tbl = _table(mode)
    if mode == "plan" and not plan_info(c, pid):
        raise VlanError("Es gibt noch keinen Plan")
    vlans = {r["id"] for r in c.execute("SELECT id FROM vlans WHERE profile_id=?", (pid,))}
    if mode == "prod":
        if untagged not in ("keep", None) and c.execute("SELECT planned FROM vlans WHERE id=?", (untagged,)).fetchone()["planned"]:
            raise VlanError("Geplante VLANs gibt es nur im Plan")
    rows = c.execute(f"""SELECT i.id, i.device_id FROM interfaces i JOIN devices d ON d.id=i.device_id
                         WHERE d.profile_id=? AND i.role='port' AND i.id IN ({','.join('?' * len(iface_ids)) or 'NULL'})""",
                     (pid, *iface_ids)).fetchall()
    if not rows:
        raise VlanError("Keine Ports gewählt")
    if mode == "prod" and {r["device_id"] for r in rows} & set(snmp_devices(c, pid)):
        raise VlanError("Dieses Gerät meldet seine VLANs selbst (Integration) – der produktive Stand lässt sich hier nicht ändern")
    tagged = {int(k): bool(v) for k, v in (tagged or {}).items()}
    for k in list(tagged) + ([untagged] if untagged not in ("keep", None) else []):
        if k not in vlans:
            raise VlanError("VLAN nicht gefunden")
    ins = (f"INSERT OR REPLACE INTO {tbl}(interface_id, vlan_id, tagged, source) VALUES(?,?,?,'manual')" if mode == "prod"
           else f"INSERT OR REPLACE INTO {tbl}(interface_id, vlan_id, tagged) VALUES(?,?,?)")
    for r in rows:
        iid = r["id"]
        if untagged != "keep":
            c.execute(f"DELETE FROM {tbl} WHERE interface_id=? AND tagged=0", (iid,))
            if untagged:
                c.execute(f"DELETE FROM {tbl} WHERE interface_id=? AND vlan_id=?", (iid, untagged))
                c.execute(ins, (iid, untagged, 0))
        cur_u = c.execute(f"SELECT vlan_id FROM {tbl} WHERE interface_id=? AND tagged=0", (iid,)).fetchone()
        for vid, on in tagged.items():
            if on and not (cur_u and cur_u["vlan_id"] == vid):
                c.execute(ins, (iid, vid, 1))
            elif not on:
                c.execute(f"DELETE FROM {tbl} WHERE interface_id=? AND vlan_id=? AND tagged=1", (iid, vid))
    return len(rows)


# ------------------------------------------------------------ Plan
def plan_start(c, pid, note=""):
    if plan_info(c, pid):
        raise VlanError("Es gibt schon einen Plan")
    c.execute("""DELETE FROM port_vlans_plan WHERE interface_id IN (SELECT i.id FROM interfaces i JOIN devices d ON d.id=i.device_id WHERE d.profile_id=?)""", (pid,))
    c.execute("""INSERT INTO port_vlans_plan(interface_id, vlan_id, tagged) SELECT pv.interface_id, pv.vlan_id, pv.tagged FROM port_vlans pv
                 JOIN interfaces i ON i.id=pv.interface_id JOIN devices d ON d.id=i.device_id WHERE d.profile_id=?""", (pid,))
    st = _settings(c, pid)
    st["vlan_plan"] = dict(created=now(), note=str(note or "").strip()[:NOTE_MAX])
    _save_settings(c, pid, st)


NOTE_MAX = 2000


def plan_note(c, pid, note):
    """Beschreibung des Plans ändern (steht in der Plan-Leiste)."""
    st = _settings(c, pid)
    if not st.get("vlan_plan"):
        raise VlanError("Es gibt noch keinen Plan")
    st["vlan_plan"]["note"] = str(note or "").strip()[:NOTE_MAX]
    _save_settings(c, pid, st)


def _drop_plan(c, pid):
    c.execute("""DELETE FROM port_vlans_plan WHERE interface_id IN (SELECT i.id FROM interfaces i JOIN devices d ON d.id=i.device_id WHERE d.profile_id=?)""", (pid,))
    st = _settings(c, pid)
    st.pop("vlan_plan", None)
    _save_settings(c, pid, st)


def plan_discard(c, pid):
    """Plan verwerfen; VLANs, die es nur im Plan gab, fallen weg – und mit ihnen ihre Subnetze, in denen noch kein Gerät liegt
    (die gab es ebenfalls nur für die Planung; belegte Subnetze bleiben ohne VLAN erhalten)."""
    from . import ipam
    _drop_plan(c, pid)
    empty = [s["id"] for s in ipam.list_subnets(c, pid) if s["vlan_planned"] and not s["used"]]
    if empty:
        c.execute(f"DELETE FROM subnets WHERE profile_id=? AND id IN ({','.join('?' * len(empty))})", (pid, *empty))
    c.execute("DELETE FROM vlans WHERE profile_id=? AND planned=1", (pid,))


def adopt_port(c, pid, iid):
    """Einen Port als umgesetzt markieren: Plan -> produktiv (nur Geräte ohne SNMP-VLANs)."""
    r = c.execute("SELECT i.device_id FROM interfaces i JOIN devices d ON d.id=i.device_id WHERE i.id=? AND d.profile_id=?", (iid, pid)).fetchone()
    if not r:
        raise VlanError("Port nicht gefunden")
    if r["device_id"] in snmp_devices(c, pid):
        raise VlanError("Dieser Switch meldet seine VLANs selbst – der Port gilt als umgesetzt, sobald der Switch den neuen Stand meldet")
    _copy_port(c, iid)


def _copy_port(c, iid):
    planned = [x for x in c.execute("SELECT pv.vlan_id FROM port_vlans_plan pv JOIN vlans v ON v.id=pv.vlan_id WHERE pv.interface_id=? AND v.planned=1", (iid,))]
    for x in planned:  # ein geplantes VLAN, das jetzt auf einem Port produktiv ist, gibt es
        c.execute("UPDATE vlans SET planned=0 WHERE id=?", (x["vlan_id"],))
    c.execute("DELETE FROM port_vlans WHERE interface_id=?", (iid,))
    c.execute("INSERT INTO port_vlans(interface_id, vlan_id, tagged, source) SELECT interface_id, vlan_id, tagged, 'manual' FROM port_vlans_plan WHERE interface_id=?", (iid,))


# ------------------------------------------------------------ VMs und Container (Proxmox) im Plan
def _guest_rows(c, pid):
    """Bestätigte Proxmox-Gäste mit Host -> [dict(id, name, host, data)]"""
    return c.execute("""SELECT gd.id, gd.name, gd.type, gd.data, bi.device_id AS host FROM links l JOIN interfaces ai ON ai.id=l.a_if
                        JOIN interfaces bi ON bi.id=l.b_if JOIN devices gd ON gd.id=ai.device_id
                        WHERE l.profile_id=? AND l.medium='virtual' AND gd.status='confirmed' ORDER BY gd.name COLLATE NOCASE""", (pid,)).fetchall()


def _tag(px):
    tag = str((px or {}).get("tag") or "").strip()
    return int(tag) if tag.isdigit() else None


def _vids(px):
    """VLANs eines Gasts aus allen Netzwerkkarten: sortierte Liste, None = Karte ohne Tag (VLAN des Host-Ports)."""
    nets = (px or {}).get("nets") or [dict(tag=(px or {}).get("tag"))]
    return _norm({_tag(n) for n in nets})


def _norm(vs):
    vs = set(vs)
    return ([None] if None in vs else []) + sorted(int(v) for v in vs if v is not None)


def plan_guests(c, pid):
    """Geplante VLANs der Gäste: {device_id: [vid oder None, …]}; nur Abweichungen vom Ist-Stand (ältere Pläne: ein Wert)."""
    return {int(k): _norm(v if isinstance(v, list) else [v]) for k, v in ((plan_info(c, pid) or {}).get("guests") or {}).items()}


def set_guest_plan(c, pid, guest_ids, vids):
    """Geplante VLANs für VMs/Container setzen: vids = Liste aus VLAN-IDs und/oder None („ohne Tag“) – je VLAN eine
    Netzwerkkarte. Gleich dem Ist-Stand = kein Eintrag."""
    st = _settings(c, pid)
    plan = st.get("vlan_plan")
    if not plan:
        raise VlanError("Es gibt noch keinen Plan")
    vids = _norm(None if v in (None, "", 0) else int(v) for v in (vids if isinstance(vids, list) else [vids]))
    if not vids:
        raise VlanError("Mindestens ein VLAN wählen (oder „ohne Tag“)")
    if len(vids) > 16:
        raise VlanError("Höchstens 16 VLANs je VM bzw. Container")
    for vid in vids:
        if vid is not None and not c.execute("SELECT 1 FROM vlans WHERE profile_id=? AND vid=?", (pid, vid)).fetchone():
            raise VlanError("Dieses VLAN gibt es nicht – zuerst anlegen (auch als geplantes VLAN möglich)")
    cur = {r["id"]: _vids(json.loads(r["data"] or "{}").get("proxmox")) for r in _guest_rows(c, pid) if json.loads(r["data"] or "{}").get("proxmox")}
    ids = [int(x) for x in guest_ids or []]
    if not ids or any(i not in cur for i in ids):
        raise VlanError("Keine VM bzw. kein Container aus Proxmox gewählt")
    g = {str(k): v for k, v in (plan.get("guests") or {}).items()}
    for i in ids:
        if vids == cur[i]:
            g.pop(str(i), None)
        else:
            g[str(i)] = vids
    plan["guests"] = g
    _save_settings(c, pid, st)
    return len(ids)


def guest_diff(st):
    """Gäste, deren geplantes Tag vom Ist-Stand (laut Proxmox) abweicht."""
    out = []
    for s in st["switches"]:
        for g in s.get("guests") or []:
            if g.get("changed"):
                out.append(dict(device_id=g["id"], name=g["name"], kind=g["kind"], vmid=g["vmid"], host_id=s["id"], host=s["name"],
                                prod_vid=g["vid"], plan_vid=g["plan_vid"], prod_vids=g["vids"], plan_vids=g["plan_vids"]))
    return out


def plan_finish(c, pid):
    """Plan abschließen: bei Geräten ohne SNMP-VLANs wird der Plan produktiv, geplante VLANs werden normale VLANs.
    -> Anzahl offener Ports an Geräten mit Integration und offener VM/Container-Wechsel (in Proxmox noch nicht umgestellt)."""
    snmp = snmp_devices(c, pid)
    open_snmp = len(guest_diff(state(c, pid)))
    for d in diff(c, pid):
        if d["device_id"] in snmp:
            open_snmp += 1
        else:
            _copy_port(c, d["interface_id"])
    c.execute("UPDATE vlans SET planned=0 WHERE profile_id=? AND planned=1", (pid,))
    _drop_plan(c, pid)
    return open_snmp


# ------------------------------------------------------------ Lesen
def _members(c, pid, tbl):
    out = {}
    for r in c.execute(f"""SELECT pv.interface_id, pv.vlan_id, pv.tagged FROM {tbl} pv JOIN interfaces i ON i.id=pv.interface_id
                           JOIN devices d ON d.id=i.device_id WHERE d.profile_id=?""", (pid,)):
        m = out.setdefault(r["interface_id"], dict(u=None, t=[]))
        if r["tagged"]:
            m["t"].append(r["vlan_id"])
        else:
            m["u"] = r["vlan_id"]
    for m in out.values():
        m["t"].sort()
    return out


def _same(a, b):
    a, b = a or dict(u=None, t=[]), b or dict(u=None, t=[])
    return a["u"] == b["u"] and sorted(a["t"]) == sorted(b["t"])


def diff(c, pid):
    if not plan_info(c, pid):
        return []
    prod, plan = _members(c, pid, "port_vlans"), _members(c, pid, "port_vlans_plan")
    out = []
    for r in c.execute("""SELECT i.id, i.device_id, i.port_no, i.name, d.name AS dname FROM interfaces i JOIN devices d ON d.id=i.device_id
                          WHERE d.profile_id=? AND i.role='port' ORDER BY d.name COLLATE NOCASE, i.port_no""", (pid,)):
        if not _same(prod.get(r["id"]), plan.get(r["id"])):
            out.append(dict(interface_id=r["id"], device_id=r["device_id"], device=r["dname"], port_no=r["port_no"], port=r["name"] or str(r["port_no"]),
                            prod=prod.get(r["id"]) or dict(u=None, t=[]), plan=plan.get(r["id"]) or dict(u=None, t=[])))
    return out


def _peers_all(c, pid):
    """interface_id (Port) -> [{id, name, type}] der angeschlossenen Geräte."""
    out = {}
    for r in c.execute("""SELECT l.a_if, l.b_if, ai.device_id AS ad, bi.device_id AS bd, ai.role AS ar, bi.role AS br
                          FROM links l JOIN interfaces ai ON ai.id=l.a_if JOIN interfaces bi ON bi.id=l.b_if WHERE l.profile_id=?""", (pid,)):
        if r["br"] == "port":
            out.setdefault(r["b_if"], []).append(r["ad"])
        if r["ar"] == "port":
            out.setdefault(r["a_if"], []).append(r["bd"])
    return out


def _runs(c, pid):
    """Kabelwege je Switch-Port: {(Gerät, Port-Nr.): [{label: "Dose Büro · 2" / "Patchfeld A · 5", device_id}]}.
    Dosen stehen vor Patchfeldern – sie sagen, wo im Haus der Port ankommt."""
    names = {r["id"]: (r["name"], r["kind"], r["ports"]) for r in c.execute("SELECT id, name, kind, ports FROM patch_panels WHERE profile_id=?", (pid,))}

    def lab(pid_, port):
        n = names.get(pid_)
        if not n:
            return ""
        return n[0] + (f" · {port}" if port and (n[2] or 0) > 1 else "")
    out = {}
    for r in c.execute("SELECT * FROM cable_runs WHERE profile_id=? AND switch_id IS NOT NULL AND switch_port IS NOT NULL", (pid,)):
        label = lab(r["outlet_id"], r["outlet_port"]) or lab(r["panel_id"], r["panel_port"])
        out.setdefault((r["switch_id"], r["switch_port"]), []).append(dict(label=label, device_id=r["device_id"]))
    return out


def state(c, pid):
    plan = plan_info(c, pid)
    subs = {}
    for s in c.execute("SELECT vlan_id, cidr FROM subnets WHERE profile_id=? AND vlan_id IS NOT NULL", (pid,)):
        subs.setdefault(s["vlan_id"], []).append(s["cidr"])
    vlans = [dict(id=r["id"], vid=r["vid"], name=r["name"], description=r["description"], color=color_of(r), planned=bool(r["planned"]),
                  subnets=subs.get(r["id"], [])) for r in c.execute("SELECT * FROM vlans WHERE profile_id=? ORDER BY vid", (pid,))]
    if not plan:
        vlans = [v for v in vlans if not v["planned"]]
    devs = {r["id"]: dict(r) for r in c.execute("SELECT id, name, type, status FROM devices WHERE profile_id=?", (pid,))}
    prod, planm = _members(c, pid, "port_vlans"), (_members(c, pid, "port_vlans_plan") if plan else {})
    peers = _peers_all(c, pid)
    runs = _runs(c, pid)
    snmp = snmp_devices(c, pid)
    switches = []
    for d in c.execute(f"""SELECT d.id, d.name, d.type FROM devices d WHERE d.profile_id=? AND d.status='confirmed'
                          AND EXISTS(SELECT 1 FROM interfaces i WHERE i.device_id=d.id AND i.role='port')
                          ORDER BY CASE d.type WHEN 'router' THEN 0 WHEN 'firewall' THEN 0 WHEN 'switch' THEN 1 ELSE 2 END, d.name COLLATE NOCASE""", (pid,)):
        ports = []
        for p in c.execute("SELECT id, port_no, name FROM interfaces WHERE device_id=? AND role='port' ORDER BY port_no", (d["id"],)):
            pr = [dict(id=x, name=devs[x]["name"], type=devs[x]["type"]) for x in peers.get(p["id"], []) if x in devs and x != d["id"]]
            wires = runs.get((d["id"], p["port_no"]), [])
            for w in wires:  # Gerät laut Kabelweg, aber (noch) ohne Verbindung im Netz
                if w["device_id"] in devs and w["device_id"] != d["id"] and not any(x["id"] == w["device_id"] for x in pr):
                    pr.append(dict(id=w["device_id"], name=devs[w["device_id"]]["name"], type=devs[w["device_id"]]["type"], via="cabling"))
            ports.append(dict(id=p["id"], no=p["port_no"], name=p["name"] or str(p["port_no"]), peers=pr,
                              outlets=[w["label"] for w in wires if w["label"]],
                              prod=prod.get(p["id"]) or dict(u=None, t=[]), plan=(planm.get(p["id"]) or dict(u=None, t=[])) if plan else None))
        switches.append(dict(id=d["id"], name=d["name"], type=d["type"], snmp=d["id"] in snmp, source=SOURCES.get(snmp.get(d["id"]), ""),
                             ports=ports, infra=d["type"] in VLAN_TYPES))
    # VMs und Container (Proxmox): VLAN-Tag aus der Netzwerkkarte des Gasts, angezeigt beim Host; im Plan das geplante Tag
    by_vid = {v["vid"]: v["id"] for v in vlans}
    gplan = plan_guests(c, pid) if plan else {}
    guests = {}
    for r in _guest_rows(c, pid):
        px = json.loads(r["data"] or "{}").get("proxmox")
        if not px:
            continue
        vids = _vids(px)
        pvids = gplan.get(r["id"], vids)
        first = lambda vs: next((v for v in vs if v is not None), None)  # noqa: E731
        guests.setdefault(r["host"], []).append(dict(
            id=r["id"], name=r["name"], kind=px.get("kind") or "", vmid=px.get("vmid"), bridge=px.get("bridge") or "", nics=len(px.get("nets") or [1]),
            vids=vids, vlan_ids=[by_vid[v] for v in vids if v in by_vid], plan_vids=pvids, plan_vlan_ids=[by_vid[v] for v in pvids if v in by_vid],
            vid=first(vids), vlan_id=by_vid.get(first(vids)), plan_vid=first(pvids), plan_vlan_id=by_vid.get(first(pvids)),
            changed=bool(plan) and pvids != vids))
    have = {s["id"] for s in switches}
    for hid in guests:
        if hid not in have and hid in devs and devs[hid]["status"] == "confirmed":
            switches.append(dict(id=hid, name=devs[hid]["name"], type=devs[hid]["type"], snmp=False, source="", ports=[], infra=devs[hid]["type"] in VLAN_TYPES))
    for s in switches:
        s["guests"] = guests.get(s["id"], [])
    out = dict(vlans=vlans, switches=switches, plan=plan, diff=diff(c, pid) if plan else [])
    out["guest_diff"] = guest_diff(out) if plan else []
    out["warnings"] = dict(prod=checks(c, pid, out, "prod"), plan=checks(c, pid, out, "plan") if plan else [])
    out["steps"] = rollout(c, pid, out) if plan else []
    return out


def _w(level, code, de, en, **kw):
    """Hinweis in beiden Sprachen (text = Deutsch, text_en = Englisch)."""
    return dict(level=level, code=code, text=de, text_en=en, **kw)


def _ips_by_device(c, pid):
    ips = {}
    for r in c.execute("SELECT device_id, address, kind FROM ip_addresses WHERE profile_id=? AND device_id IS NOT NULL", (pid,)):
        try:
            ips.setdefault(r["device_id"], []).append((ipaddress.ip_address(r["address"]), r["kind"]))
        except ValueError:
            pass
    return ips


def _m(p, key):
    return p[key] or dict(u=None, t=[])


def _carried(m):
    return set(([m["u"]] if m["u"] else []) + list(m["t"]))


def checks(c, pid, st, mode):
    """Hinweise: Adresse passt nicht zum Netz des VLANs, Uplink führt ein VLAN nicht weiter, Port zum Hypervisor ohne die VLANs
    seiner Gäste, Netzwerkgerät wäre über seine Verbindung nicht mehr erreichbar, VLAN ohne Subnetz."""
    key = "prod" if mode == "prod" else "plan"
    vl = {v["id"]: v for v in st["vlans"]}
    nets = {v["id"]: [ipaddress.ip_network(s, strict=False) for s in v["subnets"]] for v in st["vlans"]}
    ips = _ips_by_device(c, pid)
    sw_by_id = {s["id"]: s for s in st["switches"] if s.get("infra", True)}  # Netzwerkgeräte (für Uplink-Prüfung)
    used = set()
    out = []
    lab = lambda v: f"VLAN {vl[v]['vid']}" + (f" ({vl[v]['name']})" if vl[v]["name"] else "")  # noqa: E731
    labs = lambda vs: ", ".join(lab(v) for v in vs if v in vl)  # noqa: E731
    for s in st["switches"]:
        for p in s["ports"]:
            m = _m(p, key)
            used.update(_carried(m))
            where = f"{s['name']} · Port {p['name']}"
            # 1) Endgerät: Adresse passt nicht zum Netz des untagged VLANs
            if m["u"] in nets and nets[m["u"]] and len(p["peers"]) == 1 and p["peers"][0]["id"] not in sw_by_id:
                peer = p["peers"][0]
                addrs = [a for a in ips.get(peer["id"], []) if a[0].version == 4]
                if addrs and not any(a[0] in n for a in addrs for n in nets[m["u"]]):
                    static = any(k == "static" for _, k in addrs)
                    nn = ", ".join(str(n) for n in nets[m["u"]])
                    out.append(_w("warn" if static else "info", "ip_static" if static else "ip_dhcp",
                                  f"{where} → {peer['name']}: Adresse {addrs[0][0]} liegt nicht im Netz von {lab(m['u'])} ({nn})"
                                  + (" – statische Adresse anpassen" if static else " – bekommt per DHCP eine neue Adresse"),
                                  f"{where} → {peer['name']}: address {addrs[0][0]} is not in the network of {lab(m['u'])} ({nn})"
                                  + (" – change the static address" if static else " – gets a new address via DHCP"),
                                  device_id=s["id"], interface_id=p["id"]))
            # 2) Verbindung zu einem anderen Switch/Router/AP mit VLAN-Daten: alle dort genutzten VLANs müssen hier ankommen
            for peer in p["peers"]:
                other = sw_by_id.get(peer["id"])
                if not other:
                    continue
                back = {q["id"] for q in other["ports"] if any(x["id"] == s["id"] for x in q["peers"])}
                need = set()
                for q in other["ports"]:
                    if q["id"] not in back:
                        need.update(_carried(_m(q, key)))
                have = _carried(m)
                miss = sorted(need - have, key=lambda v: vl[v]["vid"] if v in vl else 0)
                if miss and have:  # nur wenn der Port überhaupt VLANs hat (sonst unbekannt)
                    out.append(_w("warn", "trunk",
                                  f"{where} → {other['name']}: führt {labs(miss)} nicht weiter, obwohl es auf {other['name']} genutzt wird (als tagged eintragen)",
                                  f"{where} → {other['name']}: does not carry {labs(miss)}, although it is used on {other['name']} (add as tagged)",
                                  device_id=s["id"], interface_id=p["id"]))
    # 3) Switch-Port zu einem Hypervisor: muss die VLANs seiner VMs/Container führen (tagged)
    guests_of = {s["id"]: s.get("guests") or [] for s in st["switches"]}
    gk = "plan_vlan_ids" if key == "plan" else "vlan_ids"
    for s in st["switches"]:
        for p in s["ports"]:
            have = _carried(_m(p, key))
            for peer in p["peers"]:
                need = {v for g in guests_of.get(peer["id"], []) for v in g.get(gk) or []}
                miss = sorted(need - have, key=lambda v: vl[v]["vid"] if v in vl else 0)
                if miss and have:
                    names = ", ".join(g["name"] for g in guests_of[peer["id"]] if set(g.get(gk) or []) & set(miss))[:120]
                    out.append(_w("warn", "guest_vlan",
                                  f"{s['name']} · Port {p['name']} → {peer['name']}: führt {labs(miss)} nicht, das VMs/Container nutzen ({names}) – als tagged eintragen",
                                  f"{s['name']} · Port {p['name']} → {peer['name']}: does not carry {labs(miss)}, used by VMs/containers ({names}) – add as tagged",
                                  device_id=s["id"], interface_id=p["id"]))
    seen_vid = set()
    vk = "plan_vids" if key == "plan" else "vids"
    known = {v["vid"] for v in st["vlans"]}
    for gl in guests_of.values():
        for g in gl:
            for gv in g.get(vk) or []:
                if gv and gv not in known and gv not in seen_vid:
                    seen_vid.add(gv)
                    out.append(_w("info", "guest_unknown_vlan", f"VLAN {gv} wird von {g['name']} (Proxmox) genutzt, ist in díktyo aber noch nicht angelegt",
                                  f"VLAN {gv} is used by {g['name']} (Proxmox) but not created in díktyo yet"))
    # 4) Netzwerkgerät mit fester Adresse: das VLAN seines Netzes muss über seine Verbindung nach oben ankommen
    if key == "plan":
        out += _mgmt_checks(c, pid, st, vl, nets, ips, lab)
    for v in st["vlans"]:
        if v["id"] in used and not v["subnets"] and v["vid"] != 1:
            out.append(_w("info", "no_subnet", f"{lab(v['id'])} hat noch kein Subnetz (IPAM) – für die Adressprüfung eines anlegen",
                          f"{lab(v['id'])} has no subnet yet (IPAM) – add one so addresses can be checked"))
    return out


def _uplink_ports(c, did):
    """Verbindung eines Geräts nach oben: (Gerät darüber, Port-ID dort, eigener Port-ID) oder None."""
    r = c.execute("""SELECT bi.device_id AS parent, bi.id AS b_if, bi.role AS br, ai.id AS a_if, ai.role AS ar FROM links l
                     JOIN interfaces ai ON ai.id=l.a_if JOIN interfaces bi ON bi.id=l.b_if WHERE ai.device_id=? AND l.uplink=1""", (did,)).fetchone()
    if not r:
        return None
    return r["parent"], (r["b_if"] if r["br"] == "port" else None), (r["a_if"] if r["ar"] == "port" else None)


def _mgmt_checks(c, pid, st, vl, nets, ips, lab):
    """Ein Switch, Access Point oder Router ist über seine Adresse erreichbar. Liegt die im Netz von VLAN X, muss X im Plan auf
    beiden Ports seiner Verbindung (am Gerät darüber und am Gerät selbst) ankommen – sonst sperrt man sich aus."""
    port = {p["id"]: (s, p) for s in st["switches"] for p in s["ports"]}
    out = []
    for s in st["switches"]:
        if not s.get("infra") or s["type"] in ("hypervisor", "server", "nas"):
            continue
        addrs = [a for a, _ in ips.get(s["id"], []) if a.version == 4]
        mv = next((vid for vid, ns in nets.items() for a in addrs for n in ns if a in n), None)
        up = _uplink_ports(c, s["id"])
        if not mv or not up:
            continue
        for iid in (up[1], up[2]):
            if iid not in port:
                continue
            sw, p = port[iid]
            plan, prod = _m(p, "plan"), _m(p, "prod")
            if not (_carried(plan) or _carried(prod)):
                continue  # keine VLAN-Daten an diesem Port
            if mv in _carried(prod) and mv not in _carried(plan):
                out.append(_w("warn", "mgmt_lost",
                              f"{sw['name']} · Port {p['name']}: Verbindung zu {s['name']} ({addrs[0]}) führt im Plan {lab(mv)} nicht mehr – "
                              f"{s['name']} wäre danach nicht mehr erreichbar. Erst seine Adresse umstellen oder {lab(mv)} tagged mitführen.",
                              f"{sw['name']} · port {p['name']}: the link to {s['name']} ({addrs[0]}) no longer carries {lab(mv)} in the plan – "
                              f"{s['name']} would be unreachable afterwards. Change its address first or keep {lab(mv)} tagged.",
                              device_id=sw["id"], interface_id=p["id"]))
    return out


# ------------------------------------------------------------ Reihenfolge der Umstellung (nicht aussperren)
def _depth(c, did):
    n, seen, x = 0, set(), did
    while x and x not in seen:
        seen.add(x)
        x = c.execute("""SELECT bi.device_id FROM links l JOIN interfaces ai ON ai.id=l.a_if JOIN interfaces bi ON bi.id=l.b_if
                         WHERE ai.device_id=? AND l.uplink=1""", (x,)).fetchone()
        x = x["device_id"] if x else None
        n += 1
    return n


def rollout(c, pid, st):
    """Umstellungsliste in sinnvoller Reihenfolge, damit man sich nicht aussperrt:
    1. Vorbereiten (Sicherung, VLANs und Netze anlegen, Notzugang) – noch kein Port ändert sich;
    2. Verbindungen zwischen Netzwerkgeräten: neue VLANs nur tagged dazunehmen (gefahrlos);
    3. Zugangsports zu Endgeräten und Dosen; VMs/Container;
    4. Verbindungen zwischen Netzwerkgeräten mit anderem untagged VLAN oder entfernten VLANs – vom entferntesten Gerät
       zu dir hin, die eigene Verbindung zuletzt;
    5. Aufräumen (nicht mehr genutzte VLANs entfernen)."""
    vl = {v["id"]: v for v in st["vlans"]}
    vid = lambda i: vl[i]["vid"] if i in vl else "?"  # noqa: E731
    infra = {s["id"] for s in st["switches"] if s.get("infra")} | {s["id"] for s in st["switches"] if s.get("guests")}
    port = {p["id"]: (s, p) for s in st["switches"] for p in s["ports"]}
    mgmt = {w.get("interface_id") for w in st["warnings"]["plan"] if w["code"] == "mgmt_lost"}
    own = _own_device(c, pid)
    own_path = set()
    x, seen = own, set()
    while x and x not in seen:  # Ports auf dem Weg von díktyo nach oben: zuletzt umstellen
        seen.add(x)
        up = _uplink_ports(c, x)
        if not up:
            break
        own_path |= {i for i in up[1:] if i}
        x = up[0]
    fmt = lambda m: f"U {vid(m['u']) if m['u'] else '–'}" + (f" · T {','.join(str(vid(t)) for t in m['t'])}" if m["t"] else "")  # noqa: E731
    trunk_add, access, trunk_change = [], [], []
    for d in st["diff"]:
        s, p = port.get(d["interface_id"], (None, None))
        if not p:
            continue
        a, b = d["prod"], d["plan"]
        to_infra = any(x["id"] in infra for x in p["peers"])
        item = dict(interface_id=d["interface_id"], device=d["device"], port=d["port"], change=f"{fmt(a)} → {fmt(b)}",
                    peers=", ".join(x["name"] for x in p["peers"]), outlets=", ".join(p.get("outlets") or []),
                    risk=d["interface_id"] in mgmt or d["interface_id"] in own_path, depth=_depth(c, s["id"]))
        only_add = a["u"] == b["u"] and set(a["t"]) <= set(b["t"])
        (trunk_add if to_infra and only_add else trunk_change if to_infra else access).append(item)
    for lst in (trunk_add, access):
        lst.sort(key=lambda x: (x["risk"], -x["depth"], x["device"], x["port"]))
    trunk_change.sort(key=lambda x: (x["risk"], -x["depth"], x["device"], x["port"]))  # weit weg zuerst, eigener Weg zuletzt
    new_vlans = sorted({vid(i) for s in st["switches"] for p in s["ports"] for i in _carried(_m(p, "plan")) if i in vl and vl[i]["planned"]}
                       | {v["vid"] for v in st["vlans"] if v["planned"]})
    gone = sorted({vid(i) for s in st["switches"] for p in s["ports"] for i in _carried(p["prod"])}
                  - {vid(i) for s in st["switches"] for p in s["ports"] for i in _carried(_m(p, "plan"))})
    S = lambda de, en, **kw: dict(text=de, text_en=en, **kw)  # noqa: E731
    prep = [S("Konfiguration aller Switches, Router und Access Points sichern (díktyo: Konfigurations-Backups).",
              "Back up the configuration of all switches, routers and access points (díktyo: configuration backups)."),
            S("Notzugang sichern: einen Port am Kern-Switch frei lassen, der im bisherigen Verwaltungs-VLAN bleibt, und die "
              "Verwaltungsadressen aller Netzwerkgeräte notieren. Wo möglich, mit Zeitlimit speichern (Rollback).",
              "Secure emergency access: keep one port on the core switch in the current management VLAN and note the management "
              "addresses of all network devices. Where possible, save with a timed rollback.")]
    if new_vlans:
        prep.append(S(f"Neue VLANs zuerst überall anlegen, ohne Ports umzustellen: {', '.join(map(str, new_vlans))} – am Router/an der "
                      f"Firewall mit Netz, Gateway, DHCP und Firewall-Regeln, auf jedem Switch und Access Point als VLAN.",
                      f"Create the new VLANs everywhere first, without moving ports: {', '.join(map(str, new_vlans))} – on the router/firewall "
                      f"with network, gateway, DHCP and firewall rules, on every switch and access point as a VLAN."))
    steps = [dict(key="prep", title="Vorbereiten – noch ändert sich kein Port", title_en="Prepare – no port changes yet", items=prep)]
    if trunk_add:
        steps.append(dict(key="trunk_add", title="Verbindungen zwischen Netzwerkgeräten: neue VLANs tagged dazunehmen (gefahrlos)",
                          title_en="Links between network devices: add the new VLANs as tagged (safe)", items=trunk_add))
    if access:
        steps.append(dict(key="access", title="Ports zu Endgeräten und Dosen umstellen – den Port, an dem du selbst hängst, zuletzt",
                          title_en="Move ports to end devices and outlets – the port you are connected to last", items=access))
    if st.get("guest_diff"):
        tg = lambda vs: ", ".join(f"Tag {v}" if v else "ohne Tag" for v in vs)  # noqa: E731
        tg_en = lambda vs: ", ".join(f"tag {v}" if v else "no tag" for v in vs)  # noqa: E731
        steps.append(dict(key="guests", title="VMs und Container in Proxmox umstellen (je VLAN eine Netzwerkkarte)",
                          title_en="Change VMs and containers in Proxmox (one network card per VLAN)",
                          items=[S(f"{g['name']} ({g['host']}): {tg(g['prod_vids'])} → {tg(g['plan_vids'])}",
                                   f"{g['name']} ({g['host']}): {tg_en(g['prod_vids'])} → {tg_en(g['plan_vids'])}") for g in st["guest_diff"]]))
    if trunk_change:
        steps.append(dict(key="trunk_change", title="Verbindungen zwischen Netzwerkgeräten mit neuem untagged VLAN oder entfernten VLANs – "
                                                    "vom entferntesten Gerät zu dir hin, immer beide Enden nacheinander",
                          title_en="Links between network devices with a new untagged VLAN or removed VLANs – from the farthest device "
                                   "towards you, always both ends one after the other", items=trunk_change))
    if gone:
        steps.append(dict(key="cleanup", title="Aufräumen", title_en="Clean up",
                          items=[S(f"Nicht mehr genutzte VLANs von Switches und Router entfernen: {', '.join(map(str, gone))}.",
                                   f"Remove VLANs no longer used from switches and router: {', '.join(map(str, gone))}.")]))
    return steps


def _own_device(c, pid):
    """Gerät, auf dem díktyo läuft (über eigene Adressen), oder None."""
    try:
        from .scan import netinfo
        own = {i["ip"] for i in netinfo.interfaces()}
    except Exception:  # noqa: BLE001
        return None
    for r in c.execute("SELECT device_id, address FROM ip_addresses WHERE profile_id=? AND device_id IS NOT NULL", (pid,)):
        if r["address"] in own:
            return r["device_id"]
    return None


# ------------------------------------------------------------ Prompt zum Prüfen durch eine KI
def prompt(c, pid, lang="de"):
    """Text zum Einfügen in eine KI (Claude, ChatGPT …): Ist und Plan aller Ports, VLANs mit Netzen, VMs/Container,
    Hinweise und Reihenfolge, dazu die Bitte um Prüfung. díktyo schickt ihn nirgendwohin."""
    st = state(c, pid)
    en = lang == "en"
    vl = {v["id"]: v for v in st["vlans"]}
    fmt = lambda m: (f"U {vl[m['u']]['vid']}" if m and m.get("u") in vl else "U -") + (  # noqa: E731
        f" T {','.join(str(vl[t]['vid']) for t in m['t'] if t in vl)}" if m and m.get("t") else "")
    L = []
    if en:
        L += ["You are a network engineer. Please review this VLAN migration plan for a home/small-office network.",
              "Check in particular: (1) Could I lock myself out (management access to switches, router, access points) during or after the change? "
              "Suggest a safe order. (2) Do all trunks/uplinks carry every VLAN needed behind them? (3) Do untagged VLANs, subnets and static "
              "addresses fit together? (4) Are IoT, cameras and guests sensibly separated – which firewall rules between the VLANs do I need "
              "(e.g. Home Assistant must still reach IoT devices)? (5) Anything missing (DHCP, DNS, mDNS/multicast across VLANs)?",
              "Answer with a list of problems (most important first) and a step-by-step rollout plan.", ""]
    else:
        L += ["Du bist Netzwerk-Ingenieur. Bitte prüfe diesen VLAN-Umstellungsplan für ein Heim- bzw. Kleinbüronetz.",
              "Prüfe besonders: (1) Kann ich mich während oder nach der Umstellung aussperren (Verwaltungszugang zu Switches, Router, "
              "Access Points)? Schlage eine sichere Reihenfolge vor. (2) Führen alle Trunks/Uplinks jedes VLAN, das dahinter gebraucht wird? "
              "(3) Passen untagged VLANs, Subnetze und feste Adressen zusammen? (4) Sind IoT, Kameras und Gäste sinnvoll getrennt – welche "
              "Firewall-Regeln zwischen den VLANs brauche ich (z. B. Home Assistant muss IoT-Geräte weiter erreichen)? (5) Fehlt etwas "
              "(DHCP, DNS, mDNS/Multicast über VLAN-Grenzen)?",
              "Antworte mit einer Liste der Probleme (wichtigste zuerst) und einem Schritt-für-Schritt-Ablauf.", ""]
    if st["plan"] and st["plan"].get("note"):
        L += [("Goal of the plan: " if en else "Ziel des Plans: ") + st["plan"]["note"], ""]
    L.append("## VLANs")
    for v in st["vlans"]:
        L.append(f"- {v['vid']} {v['name'] or ''}".rstrip() + (f" – {', '.join(v['subnets'])}" if v["subnets"] else "")
                 + ((" (planned)" if en else " (geplant)") if v["planned"] else "") + (f" – {v['description']}" if v["description"] else ""))
    ips = _ips_by_device(c, pid)
    L += ["", "## " + ("Devices and ports (current → plan; U = untagged, T = tagged)" if en else "Geräte und Ports (Ist → Plan; U = untagged, T = tagged)")]
    for s in st["switches"]:
        rows = [p for p in s["ports"] if p["peers"] or p.get("outlets") or _carried(p["prod"]) or (p["plan"] and _carried(p["plan"]))]
        if not rows and not s.get("guests"):
            continue
        addr = ", ".join(str(a) for a, _ in ips.get(s["id"], []))
        L.append(f"### {s['name']} ({s['type']}{', ' + addr if addr else ''})" + (f" – {'VLANs read via' if en else 'VLANs gelesen per'} {s['source']}" if s["source"] else ""))
        for p in rows:
            peer = ", ".join(x["name"] + (f" [{', '.join(str(a) for a, _ in ips.get(x['id'], []))}]" if ips.get(x["id"]) else "") for x in p["peers"])
            out = f" ({'outlet' if en else 'Dose'}: {', '.join(p['outlets'])})" if p.get("outlets") else ""
            plan = f" → {fmt(p['plan'])}" if p["plan"] is not None and not _same(p["prod"], p["plan"]) else ""
            L.append(f"- Port {p['name']}: {fmt(p['prod'])}{plan}{' – ' + peer if peer else ''}{out}")
        for g in s.get("guests") or []:
            tg = lambda vs: ",".join(str(v) if v else ("untagged" if en else "ohne Tag") for v in vs)  # noqa: E731
            ch = f" → {tg(g['plan_vids'])}" if g.get("changed") else ""
            L.append(f"- {'VM' if g['kind'] != 'lxc' else 'CT'} {g['name']}: {'VLAN tags' if en else 'VLAN-Tags'} {tg(g['vids'])}{ch}")
    w = st["warnings"]["plan"] if st["plan"] else st["warnings"]["prod"]
    if w:
        L += ["", "## " + ("Notes from díktyo" if en else "Hinweise von díktyo")] + [f"- {x['text_en'] if en else x['text']}" for x in w]
    if st["steps"]:
        L += ["", "## " + ("Order suggested by díktyo" if en else "Von díktyo vorgeschlagene Reihenfolge")]
        for i, sp in enumerate(st["steps"], 1):
            L.append(f"{i}. {sp['title_en'] if en else sp['title']}")
            for it in sp["items"]:
                L.append("   - " + (it.get("text_en") if en else it.get("text")) if it.get("text") else
                         f"   - {it['device']} Port {it['port']}: {it['change']}" + (f" ({it['peers']})" if it["peers"] else ""))
    return "\n".join(L)


def pdf_tables(c, pid, lang="de"):
    """-> (Ports je Gerät [(Gerät, [Zeilen])], Umstellungsliste [Zeilen])"""
    st = state(c, pid)
    vl = {v["id"]: v for v in st["vlans"]}
    fmt = lambda m: (str(vl[m["u"]]["vid"]) if m and m["u"] in vl else "–", ", ".join(str(vl[t]["vid"]) for t in (m or {}).get("t", []) if t in vl))  # noqa: E731
    per = []
    for s in st["switches"]:
        rows = [[p["name"], ", ".join([x["name"] for x in p["peers"]] + list(p.get("outlets") or [])), *fmt(p["prod"])]
                for p in s["ports"] if p["prod"]["u"] or p["prod"]["t"]]
        if rows:
            per.append((s["name"], rows))
    chg = []
    for d in st["diff"]:
        a, b = fmt(d["prod"]), fmt(d["plan"])
        chg.append([d["device"], d["port"], f"U {a[0]}" + (f" · T {a[1]}" if a[1] else ""), f"U {b[0]}" + (f" · T {b[1]}" if b[1] else "")])
    tag = lambda v: f"Tag {v}" if v else ("no tag" if lang == "en" else "ohne Tag")  # noqa: E731
    for g in st.get("guest_diff") or []:
        what = f"{'CT' if g['kind'] == 'lxc' else 'VM'} {g['vmid'] or ''} ({g['host']})".replace("  ", " ")
        chg.append([g["name"], what, ", ".join(tag(v) for v in g["prod_vids"]), ", ".join(tag(v) for v in g["plan_vids"])])
    return per, chg
