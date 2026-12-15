"""Treiber VPN-Netze (Overlay): Tailscale, Headscale, ZeroTier – Teilnehmer mit VPN-Adressen, System, Version, online,
direkt oder über Relay verbunden, Ablauf des Schlüssels. Nur lesend.

Quellen:
- tailscale: Tailscale-API (api.tailscale.com, API-Zugangsschlüssel), Tailnet „-“ = das des Schlüssels; fields=all.
- headscale: Headscale-API (/api/v1/node, ältere Versionen /api/v1/machine) mit API-Schlüssel.
- tailscale_ssh: „tailscale status --json“ auf einem Rechner per SSH – zeigt aus dessen Sicht, ob ein Teilnehmer direkt
  (CurAddr) oder über ein DERP-Relay verbunden ist; geht für Tailscale und Headscale.
- zerotier: ZeroTier Central (api.zerotier.com, API-Token, Netz-ID) für die Mitglieder; optional die lokale API eines
  ZeroTier-Knotens (Port 9993, Token aus authtoken.secret, allowManagementFrom nötig) für direkt/Relay je Teilnehmer.
Ergebnis: info (kind, network, members, online), nodes=[{key, name, hostname, ips, os, version, online, last_seen,
direct, relay, endpoint, key_expiry, update, user, tags}].
"""
import datetime as dt
import json
import re
import time

import httpx

from .controller import DriverError

NAME = "VPN-Netz (Tailscale, Headscale, ZeroTier)"
DEFAULT_INTERVAL = 300
SSH = dict(kind="tailscale_ssh")
FIELDS = [
    dict(key="kind", label="Quelle", type="select", default="tailscale", options=[
        ["tailscale", "Tailscale (API)"], ["headscale", "Headscale (API)"], ["tailscale_ssh", "tailscale status per SSH (direkt/Relay)"],
        ["zerotier", "ZeroTier (Central-API)"]]),
    dict(key="host", label="Adresse (Headscale-Server, SSH-Rechner bzw. lokaler ZeroTier-Knoten; Tailscale: leer)", type="text", default="",
         placeholder="z. B. headscale.example.org"),
    dict(key="port", label="Port (leer = 443 / 22 / 9993)", type="number", default=""),
    dict(key="network", label="Tailnet bzw. ZeroTier-Netz-ID (Tailscale: „-“ = eigenes)", type="text", default="-"),
    dict(key="username", label="SSH-Benutzer", type="text", default="", show=SSH),
    dict(key="ssh_auth", label="SSH-Anmeldung", type="select", default="password", show=SSH, options=[
        ["password", "Passwort"], ["key_diktyo", "Schlüssel von díktyo"], ["key_own", "eigener Schlüssel"]]),
    dict(key="password", label="API-Schlüssel bzw. Token (SSH: Passwort)", type="password", default="", secret=True),
    dict(key="ssh_pub", label="Öffentlicher Schlüssel von díktyo (auf den Rechner laden)", type="sshpub", default="",
         show=dict(kind="tailscale_ssh", ssh_auth="key_diktyo"), wide=True),
    dict(key="ssh_key", label="Privater Schlüssel (Inhalt der Datei)", type="textarea", default="", secret=True,
         show=dict(kind="tailscale_ssh", ssh_auth="key_own"), wide=True),
    dict(key="zt_local_token", label="Token der lokalen ZeroTier-API (optional, für direkt/Relay)", type="password", default="", secret=True,
         show=dict(kind="zerotier")),
    dict(key="confirm", label="Unbekannte Teilnehmer", type="select", default="yes", options=[
        ["yes", "gleich in die Geräteliste übernehmen"], ["no", "in den Posteingang"]]),
]
CAN_BACKUP = False
ONLINE_S = 600


def _ts(v):
    """ISO-Zeit oder Millisekunden -> Epoch (oder None)."""
    if v in (None, "", 0, "0001-01-01T00:00:00Z"):
        return None
    if isinstance(v, (int, float)):
        return v / 1000 if v > 1e11 else v
    try:
        t = dt.datetime.fromisoformat(str(v).replace("Z", "+00:00"))
        return None if t.year < 2000 else t.timestamp()
    except ValueError:
        return None


def _os_type(os_):
    o = (os_ or "").lower()
    if o in ("ios", "android") or "iphone" in o:
        return "phone"
    if "ipad" in o:
        return "tablet"
    if o in ("macos", "windows"):
        return "computer"
    if o in ("linux", "freebsd", "openbsd"):
        return "server"
    return "other"


EXIT = ("0.0.0.0/0", "::/0")


