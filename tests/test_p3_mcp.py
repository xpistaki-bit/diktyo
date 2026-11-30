"""MCP-Server: Protokoll (initialize, tools/list, tools/call, Benachrichtigungen, Fehler), Anmeldung nur mit API-Token,
Profil-Beschränkung, Origin-Prüfung, Werkzeuge mit Inhalt."""
import json

from fastapi.testclient import TestClient

from app import main
from tests.test_m6 import H, login


def rpc(cl, method, params=None, mid=1, **kw):
    body = {"jsonrpc": "2.0", "method": method, "params": params or {}}
    if mid is not None:
        body["id"] = mid
    return cl.post("/mcp", json=body, **kw)


def tool(cl, name, **args):
    r = rpc(cl, "tools/call", {"name": name, "arguments": args}).json()["result"]
    return (json.loads(r["content"][0]["text"]) if not r["isError"] else r["content"][0]["text"]), r["isError"]


def test_mcp_protocol_and_tools():
    cl = login("mcp@x.de")
    pid = cl.post("/api/profiles", json={"name": "MCP Zuhause"}, headers=H).json()["profile"]["id"]
    other = cl.post("/api/profiles", json={"name": "MCP Ferien"}, headers=H).json()["profile"]["id"]
    P = f"/api/profiles/{pid}"
    cl.post(f"{P}/subnets", json={"cidr": "192.0.2.0/24", "name": "Heimnetz", "gateway": "192.0.2.1", "dhcp_start": "192.0.2.100",
                                  "dhcp_end": "192.0.2.199"}, headers=H)
    nas = cl.post(f"{P}/devices", json={"name": "NAS Keller", "type": "nas", "mac": "02:00:5E:00:00:40", "manufacturer": "Synology",
                                        "ips": [{"address": "192.0.2.40"}]}, headers=H).json()
    cl.post(f"{P}/devices", json={"name": "Drucker Büro", "type": "printer", "ips": [{"address": "192.0.2.41"}]}, headers=H)
    tok = cl.post("/api/tokens", json={"name": "Claude", "scope": "read"}, headers=H).json()["token"]
    m = TestClient(main.app)
    m.headers["Authorization"] = f"Bearer {tok}"

    # Anmeldung
    plain = TestClient(main.app)
    r = rpc(plain, "initialize")
    assert r.status_code == 401 and r.headers["www-authenticate"] == "Bearer"
    assert rpc(cl, "initialize").status_code == 401  # Sitzung allein genügt nicht
    assert rpc(m, "initialize", headers={"Origin": "http://evil.example"}).status_code == 403
    assert plain.get("/mcp").status_code == 405

    # Protokoll
    init = rpc(m, "initialize", {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "test", "version": "1"}}).json()
    assert init["result"]["protocolVersion"] == "2025-06-18" and init["result"]["serverInfo"]["name"] == "diktyo"
    assert "tools" in init["result"]["capabilities"] and "list_profiles" in init["result"]["instructions"]
    assert rpc(m, "initialize", {"protocolVersion": "1999-01-01"}).json()["result"]["protocolVersion"] in ("2025-06-18", "2025-11-25")
    assert rpc(m, "notifications/initialized", mid=None).status_code == 202
    assert rpc(m, "ping").json()["result"] == {}
    tools = {t["name"]: t for t in rpc(m, "tools/list").json()["result"]["tools"]}
    assert set(tools) == {"list_profiles", "network_status", "find_devices", "get_device", "lookup_address", "list_subnets", "recent_changes",
                          "port_forwards", "security_check", "availability_report"}
    assert all(t["annotations"]["readOnlyHint"] for t in tools.values()) and tools["get_device"]["inputSchema"]["required"] == ["profile_id", "device_id"]
    assert rpc(m, "nope").json()["error"]["code"] == -32601
    assert rpc(m, "tools/call", {"name": "nope"}).json()["error"]["code"] == -32602
    assert m.post("/mcp", content=b"{kaputt", headers={"Content-Type": "application/json"}).json()["error"]["code"] == -32700
    batch = m.post("/mcp", json=[{"jsonrpc": "2.0", "id": 1, "method": "ping"}, {"jsonrpc": "2.0", "method": "notifications/initialized"}]).json()
    assert batch == [{"jsonrpc": "2.0", "id": 1, "result": {}}]

    # Werkzeuge
    profs, err = tool(m, "list_profiles")
    assert not err and {"MCP Zuhause", "MCP Ferien"} <= {p["name"] for p in profs}
    st, _ = tool(m, "network_status", profile_id=pid)
    assert st["profile"] == "MCP Zuhause" and st["devices"] == 2
    found, _ = tool(m, "find_devices", profile_id=pid, query="keller")
    assert found["total"] == 1 and found["devices"][0]["ips"] == ["192.0.2.40"] and found["devices"][0]["vendor"] == "Synology"
    assert tool(m, "find_devices", profile_id=pid, type="printer")[0]["devices"][0]["name"] == "Drucker Büro"
    assert tool(m, "find_devices", profile_id=pid, query="02-00-5e-00-00-40")[0]["total"] == 1
    assert tool(m, "find_devices", profile_id=pid, limit=1)[0]["truncated"]
    dev, _ = tool(m, "get_device", profile_id=pid, device_id=nas["id"])
    assert dev["name"] == "NAS Keller" and dev["mac"] == "02:00:5E:00:00:40"
    look, _ = tool(m, "lookup_address", profile_id=pid, address="192.0.2.40")
    assert look["devices"][0]["name"] == "NAS Keller" and look["subnet"]["cidr"] == "192.0.2.0/24" and not look["free"] and not look["in_dhcp_range"]
    free, _ = tool(m, "lookup_address", profile_id=pid, address="192.0.2.150")
    assert free["free"] and free["in_dhcp_range"]
    assert tool(m, "lookup_address", profile_id=pid, address="02:00:5e:00:00:40")[0]["devices"][0]["name"] == "NAS Keller"
    sn, _ = tool(m, "list_subnets", profile_id=pid)
    assert sn["subnets"][0]["cidr"] == "192.0.2.0/24" and sn["subnets"][0]["dhcp"] == "192.0.2.100–192.0.2.199"
    ch, _ = tool(m, "recent_changes", profile_id=pid)
    assert ch["total"] >= 2 and any(x.get("device") == "NAS Keller" for x in ch["changes"])
    pf, _ = tool(m, "port_forwards", profile_id=pid)
    assert pf["total"] == 0 and pf["forwards"] == []

    # Fehler als Werkzeug-Ergebnis (isError), nicht als Protokollfehler
    msg, err = tool(m, "get_device", profile_id=pid, device_id=999999)
    assert err and "nicht gefunden" in msg
    msg, err = tool(m, "find_devices")
    assert err and "list_profiles" in msg

    # Token nur für ein Profil
    t1 = cl.post("/api/tokens", json={"name": "nur eins", "scope": "read", "profile_id": pid}, headers=H).json()["token"]
    one = TestClient(main.app)
    one.headers["Authorization"] = f"Bearer {t1}"
    assert [p["id"] for p in tool(one, "list_profiles")[0]] == [pid]
    msg, err = tool(one, "network_status", profile_id=other)
    assert err and "anderes Profil" in msg
