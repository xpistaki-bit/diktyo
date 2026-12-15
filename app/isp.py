"""Internetanschluss je Profil: Anbieter (Katalog europäischer Anbieter nach Ländern), Anschlussart, gebuchte Bandbreite,
Tarif und Vertragsende; optional ein eigenes Logo (vom Nutzer hochgeladen, als data:-URL in den Profil-Einstellungen).

díktyo liefert bewusst keine Markenlogos mit (Markenrecht, öffentliches Repository): Der Katalog kennt je Anbieter Name,
Kürzel und Markenfarbe; die Oberfläche zeigt daraus ein farbiges Kürzel. Wer das echte Logo sehen will, lädt es einmal
im Dialog hoch – es bleibt nur in der eigenen Datenbank.
"""
import base64
import datetime
import json
import re

from fastapi import APIRouter, Body, Depends, HTTPException

from .auth import profile_access, require_user
from .db import audit, db

# Land -> [(id, Name, Kürzel, Farbe)]
P = {
    "DE": [("telekom", "Telekom", "T", "#E20074"), ("vodafone-de", "Vodafone", "V", "#E60000"), ("o2-de", "O2 / Telefónica", "O2", "#0050FF"),
           ("1und1", "1&1", "1&1", "#083B8C"), ("dg", "Deutsche Glasfaser", "DG", "#8DBA21"), ("pyur", "PŸUR", "PŸ", "#6E2C8F"),
           ("mnet", "M-net", "M", "#E3051B"), ("netcologne", "NetCologne", "NC", "#E2001A"), ("ewe", "EWE", "EWE", "#00A1DE"),
           ("congstar", "congstar", "c", "#2B2B2B"), ("ok-de", "O2 (früher Kabel)", "O2", "#0050FF"), ("htp", "htp", "htp", "#E3000F"),
           ("wilhelmtel", "wilhelm.tel", "w.t", "#E3000B"), ("eins", "eins energie / Stadtwerke", "SW", "#00965E")],
    "AT": [("a1", "A1", "A1", "#DA291C"), ("magenta-at", "Magenta", "M", "#E20074"), ("drei-at", "Drei", "3", "#F06E00"),
           ("liwest", "LIWEST", "LI", "#E30613"), ("salzburgag", "Salzburg AG", "SAG", "#E3000F"), ("kabelplus", "kabelplus", "k+", "#00A0E2")],
    "CH": [("swisscom", "Swisscom", "S", "#1781E3"), ("sunrise", "Sunrise", "SR", "#E4002B"), ("salt", "Salt", "Salt", "#00C389"),
           ("init7", "Init7", "I7", "#E2001A"), ("quickline", "Quickline", "QL", "#E3007E"), ("yallo", "yallo", "y", "#7A1FA2")],
    "NL": [("kpn", "KPN", "KPN", "#009900"), ("ziggo", "Ziggo", "Z", "#F48C00"), ("odido", "Odido", "O", "#4B1E8C"),
           ("delta", "DELTA Fiber", "Δ", "#E4007C"), ("freedom", "Freedom Internet", "FI", "#1D1D1B"), ("youfone", "Youfone", "Y", "#E2001A")],
    "BE": [("proximus", "Proximus", "P", "#5C2D91"), ("telenet", "Telenet", "TN", "#FFC700"), ("orange-be", "Orange", "O", "#FF7900"),
           ("voo", "VOO", "VOO", "#E3007E"), ("digi-be", "Digi", "D", "#1E73BE")],
    "LU": [("post-lu", "POST", "POST", "#FFCC00"), ("tango", "Tango", "T", "#E1001A"), ("orange-lu", "Orange", "O", "#FF7900"),
           ("eltrona", "Eltrona", "E", "#0072BC")],
    "FR": [("orange-fr", "Orange", "O", "#FF7900"), ("sfr", "SFR", "SFR", "#E2001A"), ("bouygues", "Bouygues Telecom", "BT", "#009DCC"),
           ("free", "Free", "F", "#CD1E25"), ("red", "RED by SFR", "RED", "#C8102E"), ("sosh", "Sosh", "S", "#000000")],
    "IT": [("tim", "TIM", "TIM", "#004691"), ("vodafone-it", "Vodafone", "V", "#E60000"), ("windtre", "WINDTRE", "W3", "#FF6600"),
           ("fastweb", "Fastweb", "FW", "#FDC300"), ("iliad-it", "Iliad", "il", "#D52B1E"), ("tiscali", "Tiscali", "T", "#00539B"),
           ("eolo", "EOLO", "EO", "#00A3E0")],
    "ES": [("movistar", "Movistar", "M", "#019DF4"), ("vodafone-es", "Vodafone", "V", "#E60000"), ("orange-es", "Orange", "O", "#FF7900"),
           ("masmovil", "MásMóvil", "MM", "#FFD100"), ("digi-es", "Digi", "D", "#1E73BE"), ("jazztel", "Jazztel", "J", "#F39200"),
           ("o2-es", "O2", "O2", "#0050FF"), ("lowi", "Lowi", "L", "#00B140")],
    "PT": [("meo", "MEO", "MEO", "#00A1E0"), ("nos", "NOS", "NOS", "#1D1D1B"), ("vodafone-pt", "Vodafone", "V", "#E60000"),
           ("digi-pt", "Digi", "D", "#1E73BE"), ("nowo", "NOWO", "N", "#E4002B")],
    "GB": [("bt", "BT", "BT", "#5514B4"), ("sky-gb", "Sky", "Sky", "#0072C9"), ("virgin", "Virgin Media", "VM", "#ED1A3B"),
           ("talktalk", "TalkTalk", "TT", "#E30A8B"), ("vodafone-gb", "Vodafone", "V", "#E60000"), ("plusnet", "Plusnet", "P+", "#E5007E"),
           ("hyperoptic", "Hyperoptic", "H", "#00B2A9"), ("ee", "EE", "EE", "#007B85"), ("community-fibre", "Community Fibre", "CF", "#FF5A00")],
    "IE": [("eir", "eir", "eir", "#6F2C91"), ("virgin-ie", "Virgin Media", "VM", "#ED1A3B"), ("vodafone-ie", "Vodafone", "V", "#E60000"),
           ("sky-ie", "Sky", "Sky", "#0072C9"), ("pure", "Pure Telecom", "PT", "#00A9E0")],
    "DK": [("yousee", "YouSee / Nuuday", "YS", "#0D47A1"), ("telia-dk", "Telia", "T", "#990AE3"), ("telenor-dk", "Telenor", "TN", "#00ACE7"),
           ("stofa", "Stofa", "S", "#E4002B"), ("norlys", "Norlys", "N", "#00965E"), ("hiper", "Hiper", "H", "#FF6600")],
    "SE": [("telia-se", "Telia", "T", "#990AE3"), ("tele2", "Tele2", "T2", "#1D1D1B"), ("telenor-se", "Telenor", "TN", "#00ACE7"),
           ("bahnhof", "Bahnhof", "B", "#E2001A"), ("bredband2", "Bredband2", "B2", "#00A3E0"), ("comhem", "Tele2 (Com Hem)", "CH", "#E5006D")],
    "NO": [("telenor-no", "Telenor", "TN", "#00ACE7"), ("telia-no", "Telia", "T", "#990AE3"), ("altibox", "Altibox", "A", "#E3000F"),
           ("ice", "ice", "ice", "#00A3E0"), ("globalconnect", "GlobalConnect", "GC", "#003C71")],
    "FI": [("elisa", "Elisa", "E", "#0019AF"), ("dna", "DNA", "DNA", "#E5006D"), ("telia-fi", "Telia", "T", "#990AE3")],
    "PL": [("orange-pl", "Orange", "O", "#FF7900"), ("play", "Play", "P", "#6F2C91"), ("tmobile-pl", "T-Mobile", "T", "#E20074"),
           ("plus", "Plus", "+", "#00A04B"), ("netia", "Netia", "N", "#E4002B"), ("vectra", "Vectra", "V", "#E30613"), ("inea", "INEA", "I", "#00A0DF")],
    "CZ": [("o2-cz", "O2", "O2", "#0050FF"), ("tmobile-cz", "T-Mobile", "T", "#E20074"), ("vodafone-cz", "Vodafone", "V", "#E60000"),
           ("cetin", "CETIN / Partner", "C", "#00A3E0")],
    "GR": [("cosmote", "COSMOTE", "C", "#6CB33F"), ("vodafone-gr", "Vodafone", "V", "#E60000"), ("nova", "Nova", "N", "#E4002B"),
           ("inalan", "inalan", "in", "#0067B1")],
    "CY": [("cyta", "Cyta", "C", "#0071BC"), ("epic", "Epic", "E", "#E5006D"), ("primetel", "PrimeTel", "PT", "#E30613"),
           ("cablenet", "Cablenet", "CN", "#00A3E0")],
    "HU": [("telekom-hu", "Magyar Telekom", "T", "#E20074"), ("one-hu", "One (Vodafone)", "1", "#E60000"), ("digi-hu", "Digi", "D", "#1E73BE"),
           ("yettel-hu", "Yettel", "Y", "#B4FF00")],
    "RO": [("digi-ro", "Digi", "D", "#1E73BE"), ("orange-ro", "Orange", "O", "#FF7900"), ("vodafone-ro", "Vodafone", "V", "#E60000")],
    "SI": [("telekom-si", "Telekom Slovenije", "TS", "#0091D2"), ("a1-si", "A1", "A1", "#DA291C"), ("telemach-si", "Telemach", "TM", "#E4002B")],
    "HR": [("ht", "Hrvatski Telekom", "HT", "#E20074"), ("a1-hr", "A1", "A1", "#DA291C"), ("telemach-hr", "Telemach", "TM", "#E4002B")],
    "SK": [("telekom-sk", "Slovak Telekom", "T", "#E20074"), ("orange-sk", "Orange", "O", "#FF7900"), ("o2-sk", "O2", "O2", "#0050FF")],
    "EU": [("starlink", "Starlink", "SL", "#1D1D1B"), ("other", "Anderer Anbieter", "?", "#6B7280")],
}
COUNTRIES = {"DE": ("Deutschland", "Germany"), "AT": ("Österreich", "Austria"), "CH": ("Schweiz", "Switzerland"), "NL": ("Niederlande", "Netherlands"),
             "BE": ("Belgien", "Belgium"), "LU": ("Luxemburg", "Luxembourg"), "FR": ("Frankreich", "France"), "IT": ("Italien", "Italy"),
             "ES": ("Spanien", "Spain"), "PT": ("Portugal", "Portugal"), "GB": ("Vereinigtes Königreich", "United Kingdom"), "IE": ("Irland", "Ireland"),
             "DK": ("Dänemark", "Denmark"), "SE": ("Schweden", "Sweden"), "NO": ("Norwegen", "Norway"), "FI": ("Finnland", "Finland"),
             "PL": ("Polen", "Poland"), "CZ": ("Tschechien", "Czechia"), "GR": ("Griechenland", "Greece"), "CY": ("Zypern", "Cyprus"),
             "HU": ("Ungarn", "Hungary"), "RO": ("Rumänien", "Romania"), "SI": ("Slowenien", "Slovenia"), "HR": ("Kroatien", "Croatia"),
             "SK": ("Slowakei", "Slovakia"), "EU": ("Länderübergreifend", "Cross-border")}
