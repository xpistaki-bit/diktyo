"""Internetanschluss (Anbieter-Katalog, Vertrag, eigenes Logo) und Tailscale-Routen (Subnetz-Router, Exit-Node, Freigabe)."""
import base64

import httpx

from app import isp
from app.drivers import overlay
from tests.test_m6 import H, login

PNG = "data:image/png;base64," + base64.b64encode(b"\x89PNG\r\n\x1a\n" + b"0" * 64).decode()


def test_catalog_countries_and_ids_unique():
    cat = isp.catalog()
    codes = [c["code"] for c in cat]
    assert {"DE", "AT", "CH", "GR", "EU"} <= set(codes) and len(codes) == len(set(codes))
    ids = [p["id"] for c in cat for p in c["providers"]]
    assert len(ids) == len(set(ids)) and all(p["color"].startswith("#") and len(p["color"]) == 7 for c in cat for p in c["providers"])


def test_internet_settings_api():
    cl = login("isp@x.de")
    pid = cl.post("/api/profiles", json={"name": "ISP"}, headers=H).json()["profile"]["id"]
    assert cl.get(f"/api/profiles/{pid}/internet").json()["internet"] is None
    r = cl.put(f"/api/profiles/{pid}/internet", json={"provider": "telekom", "country": "DE", "tech": "fiber", "down_mbit": "1000", "up_mbit": "200,5",
                                                     "tariff": "MagentaZuhause XL", "contract_end": "2027-03-31", "logo": PNG}, headers=H)
    v = r.json()["internet"]
    assert r.status_code == 200 and v["name"] == "Telekom" and v["short"] == "T" and v["color"] == "#E20074"
    assert (v["down_mbit"], v["up_mbit"], v["tech"]) == (1000, 200.5, "fiber") and v["logo"].startswith("data:image/png;base64,")
    bad = [{"provider": "gibtsnicht"}, {"provider": "other"}, {"provider": "telekom", "down_mbit": "schnell"},
           {"provider": "telekom", "contract_end": "morgen"}, {"provider": "telekom", "logo": "data:text/html;base64,PGI+"},
           {"provider": "telekom", "logo": "data:image/svg+xml;base64," + base64.b64encode(b'<svg onload="alert(1)"/>').decode()},
           {"provider": "telekom", "logo": "data:image/svg+xml;base64," + base64.b64encode(b'<svg><image href="https://x.example/a.png"/></svg>').decode()}]
    for b in bad:
        assert cl.put(f"/api/profiles/{pid}/internet", json=b, headers=H).status_code == 400, b
    v = cl.put(f"/api/profiles/{pid}/internet", json={"provider": "other", "name": "Stadtwerke Musterstadt", "color": "#123456"}, headers=H).json()["internet"]
    assert v["name"] == "Stadtwerke Musterstadt" and v["short"] == "St" and v["color"] == "#123456"
    assert cl.put(f"/api/profiles/{pid}/internet", json={"provider": ""}, headers=H).json()["internet"] is None


def test_tailscale_routes(monkeypatch):
    devs = {"devices": [
        {"nodeId": "n1", "name": "pi.tail1.ts.net", "hostname": "pi", "addresses": ["100.64.0.1"], "os": "linux", "connectedToControl": True,
         "advertisedRoutes": ["192.0.2.0/24", "198.51.100.0/24", "0.0.0.0/0", "::/0"], "enabledRoutes": ["192.0.2.0/24", "0.0.0.0/0", "::/0"]},
        {"nodeId": "n2", "name": "laptop", "hostname": "laptop", "addresses": ["100.64.0.2"], "os": "macOS", "connectedToControl": False}]}
    monkeypatch.setattr(overlay.httpx, "get", lambda *a, **kw: httpx.Response(200, json=devs, request=httpx.Request("GET", a[0])))
    _, nodes = overlay._tailscale({"password": "tskey-api-test", "network": "-"})
    pi, lap = nodes
    assert pi["routes"] == ["192.0.2.0/24"] and pi["routes_pending"] == ["198.51.100.0/24"] and pi["exit_node"] and not pi["exit_pending"]
    assert lap["routes"] == [] and not lap["exit_node"]
    _, sn = overlay.parse_status({"Self": {"ID": "s", "HostName": "diktyo", "TailscaleIPs": ["100.64.0.3"]},
                                  "Peer": {"k": {"ID": "p", "HostName": "deco-pi", "Online": True, "CurAddr": "203.0.113.5:41641",
                                                 "PrimaryRoutes": ["192.168.68.0/22"], "ExitNodeOption": True}}})
    assert sn[1]["routes"] == ["192.168.68.0/22"] and sn[1]["exit_node"] and sn[1]["direct"] is True
