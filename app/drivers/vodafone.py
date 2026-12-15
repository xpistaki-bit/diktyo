"""Treiber Vodafone Station (Kabel/DSL-Router von Vodafone): Firmware-Varianten Sercomm und Technicolor.

Erkennung: Technicolor beantwortet GET /api/v1/login_conf mit JSON (data.ModelName), Sercomm liefert /login.html mit
„var csrf_token = …“. Probiert wird zuerst HTTPS, dann HTTP.

Sercomm: Cookie login_uid=1, CSRF-Token aus login.html, encryption_key und salt aus data/user_lang.json. Anmeldung an
data/login.json mit HMAC-SHA256(encryption_key, HMAC-SHA256("$1$SERCOMM$", wert)) für Benutzer und Passwort (ältere
Firmware ohne encryption_key: sha256(passwort + challenge)). Antwort ist eine Zahl (1 angemeldet, 2 schon jemand
angemeldet, 3/4/5/7 falsche Zugangsdaten). Geräte aus data/overview.json (wifi_user, wifi_guest, ethernet – Einträge
mit „|“ getrennt), Firmware/Seriennummer aus data/user_data.json und data/statussupportstatus.json.

Technicolor: POST api/v1/session/login mit password=seeksalthash liefert salt und saltwebui; das Passwort geht als
PBKDF2-SHA256(PBKDF2-SHA256(passwort, salt)[:32], saltwebui)[:32] (je 1000 Runden). Geräte aus api/v1/host/hostTbl,
Firmware/Seriennummer aus api/v1/sta_status; danach api/v1/session/logout.

Die Station erlaubt nur eine Anmeldung zur Zeit. Ist jemand in der Weboberfläche angemeldet, meldet díktyo das und
wirft niemanden hinaus. Nur lesend.
"""
import hashlib
import hmac
import re
import time

import httpx

from .controller import DriverError

NAME = "Vodafone Station"
DEFAULT_INTERVAL = 300
FIELDS = [
    dict(key="host", label="Adresse", type="text", default="192.168.0.1", required=True, placeholder="z. B. 192.168.0.1"),
    dict(key="username", label="Benutzer", type="text", default="admin"),
    dict(key="password", label="Passwort (Weboberfläche)", type="password", default="", secret=True),
    dict(key="variant", label="Firmware", type="select", default="auto", options=[["auto", "automatisch erkennen"], ["sercomm", "Sercomm"], ["technicolor", "Technicolor"]]),
]
CAN_BACKUP = False
HEADERS = {"User-Agent": "Mozilla/5.0 (diktyo)", "X-Requested-With": "XMLHttpRequest", "Accept-Language": "de-DE,de;q=0.8"}
ALREADY = "Es ist schon jemand an der Vodafone Station angemeldet (Weboberfläche oder App) – die Station erlaubt nur eine Sitzung. díktyo versucht es bei der nächsten Abfrage wieder."


def _mac(v):
    v = re.sub(r"[^0-9A-Fa-f]", "", v or "")
    return ":".join(v[i:i + 2] for i in range(0, 12, 2)).upper() if len(v) == 12 else ""


def _client(base):
    return httpx.Client(base_url=base, timeout=12, verify=False, follow_redirects=False, headers=HEADERS)


def detect(conf):
    """-> (variante, basis-url)"""
    host = conf["host"].strip()
    want = conf.get("variant") or "auto"
    reached = False
    for scheme in ("https", "http"):
        base = f"{scheme}://{host}"
        with _client(base) as cl:
            try:
                if want in ("auto", "technicolor"):
                    r = cl.get("/api/v1/login_conf")
                    reached = True
                    if r.status_code == 200 and "json" in r.headers.get("content-type", "") and "ModelName" in (r.json().get("data") or {}):
                        return "technicolor", base
                if want in ("auto", "sercomm"):
                    r = cl.get("/login.html")
                    reached = True
                    if r.status_code == 200 and "csrf_token" in r.text:
                        return "sercomm", base
            except (httpx.HTTPError, ValueError):
                continue
    if not reached:
        raise DriverError(f"Vodafone Station unter {host} nicht erreichbar")
    raise DriverError("Keine Vodafone Station mit Sercomm- oder Technicolor-Firmware erkannt (andere Modelle wie die Power Station werden noch nicht unterstützt)")