BY_ID = {p[0]: dict(id=p[0], name=p[1], short=p[2], color=p[3], country=cc) for cc, lst in P.items() for p in lst}
TECH = ("dsl", "cable", "fiber", "mobile", "satellite", "other")
LOGO_TYPES = ("image/png", "image/jpeg", "image/webp", "image/svg+xml")
LOGO_MAX = 150_000  # Bytes nach dem Dekodieren
router = APIRouter()


class IspError(ValueError):
    pass


def catalog():
    return [dict(code=cc, name_de=COUNTRIES[cc][0], name_en=COUNTRIES[cc][1],
                 providers=[dict(id=p[0], name=p[1], short=p[2], color=p[3]) for p in lst]) for cc, lst in P.items()]


def _num(v, lo=0, hi=100_000):
    if v in (None, ""):
        return None
    try:
        f = float(str(v).replace(",", "."))
    except ValueError:
        raise IspError("Bandbreite als Zahl in Mbit/s angeben")
    if not lo <= f <= hi:
        raise IspError("Bandbreite zwischen 0 und 100000 Mbit/s angeben")
    return int(f) if f.is_integer() else round(f, 1)


def check_logo(v):
    """data:-URL eines Bildes prüfen (Typ, Base64, Größe, bei SVG kein Skript/keine externen Verweise) -> v oder ''."""
    if not v:
        return ""
    m = re.fullmatch(r"data:([a-z+/]+);base64,([A-Za-z0-9+/=\s]+)", v)
    if not m or m.group(1) not in LOGO_TYPES:
        raise IspError("Logo bitte als PNG, JPEG, WebP oder SVG")
    try:
        raw = base64.b64decode(m.group(2), validate=False)
    except ValueError:
        raise IspError("Logo ist beschädigt")
    if len(raw) > LOGO_MAX:
        raise IspError("Logo ist zu groß (höchstens 150 KB)")
    if m.group(1) == "image/svg+xml" and re.search(rb"<script|\bon\w+\s*=|javascript:|<foreignObject|href\s*=\s*[\"'](?!#|data:image/)", raw, re.I):
        raise IspError("SVG-Logo enthält Skripte oder externe Verweise")
    return f"data:{m.group(1)};base64,{base64.b64encode(raw).decode()}"


