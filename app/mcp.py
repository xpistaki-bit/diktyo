"""MCP-Server (Model Context Protocol) für KI-Assistenten – nur lesend.

Erreichbar unter POST /mcp (Streamable HTTP, zustandslos: jede Anfrage bekommt eine JSON-Antwort, kein SSE-Strom).
Anmeldung nur mit einem API-Token (Authorization: Bearer dk_…); ein Token „nur lesen“ genügt. Die Werkzeuge sehen nur,
was das Konto des Tokens sehen darf (Rollen je Profil, Profil-Beschränkung des Tokens).

Beispiel Claude Code:
    claude mcp add --transport http diktyo http://diktyo.local:8000/mcp --header "Authorization: Bearer dk_…"
"""
import ipaddress
import json

from fastapi import HTTPException

from . import msg_en
from .db import db
from .version import VERSION

PROTOCOLS = ("2025-11-25", "2025-06-18", "2025-03-26", "2024-11-05")
INSTRUCTIONS = (
    "díktyo documents a home network: devices with IPs/MACs, switch ports and cabling, subnets/VLANs, integrations "
    "(routers, switches, hypervisors), online state, changes and port forwards. Everything is organised in profiles "
    "(one per site/home) – call list_profiles first and pass profile_id to the other tools. All tools are read-only. "
    "Answer in the user's language.")

PID = {"profile_id": {"type": "integer", "description": "Profile id from list_profiles"}}
TOOLS = [
    dict(name="list_profiles", title="Profiles", description="List the profiles (sites/homes) this token can read, with id, name and role.",
         inputSchema={"type": "object", "properties": {}}),
    dict(name="network_status", title="Network status",
         description="Key figures and current problems of a profile: device counts, online/offline, devices offline right now, "
                     "integrations with errors, firmware updates, new devices in the inbox, new port forwards, line warnings, availability.",
         inputSchema={"type": "object", "properties": dict(PID), "required": ["profile_id"]}),
    dict(name="find_devices", title="Find devices",
         description="Search devices by name, IP, MAC, hostname, manufacturer, model, location or tag. Returns compact rows "
                     "(id, name, type, IPs, MAC, location, online, uplink switch port). Empty query lists all.",
         inputSchema={"type": "object", "properties": dict(PID, **{
             "query": {"type": "string", "description": "Free text (part of name, IP, MAC …)"},
             "type": {"type": "string", "description": "Device type, e.g. router, switch, ap, server, nas, camera, printer, iot"},
             "online": {"type": "boolean", "description": "Only online (true) or offline (false) devices"},
             "include_inbox": {"type": "boolean", "description": "Also list newly discovered, unconfirmed devices (default false)"},
             "limit": {"type": "integer", "description": "Max rows (default 50, max 300)"}}), "required": ["profile_id"]}),
    dict(name="get_device", title="Device details",
         description="Full details of one device: IPs, MAC, model, location, notes, uplink and connected devices, ports in use, "
                     "integrations that know it, firmware, recent events and port forwards pointing to it.",
         inputSchema={"type": "object", "properties": dict(PID, device_id={"type": "integer"}), "required": ["profile_id", "device_id"]}),
    dict(name="lookup_address", title="Look up IP/MAC/hostname",
         description="Who has this IP address, MAC address or hostname? Also tells the subnet an IP belongs to and whether it is free.",
         inputSchema={"type": "object", "properties": dict(PID, address={"type": "string"}), "required": ["profile_id", "address"]}),
    dict(name="list_subnets", title="Subnets and VLANs",
         description="Subnets with VLAN, gateway, DHCP range and usage, plus IP conflicts.",
         inputSchema={"type": "object", "properties": dict(PID), "required": ["profile_id"]}),
    dict(name="recent_changes", title="Recent changes",
         description="Change history: new devices, IP/MAC/name changes, devices going offline/online, switching actions.",
         inputSchema={"type": "object", "properties": dict(PID, **{
             "days": {"type": "integer", "description": "Look back this many days (default 7, max 90)"},
             "device_id": {"type": "integer", "description": "Only this device"},
             "limit": {"type": "integer", "description": "Max entries (default 50, max 300)"}}), "required": ["profile_id"]}),
    dict(name="port_forwards", title="Port forwards",
         description="Port forwards and UPnP mappings the routers expose to the internet, with target device, risky services and new ones.",
         inputSchema={"type": "object", "properties": dict(PID), "required": ["profile_id"]}),
    dict(name="security_check", title="Security check",
         description="Security score (0–100) with open findings (risky services reachable from the internet or in the LAN, firmware updates, "
                     "IoT/cameras not separated from PCs and NAS, guest network with LAN access, unknown devices, accounts without 2FA), "
                     "checks that could not run, findings the user acknowledged as intentional and – with ntopng – the traffic alerts of the last 24 hours by type.",
         inputSchema={"type": "object", "properties": dict(PID), "required": ["profile_id"]}),
    dict(name="availability_report", title="Availability report",
         description="Monthly availability report of a profile: availability (%), outages, downtime and response times of the "
                     "infrastructure devices (router, switches, access points, servers, NAS …) and watched devices, the list of "
                     "outages and the internet speed tests of that month. Data covers the last months (outage history is kept 90 days).",
         inputSchema={"type": "object", "properties": dict(PID, **{
             "month": {"type": "string", "description": "Month as YYYY-MM; default: current month"}}), "required": ["profile_id"]}),
]
for _t in TOOLS:
    _t["annotations"] = {"readOnlyHint": True, "openWorldHint": False}


