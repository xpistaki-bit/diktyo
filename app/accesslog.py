"""Woher kommen Zugriffe auf díktyo selbst? Zusammengefasst je Absender-IP, Art (MCP, API-Token, Browser, Anmeldung) und
Programm – keine einzelnen Anfragen, keine Pfade, keine Inhalte. Für die Weltkarte (nur Administratoren), 30 Tage aufbewahrt.

Hinter einem Reverse-Proxy oder Tunnel (nginx, Caddy, cloudflared) kommt die Anfrage vom Proxy; dann zählt die Adresse aus
CF-Connecting-IP / X-Real-IP / X-Forwarded-For – aber nur, wenn der Proxy selbst im eigenen Netz steht.
"""
import ipaddress
import threading
import time

from .db import get_setting

KEEP_DAYS = 30
# Nur einem Proxy im eigenen Netz glauben wir die weitergereichte Absender-Adresse
PROXY_NETS = [ipaddress.ip_network(n) for n in ("127.0.0.0/8", "10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "100.64.0.0/10",
                                                "::1/128", "fc00::/7", "fe80::/10")]
FLUSH_S = 30
_lock = threading.Lock()
_buf = {}
_last = [time.time()]


def _ip(v):
    try:
        a = ipaddress.ip_address(str(v).strip().strip("[]"))
    except ValueError:
        return None
    if a.version == 6 and a.ipv4_mapped:
        a = a.ipv4_mapped
    return a


def source(request):
    """-> (IP, Länderkürzel vom Proxy oder '')."""
    peer = _ip(request.client.host if request.client else "")
    if peer is None:
        return "?", ""
    h = request.headers
    if any(peer in n for n in PROXY_NETS):
        for name in ("cf-connecting-ip", "x-real-ip"):
            a = _ip(h.get(name) or "")
            if a is not None:
                cc = (h.get("cf-ipcountry") or "").upper() if name == "cf-connecting-ip" else ""
                return str(a), cc if len(cc) == 2 and cc not in ("XX", "T1") else ""
        for part in (h.get("x-forwarded-for") or "").split(","):
            a = _ip(part)
            if a is not None:
                return str(a), ""
    return str(peer), ""


def agent(ua):
    u = (ua or "").lower()
    if "claude" in u or "anthropic" in u:
        return "Claude"
    if "homeassistant" in u or "home assistant" in u or "home-assistant" in u:
        return "Home Assistant"
    if "mozilla" in u:
        return "Browser"
    for k, v in (("python", "Python"), ("curl", "curl"), ("wget", "wget"), ("node", "Node.js"), ("go-http", "Go"), ("okhttp", "Android"),
                 ("prometheus", "Prometheus"), ("grafana", "Grafana")):
        if k in u:
            return v
    return (ua or "?").split("/")[0].strip()[:30] or "?"


def kind_of(path, method, bearer, status):
    if path == "/mcp":
        return "mcp"
    if path == "/api/auth/login" and method == "POST":
        return "login" if status < 400 else "login_fail"
    if path.startswith("/api/"):
        return "api" if bearer else "web"
    return None


def note(request, status, bearer):
    kind = kind_of(request.url.path, request.method, bearer, status)
    if not kind:
        return
    ip, cc = source(request)
    key = (ip, kind, agent(request.headers.get("user-agent")))
    t = time.time()
    with _lock:
        x = _buf.get(key)
        if x is None:
            x = _buf[key] = [0, 0, t, t, cc]
        x[0] += 1
        x[1] += 1 if status in (401, 403, 429) or kind == "login_fail" else 0
        x[3] = t
        if cc:
            x[4] = cc


def due():
    return _buf and time.time() - _last[0] > FLUSH_S


def flush(c):
    with _lock:
        items, _last[0] = list(_buf.items()), time.time()
        _buf.clear()
    if get_setting(c, "accesslog_off", False):
        return
    for (ip, kind, ag), (hits, fails, first, last, cc) in items:
        c.execute("""INSERT INTO access_sources(ip, kind, agent, cc, hits, fails, first, last) VALUES(?,?,?,?,?,?,?,?)
                     ON CONFLICT(ip, kind, agent) DO UPDATE SET hits=hits+excluded.hits, fails=fails+excluded.fails, last=excluded.last,
                     cc=CASE WHEN excluded.cc<>'' THEN excluded.cc ELSE cc END""", (ip, kind, ag, cc, hits, fails, first, last))
    c.execute("DELETE FROM access_sources WHERE last < ?", (time.time() - KEEP_DAYS * 86400,))


def rows(c):
    return [dict(r) for r in c.execute("SELECT * FROM access_sources ORDER BY last DESC LIMIT 2000")]
