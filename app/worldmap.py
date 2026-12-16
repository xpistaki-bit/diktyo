"""Weltkarte: wo Verbindungen des Netzes liegen – VPN-Teilnehmer (Tailscale, Headscale, ZeroTier), Gegenstellen aus ntopng
oder der Verbindungstabelle von MikroTik/OPNsense (z. B. Alexa → Amazon-Rechenzentren) und Zugriffe auf díktyo selbst (MCP, API, Anmeldungen; nur für Administratoren).

Orte kommen aus einer lokalen GeoIP-Datei (app/geoip.py), aus dem Länderkürzel, das ntopng bzw. Cloudflare mitliefert, oder – bei
Tailscale ohne öffentliche Adresse – aus dem genutzten Relay (ungefähr). Nichts davon fragt einen Online-Dienst.
"""
import json
import re
import time

from fastapi import APIRouter, Body, Depends, HTTPException
from fastapi.concurrency import run_in_threadpool

from . import accesslog, geoip, ntopalerts
from .auth import profile_access, require_admin, require_user
from .db import audit, db, get_setting, set_setting

router = APIRouter()
MAX_POINTS = 1500
TRAFFIC_DRIVERS = ("ntopng", "mikrotik", "opnsense")  # liefern „remote“ (ntopng immer, Router mit Option „Verbindungen lesen“)

# Bekannte Betreiber (Netzbetreiber-Name aus der ASN-Datei) -> Dienst, wie man ihn kennt
SERVICES = [("anthropic", "Claude (Anthropic)"), ("amazon", "Amazon / AWS"), ("google", "Google"), ("microsoft", "Microsoft"),
            ("apple", "Apple"), ("cloudflare", "Cloudflare"), ("facebook", "Meta"), ("meta platforms", "Meta"), ("akamai", "Akamai"),
            ("netflix", "Netflix"), ("fastly", "Fastly"), ("tailscale", "Tailscale"), ("openai", "OpenAI"), ("hetzner", "Hetzner"),
            ("digitalocean", "DigitalOcean"), ("ovh", "OVH"), ("tuya", "Tuya"), ("spotify", "Spotify"), ("valve", "Steam (Valve)")]


def service(org):
    o = (org or "").lower()
    for k, v in SERVICES:
        if k in o:
            return v
    return ""


def host_of(ep):
    """'203.0.113.5:41641' / '[2001:db8::1]:41641' / '2001:db8::1' -> Adresse."""
    s = str(ep or "").strip()
    m = re.fullmatch(r"\[([0-9a-fA-F:.]+)\](?::\d+)?", s)
    if m:
        return m.group(1)
    if s.count(":") == 1:
        return s.split(":")[0]
    return s


def _settings(c, pid):
    r = c.execute("SELECT settings FROM profiles WHERE id=?", (pid,)).fetchone()
    return json.loads(r["settings"] or "{}") if r else {}


def home(c, pid):
    """Eigener Standort: von Hand gewähltes Land, sonst die öffentliche WAN-Adresse des Routers."""
    h = (_settings(c, pid).get("geo") or {}).get("home") or ""
    if h in geoip.CENTROIDS:
        la, lo = geoip.CENTROIDS[h]
        return dict(cc=h, lat=la, lon=lo, src="manual")
    for r in c.execute("SELECT state FROM integrations WHERE profile_id=? AND enabled=1", (pid,)):
        wan = (json.loads(r["state"] or "{}").get("result") or {}).get("wan") or {}
        ip = wan.get("ip") or wan.get("ip6")  # IPv6, wenn der Anschluss keine eigene IPv4 hat (DS-Lite)
        loc = geoip.lookup(ip) if ip else None
        if loc and "lat" in loc:
            return dict(cc=loc.get("cc", ""), lat=loc["lat"], lon=loc["lon"], city=loc.get("city", ""), src="wan")
    return None


def _vpn(r, res):
    out, unplaced = [], 0
    for n in res.get("nodes") or []:
        ip = n.get("public_ip") or host_of(n.get("endpoint"))
        loc, how = geoip.lookup(ip), "ip"
        if not loc or "lat" not in loc:
            loc, how = geoip.derp(n.get("relay")), "relay"
        if not loc:
            unplaced += 1
            continue
        out.append(dict(kind="vpn", lat=loc["lat"], lon=loc["lon"], cc=loc.get("cc", ""), city=loc.get("city", ""), approx=bool(loc.get("approx")) or how == "relay",
                        how=how, label=n.get("name") or n.get("hostname") or "?", os=n.get("os") or "", online=n.get("online"),
                        direct=n.get("direct"), relay=n.get("relay") or "", org=loc.get("org", ""), source=r["name"]))
    return out, unplaced