class ToolError(Exception):
    pass


def _pid(user, args):
    try:
        pid = int(args.get("profile_id"))
    except (TypeError, ValueError):
        raise ToolError("profile_id fehlt – zuerst list_profiles aufrufen")
    tok = user.get("token") or {}
    if tok.get("profile_id") and tok["profile_id"] != pid:
        raise ToolError("Dieses API-Token gilt nur für ein anderes Profil")
    return pid


def _limit(args, default=50, top=300):
    try:
        return max(1, min(top, int(args.get("limit") or default)))
    except (TypeError, ValueError):
        return default


def _row(d):
    up = d.get("uplink") or {}
    return {k: v for k, v in dict(
        id=d["id"], name=d["name"], type=d["type"], ips=[i["address"] for i in d.get("ips") or []], mac=d.get("mac") or None,
        hostname=d.get("hostname") or None, vendor=" ".join(x for x in (d.get("manufacturer"), d.get("model")) if x) or None,
        location=d.get("location") or None, online={1: True, 0: False}.get(d.get("online")), last_seen=d.get("last_seen"),
        status=d["status"] if d.get("status") != "confirmed" else None, tags=d.get("tags") or None,
        uplink=(f"{up.get('device_name')} port {up.get('port_name')}" if up.get("port_name") else up.get("device_name")) or None,
        firmware_update=True if d.get("fw_update") else None).items() if v is not None}


def _port(x):
    live, peer = x.get("live") or {}, x.get("peer") or {}
    mbit = lambda v: round(v / 1e6, 1) if isinstance(v, (int, float)) else None  # noqa: E731
    return {k: v for k, v in dict(port=x.get("name") or x.get("port_no"), link=live.get("oper"), speed=live.get("speed") or x.get("speed") or None,
                                  device=peer.get("device_name"), poe=True if x.get("poe") else None, vlan=x.get("vlan") or None,
                                  rx_mbit=mbit(live.get("in_bps")), tx_mbit=mbit(live.get("out_bps")), macs=live.get("macs") or None).items()
            if v is not None}


def t_list_profiles(user, args):
    from .main import profile_list
    return [dict(id=p["id"], name=p["name"], role=p["role"], description=p["description"] or None) for p in profile_list(user)["profiles"]]


def t_network_status(user, args):
    from . import dashboard
    from .auth import profile_access
    pid = _pid(user, args)
    with db() as c:
        p, _ = profile_access(c, user, pid)
        d = dashboard.build(c, pid)
    k = d["counts"]
    return dict(profile=p["name"], devices=k["devices"], online=k["online"], offline=k["offline"], inbox_new_devices=k["inbox"],
                availability_infrastructure_pct=k["availability"], firmware_updates=[x.get("name") for x in d["firmware"]],
                offline_now=[x["name"] for x in d["offline"]], integrations_with_errors=[dict(name=x["name"], error=x["error"]) for x in d["broken"]],
                new_port_forwards=k["portfw_new"], quarantine_active=k["quarantine"],
                line_warnings=[f"{x.get('name')}: {x.get('en' if user.get('lang') == 'en' else 'de') or x.get('de')}" for x in d.get("line") or []],
                failed_actions=len(d.get("failed") or []), watchlist=d.get("watch"))