def get(c, pid):
    r = c.execute("SELECT settings FROM profiles WHERE id=?", (pid,)).fetchone()
    s = (json.loads(r["settings"] or "{}") if r else {}).get("internet") or {}
    return s


def view(s):
    """Für Topologie und Dialog: Anbieter aus dem Katalog plus eigene Angaben."""
    if not s or not (s.get("provider") or s.get("name")):
        return None
    p = BY_ID.get(s.get("provider") or "") or {}
    if p.get("id") == "other":
        p = dict(p, short="", name="")
    name = (s.get("name") or "").strip() or p.get("name") or ""
    return dict(provider=s.get("provider") or "", name=name, short=(s.get("short") or p.get("short") or name[:2]).strip()[:4],
                color=s.get("color") or p.get("color") or "#6B7280", country=s.get("country") or p.get("country") or "",
                tech=s.get("tech") or "", down_mbit=s.get("down_mbit"), up_mbit=s.get("up_mbit"), tariff=s.get("tariff") or "",
                contract_end=s.get("contract_end") or "", logo=s.get("logo") or "")


def save(c, pid, body):
    prov = (body.get("provider") or "").strip()
    if prov and prov not in BY_ID:
        raise IspError("Unbekannter Anbieter")
    name = str(body.get("name") or "").strip()[:60]
    if prov == "other" and not name:
        raise IspError("Namen des Anbieters eintragen")
    tech = body.get("tech") or ""
    if tech and tech not in TECH:
        raise IspError("Unbekannte Anschlussart")
    end = str(body.get("contract_end") or "").strip()
    if end:
        try:
            datetime.date.fromisoformat(end)
        except ValueError:
            raise IspError("Vertragsende als Datum angeben")
    color = str(body.get("color") or "").strip()
    if color and not re.fullmatch(r"#[0-9A-Fa-f]{6}", color):
        raise IspError("Farbe als #RRGGBB angeben")
    s = dict(provider=prov, name=name if (prov == "other" or name != BY_ID.get(prov, {}).get("name")) else "",
             country=str(body.get("country") or "")[:2].upper(), tech=tech, down_mbit=_num(body.get("down_mbit")), up_mbit=_num(body.get("up_mbit")),
             tariff=str(body.get("tariff") or "").strip()[:80], contract_end=end, color=color, logo=check_logo(body.get("logo") or ""))
    if not prov and not name:
        s = {}
    r = c.execute("SELECT settings FROM profiles WHERE id=?", (pid,)).fetchone()
    st = json.loads(r["settings"] or "{}")
    st["internet"] = s
    c.execute("UPDATE profiles SET settings=? WHERE id=?", (json.dumps(st, ensure_ascii=False), pid))
    return view(s)


@router.get("/api/isp/catalog")
def isp_catalog(user=Depends(require_user)):
    return dict(countries=catalog(), tech=list(TECH))


@router.get("/api/profiles/{pid}/internet")
def internet_get(pid: int, user=Depends(require_user)):
    with db() as c:
        profile_access(c, user, pid)
        return dict(internet=view(get(c, pid)))


@router.put("/api/profiles/{pid}/internet")
def internet_put(pid: int, body: dict = Body(...), user=Depends(require_user)):
    with db() as c:
        profile_access(c, user, pid, "edit")
        try:
            v = save(c, pid, body)
        except IspError as ex:
            raise HTTPException(400, str(ex))
        audit(c, "internet.settings", user["id"], pid, {k: x for k, x in (v or {}).items() if k != "logo"})
        return dict(internet=v)