def _traffic(r, res, names):
    out = []
    for x in res.get("remote") or []:
        loc = geoip.lookup(x.get("ip")) or {}
        if "lat" not in loc and x.get("country"):
            loc = geoip.place(dict(cc=str(x["country"]).upper())) or {}
        if "lat" not in loc:
            continue
        org = loc.get("org") or x.get("org") or ""
        out.append(dict(kind="traffic", lat=loc["lat"], lon=loc["lon"], cc=loc.get("cc", ""), city=loc.get("city", ""), approx=bool(loc.get("approx")),
                        label=x.get("name") or x.get("ip"), ip=x.get("ip"), org=org, service=service(org), bytes=x.get("bytes") or 0, source=r["name"],
                        conns=x.get("conns"), dir=x.get("dir") or "out", ports=x.get("ports") or [],
                        locals=[names.get(i) or i for i in x.get("locals") or []]))
    return out


def _access(c):
    out, local = [], dict(hits=0, sources=0)
    for a in accesslog.rows(c):
        if not geoip.public(a["ip"]):
            local["hits"] += a["hits"]
            local["sources"] += 1
            continue
        loc = geoip.lookup(a["ip"]) or {}
        if "lat" not in loc and a["cc"]:
            loc = dict(geoip.place(dict(cc=a["cc"])) or {}, **{k: v for k, v in loc.items() if k in ("asn", "org")})
        org = loc.get("org", "")
        out.append(dict(kind="access", lat=loc.get("lat"), lon=loc.get("lon"), cc=loc.get("cc") or a["cc"] or "", city=loc.get("city", ""),
                        approx=bool(loc.get("approx")), label=a["agent"], what=a["kind"], ip=a["ip"], org=org, service=service(org),
                        hits=a["hits"], fails=a["fails"], first=a["first"], last=a["last"]))
    return out, local


def build(c, pid, user):
    pts, unplaced, sources = [], 0, []
    names = {}
    for d in c.execute("SELECT a.address AS ip, d.name FROM ip_addresses a JOIN devices d ON d.id=a.device_id WHERE a.profile_id=? "
                       "%s" % ntopalerts.ORDER, (pid,)):
        names.setdefault(d["ip"], d["name"])
    for r in c.execute("SELECT id, name, driver, state, options FROM integrations WHERE profile_id=? AND enabled=1 AND driver IN ('overlay',%s)"
                       % ",".join(f"'{d}'" for d in TRAFFIC_DRIVERS), (pid,)):
        res = json.loads(r["state"] or "{}").get("result") or {}
        opts = json.loads(r["options"] or "{}")
        if r["driver"] == "overlay":
            p, u = _vpn(r, res)
            unplaced += u
        elif r["driver"] == "ntopng" or opts.get("conns") == "yes":
            p = _traffic(r, res, names)
        else:
            continue
        pts += p
        ci = res.get("conns_info") or {}
        sources.append(dict(id=r["id"], name=r["name"], driver=r["driver"], points=len(p), error=ci.get("error"),
                            remote=len(res.get("remote") or []) if r["driver"] != "overlay" else None))
    access, local = None, None
    if user["is_admin"]:
        accesslog.flush(c)
        access, local = _access(c)
        unplaced += sum(1 for a in access if a["lat"] is None)
        pts += [a for a in access if a["lat"] is not None]
    return dict(home=home(c, pid), points=pts[:MAX_POINTS], unplaced=unplaced, sources=sources, geo=geoip.status(), admin=bool(user["is_admin"]),
                access_local=local, access_off=bool(get_setting(c, "accesslog_off", False)) if user["is_admin"] else None,
                access_total=len(access) if access is not None else None, now=time.time())


# ------------------------------------------------------------------ Routen
@router.get("/api/profiles/{pid}/worldmap")
def worldmap_get(pid: int, user=Depends(require_user)):
    with db() as c:
        profile_access(c, user, pid)
        return build(c, pid, user)


@router.put("/api/profiles/{pid}/worldmap/home")
def worldmap_home(pid: int, body: dict = Body(...), user=Depends(require_user)):
    cc = str(body.get("cc") or "").upper()
    if cc and cc not in geoip.CENTROIDS:
        raise HTTPException(400, "Unbekanntes Land")
    with db() as c:
        profile_access(c, user, pid, "edit")
        st = _settings(c, pid)
        st.setdefault("geo", {})["home"] = cc
        c.execute("UPDATE profiles SET settings=? WHERE id=?", (json.dumps(st, ensure_ascii=False), pid))
        return dict(home=home(c, pid))


@router.get("/api/geoip")
def geoip_status(user=Depends(require_admin)):
    return geoip.status()


@router.post("/api/geoip/download")
async def geoip_download(body: dict = Body(...), user=Depends(require_admin)):
    kind = str(body.get("kind") or "country")
    try:
        r = await run_in_threadpool(geoip.download, kind)
    except geoip.GeoError as ex:
        raise HTTPException(400, str(ex))
    with db() as c:
        audit(c, "geoip.download", user["id"], None, r)
    return dict(r, status=geoip.status())


@router.put("/api/accesslog")
def accesslog_set(body: dict = Body(...), user=Depends(require_admin)):
    with db() as c:
        off = bool(body.get("off"))
        set_setting(c, "accesslog_off", off)
        if body.get("clear") or off:
            c.execute("DELETE FROM access_sources")
        audit(c, "accesslog.settings", user["id"], None, dict(off=off, clear=bool(body.get("clear"))))
        return dict(off=off)