def t_find_devices(user, args):
    from .routes_inventory import devices
    pid = _pid(user, args)
    q = str(args.get("query") or "").strip().lower()
    typ = str(args.get("type") or "").strip().lower()
    online = args.get("online")
    out = []
    for d in devices(pid, user=user)["devices"]:
        if d["status"] == "ignored" or (d["status"] != "confirmed" and not args.get("include_inbox")):
            continue
        if typ and d["type"] != typ:
            continue
        if online is not None and d.get("online") != (1 if online else 0):
            continue
        if q:
            hay = " ".join(str(x or "") for x in (d["name"], d.get("hostname"), d.get("mac"), d.get("manufacturer"), d.get("model"),
                                                    d.get("location"), d.get("notes"), " ".join(d.get("tags") or []),
                                                    " ".join(i["address"] for i in d.get("ips") or []))).lower()
            if q not in hay and q.replace("-", ":") not in hay:
                continue
        out.append(_row(d))
    lim = _limit(args)
    return dict(total=len(out), devices=out[:lim], truncated=len(out) > lim)


def t_get_device(user, args):
    from .routes_inventory import device_get
    pid = _pid(user, args)
    try:
        did = int(args.get("device_id"))
    except (TypeError, ValueError):
        raise ToolError("device_id fehlt")
    d = device_get(pid, did, user=user)
    out = _row(d)
    out.update({k: v for k, v in dict(
        notes=d.get("notes") or None, dns=d.get("dns") or None,
        ports_in_use=f"{d.get('ports_used')}/{d.get('ports_total')}" if d.get("ports_total") else None,
        ports=[_port(x) for x in (d.get("ports") or []) if isinstance(x, dict) and (x.get("peer") or (x.get("live") or {}).get("oper") == "up")][:60] or None,
        connected=[{k: v for k, v in dict(name=c.get("name"), type=c.get("type"), via_port=c.get("port_name") or None, ip=c.get("ip") or None).items() if v}
                   for c in d.get("connected") or [] if isinstance(c, dict)] or None,
        integrations=[i.get("name") for i in d.get("integrations") or [] if isinstance(i, dict)] or None,
        firmware=d.get("firmware_info") or None, software=d.get("software") or None,
        online_history=[dict(ts=e.get("ts"), online=e.get("online")) for e in (d.get("events") or [])[:15] if isinstance(e, dict) and "online" in e] or None,
        port_forwards=[f"{f['proto']} {f['ext'] or '*'} → :{f['port'] or '*'} {f['desc']}".strip() for f in d.get("forwards") or []] or None,
    ).items() if v is not None})
    return out


def t_lookup_address(user, args):
    from .routes_inventory import devices, subnets
    pid = _pid(user, args)
    a = str(args.get("address") or "").strip()
    if not a:
        raise ToolError("address fehlt")
    al = a.lower()
    mac = al.replace("-", ":")
    hits = [_row(d) for d in devices(pid, user=user)["devices"]
            if any(i["address"] == a for i in d.get("ips") or []) or (d.get("mac") or "").lower() == mac
            or (d.get("hostname") or "").lower() in (al, al.split(".")[0]) and d.get("hostname")]
    out = dict(address=a, devices=hits)
    try:
        ip = ipaddress.ip_address(a)
    except ValueError:
        return out
    for s in subnets(pid, user=user)["subnets"]:
        try:
            if ip in ipaddress.ip_network(s["cidr"], strict=False):
                out["subnet"] = dict(cidr=s["cidr"], name=s["name"] or None, vlan=s.get("vid"), gateway=s["gateway"] or None)
                if s.get("dhcp_start") and s.get("dhcp_end"):
                    out["in_dhcp_range"] = ipaddress.ip_address(s["dhcp_start"]) <= ip <= ipaddress.ip_address(s["dhcp_end"])
                break
        except ValueError:
            continue
    out["free"] = not hits
    return out