def _node(key, name, hostname="", ips=(), os_="", version="", online=None, last_seen=None, direct=None, relay="", endpoint="", key_expiry=None,
          update=False, user="", tags=(), advertised=(), enabled=None):
    """advertised: angebotene Routen (Subnetze, 0.0.0.0/0 = Exit-Node); enabled: davon freigegeben (None = unbekannt, dann alle)."""
    adv = [r for r in (advertised or []) if r]
    ena = adv if enabled is None else [r for r in enabled if r]
    return dict(key=key, name=name or hostname or key, hostname=(hostname or name or "").split(".")[0], ips=[i for i in ips if i], os=os_ or "",
                version=version or "", online=online, last_seen=last_seen, direct=direct, relay=relay or "", endpoint=endpoint or "",
                key_expiry=key_expiry, update=bool(update), user=user or "", tags=list(tags or []), type=_os_type(os_),
                routes=[r for r in ena if r not in EXIT], routes_pending=[r for r in adv if r not in ena and r not in EXIT],
                exit_node=any(r in EXIT for r in ena), exit_pending=any(r in EXIT for r in adv) and not any(r in EXIT for r in ena))


def _public_ep(ep):
    from ..geoip import public
    from ..worldmap import host_of
    return public(host_of(ep))


# ------------------------------------------------------------ Tailscale API
def _tailscale(conf):
    tn = (conf.get("network") or "-").strip() or "-"
    try:
        r = httpx.get(f"https://api.tailscale.com/api/v2/tailnet/{tn}/devices", params={"fields": "all"},
                      headers={"Authorization": f"Bearer {conf.get('password') or ''}"}, timeout=20)
    except httpx.HTTPError as ex:
        raise DriverError(f"Tailscale-API nicht erreichbar: {ex}")
    if r.status_code in (401, 403):
        raise DriverError("Tailscale: API-Schlüssel abgelehnt (Admin-Konsole → Settings → Keys)")
    if r.status_code >= 400:
        raise DriverError(f"Tailscale: HTTP {r.status_code}")
    nodes = []
    for d in r.json().get("devices") or []:
        seen = _ts(d.get("lastSeen"))
        online = d.get("connectedToControl") if "connectedToControl" in d else (seen is not None and time.time() - seen < ONLINE_S)
        cc = d.get("clientConnectivity") or {}
        pref = [k for k, v in (cc.get("latency") or {}).items() if isinstance(v, dict) and v.get("preferred")]
        nodes.append(_node(f"ts-{d.get('nodeId') or d.get('id')}", d.get("name"), d.get("hostname"), d.get("addresses") or [], d.get("os"),
                           (d.get("clientVersion") or "").split("-")[0], online, seen, None, cc.get("derp", "") or (pref[0] if pref else ""),
                           next((e for e in cc.get("endpoints") or [] if _public_ep(e)), ""),
                           None if d.get("keyExpiryDisabled") else _ts(d.get("expires")), d.get("updateAvailable"), d.get("user"), d.get("tags"),
                           d.get("advertisedRoutes") or [], d.get("enabledRoutes") if "enabledRoutes" in d else None))
    return dict(kind="tailscale", network=tn), nodes


# ------------------------------------------------------------ Headscale API
def _headscale(conf):
    base = f"https://{conf['host']}:{int(conf.get('port') or 443)}" if not str(conf.get("host", "")).startswith("http") else conf["host"].rstrip("/")
    h = {"Authorization": f"Bearer {conf.get('password') or ''}"}
    data = None
    for path, key in (("/api/v1/node", "nodes"), ("/api/v1/machine", "machines")):
        try:
            r = httpx.get(base + path, headers=h, timeout=20, verify=False)
        except httpx.HTTPError as ex:
            raise DriverError(f"Headscale nicht erreichbar: {ex}")
        if r.status_code in (401, 403):
            raise DriverError("Headscale: API-Schlüssel abgelehnt (headscale apikeys create)")
        if r.status_code == 404:
            continue
        if r.status_code >= 400:
            raise DriverError(f"Headscale: HTTP {r.status_code}")
        data = r.json().get(key) or []
        break
    if data is None:
        raise DriverError("Headscale: keine API unter /api/v1 gefunden")
    nodes = []
    for d in data:
        nodes.append(_node(f"hs-{d.get('id')}", d.get("givenName") or d.get("name"), d.get("name"), d.get("ipAddresses") or [], "", "",
                           bool(d.get("online")), _ts(d.get("lastSeen")), None, "", "", _ts(d.get("expiry")), False,
                           (d.get("user") or {}).get("name", ""), d.get("forcedTags") or d.get("validTags") or []))
    return dict(kind="headscale", network=conf.get("host", "")), nodes


# ------------------------------------------------------------ tailscale status per SSH
def parse_status(j):
    nodes = []
    me = j.get("Self") or {}
    for d in [me] + list((j.get("Peer") or {}).values()):
        if not d:
            continue
        cur = d.get("CurAddr") or ""
        online = d.get("Online")
        direct = None if not online or d is me else bool(cur)
        nodes.append(_node(f"ts-{d.get('ID') or d.get('PublicKey')}", (d.get("DNSName") or "").rstrip(".") or d.get("HostName"), d.get("HostName"),
                           d.get("TailscaleIPs") or [], d.get("OS"), "", online if d is not me else True, _ts(d.get("LastSeen")), direct,
                           d.get("Relay", ""), cur, _ts(d.get("KeyExpiry")), False, "", d.get("Tags") or [],
                           (d.get("PrimaryRoutes") or []) + (list(EXIT) if d.get("ExitNodeOption") else []), None))
    net = (j.get("CurrentTailnet") or {}).get("Name") or j.get("MagicDNSSuffix") or ""
    return dict(kind="tailscale_ssh", network=net, version=j.get("Version", "").split("-")[0]), nodes