# ------------------------------------------------------------ Sercomm
def sercomm_hash(value, key):
    h1 = hmac.new(b"$1$SERCOMM$", value.encode("latin-1"), hashlib.sha256).hexdigest()
    return hmac.new(key.encode("latin-1"), h1.encode("latin-1"), hashlib.sha256).hexdigest()


def _kv(data):
    """Sercomm liefert Listen aus Ein-Wert-Objekten oder ein Objekt."""
    if isinstance(data, dict):
        return data
    out = {}
    for x in data or []:
        if isinstance(x, dict):
            out.update(x)
    return out


def parse_sercomm_devices(ov):
    out = []
    lines = [("wlan", False, x) for x in (ov.get("wifi_user") or "").split(";")] + [("wlan", True, x) for x in (ov.get("wifi_guest") or "").split(";")]
    lines += [("lan", False, "on|" + x) for x in (ov.get("ethernet") or "").split(";")]
    for medium, guest, line in lines:
        if not line.strip() or line == "on|":
            continue
        f = line.split("|")
        # WLAN: an/aus|Typ|Name|MAC|IP|…|Band; LAN: on|Typ|Name|MAC|IP
        if len(f) < 5:
            continue
        mac = _mac(f[3])
        if not mac:
            continue
        m = re.search(r"(2\.4|5|6)", f[6]) if medium == "wlan" and len(f) == 7 else None
        band = f"{m.group(1)} GHz" if m else ""
        out.append(dict(mac=mac, ip=f[4] if f[4] not in ("", "0.0.0.0") else "", name=f[2], online=f[0] == "on", medium=medium, band=band,
                        ssid="", parent_ap="", signal="", link="", guest=guest, blocked=False, vendor="", model=""))
    return out


def poll_sercomm(conf, base):
    user, pw = conf.get("username") or "admin", conf.get("password") or ""
    with _client(base) as cl:
        cl.cookies.set("login_uid", "1")
        tok = {"v": ""}

        def q():
            return {"_": int(time.time() * 1000), "csrf_token": tok["v"]}

        def get(page):
            r = cl.get(f"/{page}", params=q())
            if r.status_code in (301, 302, 401):
                raise DriverError("Vodafone Station verlangt eine neue Anmeldung")
            try:
                return _kv(r.json())
            except ValueError:
                raise DriverError(f"Unerwartete Antwort der Vodafone Station auf {page}")

        def post(page, data):
            r = cl.post(f"/{page}", params=q(), data=data)
            return r.text.strip().strip('"')

        r = cl.get("/login.html")
        m = re.search(r"csrf_token\s*=\s*['\"]([^'\"]+)", r.text)
        tok["v"] = m.group(1) if m else ""
        lang = get("data/user_lang.json")
        key = lang.get("encryption_key") or ""
        post("data/reset.json", {"chk_sys_busy": ""})
        if key:
            res = post("data/login.json", {"LoginName": sercomm_hash(user, key), "LoginPWD": sercomm_hash(pw, key)})
            if res in ("3", "4", "5", "7"):
                res = post("data/login.json", {"LoginName": user, "LoginPWD": sercomm_hash(pw, key)})
        else:
            ch = get("data/login.json").get("challenge", "")
            res = post("data/login.json", {"LoginName": user, "LoginPWD": hashlib.sha256((pw + ch).encode()).hexdigest(), "challenge": ch})
        if res == "2":
            raise DriverError(ALREADY)
        if res != "1":
            raise DriverError("Anmeldung an der Vodafone Station abgelehnt – Benutzer und Passwort prüfen" if res in ("3", "4", "5", "7")
                              else f"Anmeldung an der Vodafone Station fehlgeschlagen (Antwort {res[:20]})")
        ov = get("data/overview.json")
        info = {}
        for page in ("data/user_data.json", "data/statussupportstatus.json"):
            try:
                info.update(get(page))
            except DriverError:
                pass
    return info, parse_sercomm_devices(ov), {k: ov.get(k) for k in ("wan_status", "internet_status") if ov.get(k)}


# ------------------------------------------------------------ Technicolor
def technicolor_hash(pw, salt, salt_web):
    a = hashlib.pbkdf2_hmac("sha256", pw.encode(), salt.encode(), 1000).hex()[:32]
    return hashlib.pbkdf2_hmac("sha256", a.encode(), salt_web.encode(), 1000).hex()[:32]