def t_list_subnets(user, args):
    from .routes_inventory import subnets
    pid = _pid(user, args)
    r = subnets(pid, user=user)
    return dict(subnets=[{k: v for k, v in dict(cidr=s["cidr"], name=s["name"] or None, vlan=s.get("vid"), vlan_name=s.get("vlan_name") or None,
                                               gateway=s["gateway"] or None, dhcp=f"{s['dhcp_start']}–{s['dhcp_end']}" if s.get("dhcp_start") else None,
                                               used=s.get("used"), size=s.get("size"), description=s.get("description") or None).items() if v is not None}
                         for s in r["subnets"]], conflicts=r.get("conflicts") or [])


def t_recent_changes(user, args):
    from .routes_actions import history
    pid = _pid(user, args)
    try:
        days = max(1, min(90, int(args.get("days") or 7)))
    except (TypeError, ValueError):
        days = 7
    try:
        did = int(args.get("device_id") or 0)
    except (TypeError, ValueError):
        did = 0
    items = history(pid, device_id=did, days=days, kinds="", q="", user=user)["items"]
    lim = _limit(args)
    rows = [{k: v for k, v in dict(ts=x.get("ts"), what=x.get("kind"), field=x.get("field") or None, old=x.get("old") or None,
                                   new=x.get("new") or None, device=x.get("device") or None, source=x.get("source") or None).items() if v is not None}
            for x in items]
    return dict(days=days, total=len(rows), changes=rows[:lim], truncated=len(rows) > lim)


RISKY = {21: "FTP", 22: "SSH", 23: "Telnet", 25: "SMTP", 135: "RPC", 139: "NetBIOS", 445: "SMB", 1433: "MSSQL", 1883: "MQTT", 2375: "Docker",
         3306: "MySQL", 3389: "RDP", 5432: "PostgreSQL", 5900: "VNC", 6379: "Redis", 8006: "Proxmox", 8123: "Home Assistant", 9100: "Printer",
         27017: "MongoDB"}


def _risky(ext):
    out = []
    for part in str(ext or "").split(","):
        try:
            a, _, b = part.partition("-")
            lo, hi = int(a), int(b or a)
        except ValueError:
            continue
        out += [n for p, n in RISKY.items() if lo <= p <= hi]
    return sorted(set(out))


def t_port_forwards(user, args):
    from . import portforwards
    from .auth import profile_access
    pid = _pid(user, args)
    with db() as c:
        profile_access(c, user, pid)
        st = portforwards.state(c, pid)
    return dict(total=st["total"], upnp=st["upnp"], new=st["new"], sources=[dict(name=s["name"], count=s["count"]) for s in st["sources"]],
                problems=st.get("problems") or [],
                forwards=[{k: v for k, v in dict(proto=x["proto"], external_port=x["ext"] or "all", target_ip=x["ip"], target_port=x["port"] or None,
                                                 device=(x.get("device") or {}).get("name"), description=x["desc"] or None,
                                                 kind=x["kind"] or None, enabled=x["enabled"], new=x["new"] or None, note=x["note"] or None,
                                                 risky=_risky(x["ext"]) or None, source=x["source"]).items() if v is not None}
                          for x in st["items"]])


def t_security_check(user, args):
    from . import seccheck
    from .auth import profile_access
    pid = _pid(user, args)
    lang = "en" if user.get("lang") == "en" else "de"
    with db() as c:
        profile_access(c, user, pid)
        res = seccheck.evaluate(c, pid)
    return dict(score=res["score"], grade=res["grade"][lang], counts=res["counts"],
                findings=[dict(severity=f["sev"], title=f["title"][lang], details=f["text"][lang], devices=[d["name"] for d in f["devices"]][:20] or None)
                          for f in res["findings"]],
                not_checkable=[dict(check=x["name"][lang], reason=x["reason"][lang]) for x in res["checks"] if x["status"] == "skipped"],
                acknowledged=[dict(title=f["title"][lang], note=f["ack"].get("note") or None) for f in res["accepted"]],
                traffic_alerts=_ntop_alerts(pid))