def _tailscale_ssh(conf, state):
    from .. import sshcfg
    if not conf.get("username"):
        raise DriverError("Für SSH den Benutzer angeben")
    try:
        pkey = None
        if conf.get("ssh_auth") == "key_diktyo":
            from ..db import db
            with db() as c:
                pkey, _ = sshcfg.own_key(c)
        elif conf.get("ssh_auth") == "key_own":
            pkey = sshcfg.load_key(conf.get("ssh_key"), conf.get("ssh_key_pass"))
        text, fp = sshcfg.run(conf["host"], int(conf.get("port") or 22), conf["username"], conf.get("password") if pkey is None else None,
                              "tailscale status --json", known=state.get("ssh_hostkey"), pkey=pkey, mode="exec")
    except sshcfg.SSHError as ex:
        raise DriverError(str(ex))
    state["ssh_hostkey"] = fp
    try:
        j = json.loads(text[text.index("{"):])
    except ValueError:
        raise DriverError("„tailscale status --json“ lieferte kein JSON – ist Tailscale auf dem Rechner installiert und angemeldet?")
    return parse_status(j)


# ------------------------------------------------------------ ZeroTier
def _zerotier(conf):
    nw = (conf.get("network") or "").strip()
    if not re.fullmatch(r"[0-9a-fA-F]{16}", nw):
        raise DriverError("ZeroTier: Netz-ID (16 Zeichen, z. B. 8056c2e21c000001) angeben")
    try:
        r = httpx.get(f"https://api.zerotier.com/api/v1/network/{nw}/member", headers={"Authorization": f"token {conf.get('password') or ''}"}, timeout=20)
    except httpx.HTTPError as ex:
        raise DriverError(f"ZeroTier Central nicht erreichbar: {ex}")
    if r.status_code in (401, 403):
        raise DriverError("ZeroTier: API-Token abgelehnt (my.zerotier.com → Account → API Access Tokens)")
    if r.status_code == 404:
        raise DriverError("ZeroTier: Netz nicht gefunden – Netz-ID prüfen")
    if r.status_code >= 400:
        raise DriverError(f"ZeroTier: HTTP {r.status_code}")
    paths = {}
    if conf.get("host") and conf.get("zt_local_token"):  # lokale API eines Knotens: direkt oder über Root/Relay
        try:
            p = httpx.get(f"http://{conf['host']}:{int(conf.get('port') or 9993)}/peer", headers={"X-ZT1-Auth": conf["zt_local_token"]}, timeout=10)
            if p.status_code == 200:
                for peer in p.json():
                    act = [x for x in peer.get("paths") or [] if x.get("active") or x.get("preferred")]
                    paths[peer.get("address")] = (bool(act), (act[0].get("address") if act else ""))
        except (httpx.HTTPError, ValueError):
            pass
    nodes = []
    for m in r.json():
        if not (m.get("config") or {}).get("authorized"):
            continue
        seen = _ts(m.get("lastSeen") or m.get("lastOnline"))
        nid = m.get("nodeId") or (m.get("config") or {}).get("address")
        direct, ep = paths.get(nid, (None, ""))
        nodes.append(_node(f"zt-{nid}", m.get("name") or nid, m.get("name") or "", (m.get("config") or {}).get("ipAssignments") or [], "",
                           m.get("clientVersion") or "", seen is not None and time.time() - seen < ONLINE_S, seen, direct, "", ep or m.get("physicalAddress") or ""))
    return dict(kind="zerotier", network=nw), nodes


def poll(conf, state):
    state = dict(state)
    kind = conf.get("kind") or "tailscale"
    if kind == "tailscale_ssh":
        info, nodes = _tailscale_ssh(conf, state)
    else:
        info, nodes = {"tailscale": _tailscale, "headscale": _headscale, "zerotier": _zerotier}.get(kind, _tailscale)(conf)
    info.update(members=len(nodes), online=sum(1 for n in nodes if n["online"]),
                direct=sum(1 for n in nodes if n["direct"]), relayed=sum(1 for n in nodes if n["direct"] is False))
    return dict(info=info, nodes=nodes), {"members": info["members"], "online": info["online"]}, state


def test(conf):
    res, _, _ = poll(conf, {})
    return {k: res["info"][k] for k in ("kind", "network", "members", "online")}


def action(conf, state, kind, params):
    raise DriverError("Diese Integration kann nur lesen")