def parse_technicolor_devices(tbl):
    out = []
    for d in tbl or []:
        mac = _mac(d.get("physaddress"))
        if not mac:
            continue
        wifi = "wifi" in (d.get("layer1interface") or "").lower()
        out.append(dict(mac=mac, ip=d.get("ipaddress") or "", name=d.get("hostname") or "", online=str(d.get("active")).lower() == "true",
                        medium="wlan" if wifi else "lan", band="", ssid="", parent_ap="", signal="", link="", guest=False, blocked=False, vendor="", model=""))
    return out


def poll_technicolor(conf, base):
    user, pw = conf.get("username") or "admin", conf.get("password") or ""
    with _client(base) as cl:
        def jget(page):
            r = cl.get(f"/{page}", params={"_": int(time.time() * 1000)})
            if r.status_code in (301, 302, 401, 403):
                raise DriverError("Vodafone Station verlangt eine neue Anmeldung")
            try:
                return r.json()
            except ValueError:
                raise DriverError(f"Unerwartete Antwort der Vodafone Station auf {page}")

        s = cl.post("/api/v1/session/login", data={"username": user, "password": "seeksalthash"}).json()
        if "salt" not in s:
            raise DriverError(ALREADY if s.get("message") == "MSG_LOGIN_150" else "Anmeldung an der Vodafone Station abgelehnt – Benutzer prüfen")
        r = cl.post("/api/v1/session/login", data={"username": user, "password": technicolor_hash(pw, s["salt"], s.get("saltwebui", ""))}).json()
        if r.get("error") == "error":
            raise DriverError(ALREADY if r.get("message") == "MSG_LOGIN_150" else "Anmeldung an der Vodafone Station abgelehnt – Passwort prüfen")
        try:
            cl.get("/api/v1/session/menu")
            hosts = (jget("api/v1/host/hostTbl").get("data") or {}).get("hostTbl") or []
            st = jget("api/v1/sta_status").get("data") or {}
        finally:
            try:
                cl.post("/api/v1/session/logout", data={})
            except httpx.HTTPError:
                pass
    info = dict(sys_serial_number=st.get("serialnumber", ""), sys_firmware_version=st.get("firmwareversion", ""),
                sys_hardware_version=st.get("hardwaretype", ""), model=st.get("ModelName") or st.get("modelname") or "")
    wan = {k: v for k, v in (("wan_status", st.get("WANStatus") or st.get("operational")), ("cm_status", st.get("CMStatus"))) if v}
    return info, parse_technicolor_devices(hosts), wan


def poll(conf, state):
    if not conf.get("password"):
        raise DriverError("Passwort der Weboberfläche angeben")
    variant, base = state.get("variant"), state.get("base")
    if not variant or (conf.get("variant") not in (None, "", "auto") and conf["variant"] != variant) or conf["host"].strip() not in (base or ""):
        variant, base = detect(conf)
    try:
        info, clients, wan = (poll_technicolor if variant == "technicolor" else poll_sercomm)(conf, base)
    except httpx.HTTPError as ex:
        raise DriverError(f"Vodafone Station nicht erreichbar ({ex.__class__.__name__})")
    state.update(variant=variant, base=base)
    model = info.get("model") or info.get("sys_hardware_version") or "Vodafone Station"
    fw = info.get("sys_firmware_version") or ""
    res = dict(info=dict(model=model if model.lower().startswith("vodafone") else f"Vodafone Station {model}".strip(), name="Vodafone Station",
                         serial=info.get("sys_serial_number", ""), firmware=fw, hardware=info.get("sys_hardware_version", ""),
                         mode="Router", mac="", vendor="Vodafone", variant="Technicolor" if variant == "technicolor" else "Sercomm"),
               nodes=[], clients=clients)
    status = " ".join(str(v) for v in wan.values()).lower()
    if status:
        res["wan"] = dict(connected=any(w in status for w in ("up", "online", "connected", "operational", "true")))
    if fw:
        res["firmware"] = dict(installed=fw, latest="", update=None)
    return res, dict(clients=sum(1 for c in clients if c["online"])), state


def test(conf):
    res, _, _ = poll(conf, {})
    i = res["info"]
    return dict(model=i["model"], firmware=i["firmware"], clients=len(res["clients"]), nodes=0)


def action(conf, state, kind, params):
    raise DriverError("Diese Integration kann nur lesen")