def _ntop_alerts(pid):
    """Warnungen aus ntopng (24 h), je Art zusammengefasst – nur wenn eine ntopng-Integration eingerichtet ist."""
    from . import ntopalerts
    with db() as c:
        r = ntopalerts.collect(c, pid)
    if not r["sources"]:
        return None
    return dict(window="24h", total=r["total"], live_flows=r["live"], by_type=[dict(name=g["name"], level=g["level"], count=g["count"], active_now=g["live"] or None, description=g["descr"] or None,
                                                              devices=[d["name"] for d in g["devices"]][:10] or None, remotes=[x["name"] for x in g["remotes"]][:5] or None,
                                                              behind_nat=g["nat"] or None)
                                                         for g in r["groups"][:20]])


def t_availability_report(user, args):
    import re

    from . import report
    from .auth import profile_access
    pid = _pid(user, args)
    month = str(args.get("month") or "").strip()
    if month and not re.fullmatch(r"\d{4}-\d{2}", month):
        raise ToolError("month bitte als JJJJ-MM angeben")
    with db() as c:
        profile_access(c, user, pid)
        if month and month not in report.months(c, pid):
            raise ToolError("Für diesen Monat gibt es keinen Bericht")
        r = report.build(c, pid, month or None, "en" if user.get("lang") == "en" else "de")
    return dict(month=r["month"], period=dict(start=r["start"], end=r["end"], running=r["running"]), summary=r["summary"],
                devices=[{k: v for k, v in d.items() if v is not None and k != "covered_s"} for d in r["devices"]],
                outages=sorted(r["outages"], key=lambda o: -o["duration_s"])[:50],
                speed_tests={k: v for k, v in (r["speed"] or {}).items() if k != "points"} or None)


HANDLERS = {t["name"]: globals()[f"t_{t['name']}"] for t in TOOLS}


def _err_text(user, msg):
    return msg_en.en(msg) if (user.get("lang") or "de") == "en" else msg


def call_tool(user, name, args):
    """-> MCP-Ergebnis (content + isError)."""
    fn = HANDLERS.get(name)
    if not fn:
        raise KeyError(name)
    try:
        data = fn(user, args if isinstance(args, dict) else {})
    except ToolError as ex:
        return dict(content=[dict(type="text", text=_err_text(user, str(ex)))], isError=True)
    except HTTPException as ex:
        return dict(content=[dict(type="text", text=_err_text(user, str(ex.detail)))], isError=True)
    return dict(content=[dict(type="text", text=json.dumps(data, ensure_ascii=False, default=str))], isError=False)


def handle(user, msg):
    """Eine JSON-RPC-Nachricht -> Antwort (dict) oder None bei Benachrichtigungen."""
    if not isinstance(msg, dict) or msg.get("jsonrpc") != "2.0" or not isinstance(msg.get("method"), str):
        return dict(jsonrpc="2.0", id=msg.get("id") if isinstance(msg, dict) else None, error=dict(code=-32600, message="Invalid Request"))
    mid, method, params = msg.get("id"), msg["method"], msg.get("params") or {}
    if "id" not in msg:  # Benachrichtigung (notifications/initialized, notifications/cancelled …)
        return None

    def ok(result):
        return dict(jsonrpc="2.0", id=mid, result=result)
    if method == "initialize":
        want = str(params.get("protocolVersion") or "")
        return ok(dict(protocolVersion=want if want in PROTOCOLS else PROTOCOLS[1],
                       capabilities=dict(tools=dict(listChanged=False)),
                       serverInfo=dict(name="diktyo", title="díktyo", version=VERSION), instructions=INSTRUCTIONS))
    if method == "ping":
        return ok({})
    if method == "tools/list":
        return ok(dict(tools=TOOLS))
    if method == "tools/call":
        try:
            return ok(call_tool(user, params.get("name"), params.get("arguments") or {}))
        except KeyError:
            return dict(jsonrpc="2.0", id=mid, error=dict(code=-32602, message=f"Unknown tool: {params.get('name')}"))
    if method in ("resources/list", "prompts/list"):
        return ok({method.split("/")[0]: []})
    return dict(jsonrpc="2.0", id=mid, error=dict(code=-32601, message=f"Method not found: {method}"))
