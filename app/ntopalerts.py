"""Warnungen aus ntopng (letzte 24 Stunden): zusammengefasst je Art, mit den betroffenen Geräten aus díktyo und den
Gegenstellen im Internet – für den Reiter Sicherheit, die Integrationskarte und den MCP-Zugang. Quelle ist das gespeicherte
Abfrageergebnis der ntopng-Integrationen (der Treiber liest die Warnungen alle 5 Minuten); hier wird nichts abgefragt.
"""
import ipaddress
import json

from fastapi import APIRouter, Depends

from .auth import profile_access, require_user
from .db import db

router = APIRouter()
ORDER = "ORDER BY (d.status='confirmed') DESC, COALESCE(d.online, 0) DESC, COALESCE(d.last_seen, '') DESC, d.id"
NAT_TYPES = ("router", "mesh", "firewall", "gateway", "modem")  # dahinter stehen weitere Geräte (NAT) – ntopng sieht sie nicht einzeln
SEV_NAME = {2: "info", 3: "notice", 4: "warning", 5: "error", 6: "critical", 7: "alert", 8: "emergency"}


def _public(ip):
    try:
        return ipaddress.ip_address(ip).is_global
    except ValueError:
        return False


def collect(c, pid):
    devs = {}
    # gleiche IP an mehreren Geräten (z. B. alter, unbestätigter Eintrag aus dem Netzscan): bestätigt und zuletzt gesehen gewinnt
    for d in c.execute("SELECT a.address AS ip, d.id, d.name, d.type FROM ip_addresses a JOIN devices d ON d.id=a.device_id WHERE a.profile_id=? "
                       "%s" % ORDER, (pid,)):
        devs.setdefault(d["ip"], dict(id=d["id"], name=d["name"], nat=d["type"] in NAT_TYPES))
    sources, items = [], []
    for r in c.execute("SELECT id, name, state FROM integrations WHERE profile_id=? AND enabled=1 AND driver='ntopng' ORDER BY id", (pid,)):
        res = json.loads(r["state"] or "{}").get("result") or {}
        ai = res.get("alert_info") or {}
        sources.append(dict(id=r["id"], name=r["name"], ts=ai.get("ts"), error=ai.get("error"), alerts=len(res.get("alerts") or []),
                            iface=res.get("iface"), apps=res.get("apps") or []))
        items += [dict(a, source=r["name"]) for a in res.get("alerts") or []]
    items.sort(key=lambda a: -(a.get("ts") or 0))
    groups = {}
    for a in items:
        live = a.get("family") == "live"  # laufende Verbindung (Warnung steht noch nicht im Verlauf von ntopng)
        g = groups.setdefault(a.get("name") or "?", dict(name=a.get("name") or "?", sev=0, count=0, live=0, last=0, descr="",
                                                       devices={}, nat=set(), hosts=set(), remotes={}, apps=set()))
        if not live and not g["descr"]:
            g["descr"] = a.get("descr") or ""
        g["sev"] = max(g["sev"], a.get("sev") or 0)
        g["count"] += 1
        g["live"] += live
        g["last"] = max(g["last"], a.get("ts") or 0)
        if a.get("app"):
            g["apps"].add(a["app"])
        for ip, name, cc, loc, org in ((a.get("cli"), a.get("cli_name"), a.get("cli_cc") or "", a.get("cli_loc"), a.get("cli_org") or ""),
                                       (a.get("srv"), a.get("srv_name"), a.get("srv_cc") or "", a.get("srv_loc"), a.get("srv_org") or "")):
            if not ip:
                continue
            if ip in devs:
                g["devices"][devs[ip]["id"]] = devs[ip]["name"]
                if devs[ip]["nat"]:
                    g["nat"].add(devs[ip]["name"])
            elif loc == "remote" or (not loc and _public(ip)):  # ntopng sagt, ob die Adresse im eigenen Netz liegt
                key = name or ip
                old = g["remotes"].get(key) or {}
                g["remotes"][key] = dict(cc=cc or old.get("cc", ""), org=org or old.get("org", ""))
            else:
                g["hosts"].add(name or ip)  # eigenes Netz, aber (noch) kein Gerät in díktyo
        a["cli_dev"] = devs.get(a.get("cli"), {}).get("name")
        a["srv_dev"] = devs.get(a.get("srv"), {}).get("name")
    out = [dict(name=g["name"], sev=g["sev"], level=SEV_NAME.get(g["sev"], str(g["sev"])), count=g["count"], live=g["live"], last=g["last"], descr=g["descr"],
                devices=[dict(id=k, name=v) for k, v in g["devices"].items()], nat=sorted(g["nat"]), hosts=sorted(g["hosts"])[:10],
                remotes=[dict(name=k, **v) for k, v in list(g["remotes"].items())[:8]], remotes_total=len(g["remotes"]), apps=sorted(g["apps"])[:6])
           for g in groups.values()]
    out.sort(key=lambda g: (-g["sev"], -g["count"]))
    return dict(sources=sources, total=len(items), live=sum(1 for a in items if a.get("family") == "live"), groups=out, recent=items[:60])


@router.get("/api/profiles/{pid}/ntopng/alerts")
def ntop_alerts(pid: int, user=Depends(require_user)):
    with db() as c:
        profile_access(c, user, pid)
        return collect(c, pid)
