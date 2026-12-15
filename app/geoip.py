"""IP-Adresse → Land/Ort/Netzbetreiber aus einer lokalen MaxMind-DB-Datei (.mmdb: DB-IP Lite oder MaxMind GeoLite2).

Eigener Leser ohne zusätzliche Abhängigkeit. díktyo fragt dafür keinen Online-Dienst: Die Datei liegt entweder schon auf dem
System (z. B. Paket geolite2/dbip unter /usr/share/GeoIP), wird von Hand nach DATA/geoip kopiert oder auf Knopfdruck eines
Administrators von DB-IP geladen (Lizenz CC BY 4.0, Quellenangabe in der Oberfläche).
"""
import gzip
import ipaddress
import mmap
import os
import pathlib
import struct
import threading
import time

from .db import DATA

GEO_DIR = DATA / "geoip"
SEARCH = [GEO_DIR, pathlib.Path("/usr/share/GeoIP"), pathlib.Path("/var/lib/GeoIP"), pathlib.Path("/usr/local/share/GeoIP")]
MARKER = b"\xab\xcd\xefMaxMind.com"
DBIP_URL = "https://download.db-ip.com/free/dbip-{kind}-lite-{ym}.mmdb.gz"
MAX_BYTES = 400 * 1024 * 1024


class GeoError(Exception):
    pass


class TooBig(GeoError):
    pass


class Reader:
    """Minimaler MMDB-Leser (Format 2.x): Suchbaum mit 24/28/32-Bit-Einträgen, Datenbereich mit allen Grundtypen."""

    def __init__(self, path):
        self.path = str(path)
        with open(self.path, "rb") as f:
            self.buf = mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ)
        i = self.buf.rfind(MARKER, max(0, len(self.buf) - 128 * 1024))
        if i < 0:
            raise GeoError("keine MaxMind-DB-Datei")
        start = i + len(MARKER)
        self.meta, _ = self._decode(start, start)
        self.nodes = int(self.meta["node_count"])
        self.rsize = int(self.meta["record_size"])
        if self.rsize not in (24, 28, 32):
            raise GeoError("unbekannte Eintragsgröße")
        self.v = int(self.meta.get("ip_version", 6))
        self.tree = self.rsize * 2 // 8 * self.nodes
        self.data = self.tree + 16
        self._v4 = None

    def close(self):
        self.buf.close()

    @property
    def kind(self):
        return str(self.meta.get("database_type") or "")

    # -------------------------------------------------- Suchbaum
    def _rec(self, node, bit):
        b, rs = self.buf, self.rsize
        if rs == 24:
            o = node * 6 + bit * 3
            return int.from_bytes(b[o:o + 3], "big")
        if rs == 28:
            o = node * 7
            if bit == 0:
                return ((b[o + 3] & 0xF0) << 20) | int.from_bytes(b[o:o + 3], "big")
            return ((b[o + 3] & 0x0F) << 24) | int.from_bytes(b[o + 4:o + 7], "big")
        o = node * 8 + bit * 4
        return int.from_bytes(b[o:o + 4], "big")

    def _v4start(self):
        if self._v4 is None:
            node = 0
            for _ in range(96):
                if node >= self.nodes:
                    break
                node = self._rec(node, 0)
            self._v4 = node
        return self._v4

    def get(self, ip):
        a = ipaddress.ip_address(ip)
        if a.version == 6 and self.v == 4:
            return None
        if a.version == 4 and self.v == 6:
            node, bits = self._v4start(), 32
        else:
            node, bits = 0, a.max_prefixlen
        n = int(a)
        for i in range(bits):
            if node >= self.nodes:
                break
            node = self._rec(node, (n >> (bits - 1 - i)) & 1)
        if node <= self.nodes:
            return None
        off = node - self.nodes - 16 + self.data
        return self._decode(off, self.data)[0]

    # -------------------------------------------------- Datenbereich
    def _decode(self, off, base):
        b = self.buf
        ctrl = b[off]
        off += 1
        typ = ctrl >> 5
        if typ == 1:  # Zeiger
            sz = (ctrl >> 3) & 3
            v = ctrl & 7
            if sz == 0:
                p = (v << 8) | b[off]
                off += 1
            elif sz == 1:
                p = ((v << 16) | int.from_bytes(b[off:off + 2], "big")) + 2048
                off += 2
            elif sz == 2:
                p = ((v << 24) | int.from_bytes(b[off:off + 3], "big")) + 526336
                off += 3
            else:
                p = int.from_bytes(b[off:off + 4], "big")
                off += 4
            return self._decode(base + p, base)[0], off
        if typ == 0:
            typ = 7 + b[off]
            off += 1
        size = ctrl & 0x1F
        if size >= 29:
            n = size - 28
            extra = int.from_bytes(b[off:off + n], "big")
            off += n
            size = (29, 285, 65821)[n - 1] + extra
        if typ == 2:
            return b[off:off + size].decode("utf-8", "replace"), off + size
        if typ == 3:
            return struct.unpack(">d", b[off:off + 8])[0], off + 8
        if typ == 4:
            return bytes(b[off:off + size]), off + size
        if typ in (5, 6, 9, 10):
            return int.from_bytes(b[off:off + size], "big"), off + size
        if typ == 7:
            out = {}
            for _ in range(size):
                k, off = self._decode(off, base)
                v, off = self._decode(off, base)
                out[k] = v
            return out, off
        if typ == 8:
            return int.from_bytes(b[off:off + size], "big", signed=size == 4), off + size
        if typ == 11:
            out = []
            for _ in range(size):
                v, off = self._decode(off, base)
                out.append(v)
            return out, off
        if typ == 14:
            return bool(size), off
        if typ == 15:
            return struct.unpack(">f", b[off:off + 4])[0], off + 4
        return None, off + size


# ------------------------------------------------------------ Dateien finden
_lock = threading.Lock()
_open = {}  # Kategorie -> (Pfad, mtime, Reader)


def _category(name):
    n = name.lower()
    if "asn" in n:
        return "asn"
    if "city" in n:
        return "city"
    if "country" in n:
        return "country"
    return None


def files():
    """Gefundene Dateien je Kategorie (neueste gewinnt)."""
    best = {}
    for d in SEARCH:
        try:
            entries = list(d.glob("*.mmdb"))
        except OSError:
            continue
        for p in entries:
            cat = _category(p.name)
            try:
                mt = p.stat().st_mtime
            except OSError:
                continue
            if cat and (cat not in best or mt > best[cat][1]):
                best[cat] = (p, mt)
    return best


def _reader(cat):
    f = files().get(cat)
    with _lock:
        cur = _open.get(cat)
        if not f:
            if cur:
                cur[2].close()
                _open.pop(cat, None)
            return None
        if cur and cur[0] == f[0] and cur[1] == f[1]:
            return cur[2]
        try:
            r = Reader(f[0])
        except (OSError, ValueError, GeoError, KeyError, IndexError):
            return None
        if cur:
            cur[2].close()
        _open[cat] = (f[0], f[1], r)
        return r


def status():
    out = {}
    for cat, (p, mt) in files().items():
        out[cat] = dict(file=p.name, dir=str(p.parent), date=time.strftime("%Y-%m-%d", time.localtime(mt)),
                        dbip="dbip" in p.name.lower())
    return dict(available=bool(out.get("city") or out.get("country")), files=out, dir=str(GEO_DIR))


def public(ip):
    try:
        a = ipaddress.ip_address(str(ip).strip("[]"))
    except ValueError:
        return False
    if a.version == 6 and a.ipv4_mapped:
        a = a.ipv4_mapped
    return a.is_global and not (a.version == 4 and a in ipaddress.ip_network("100.64.0.0/10"))


_cache = {}


def lookup(ip):
    """-> {cc, city, lat, lon, asn, org, approx} oder None. approx = nur Landesmitte bekannt."""
    ip = str(ip or "").strip().strip("[]")
    if not public(ip):
        return None
    hit = _cache.get(ip)
    if hit and hit[0] > time.time():
        return hit[1]
    out = {}
    rd = _reader("city") or _reader("country")
    if rd:
        try:
            r = rd.get(ip) or {}
        except (ValueError, IndexError, struct.error):
            r = {}
        cc = ((r.get("country") or {}).get("iso_code") or (r.get("registered_country") or {}).get("iso_code") or "").upper()
        loc = r.get("location") or {}
        if cc:
            out["cc"] = cc
        if isinstance(loc.get("latitude"), (int, float)) and isinstance(loc.get("longitude"), (int, float)):
            out.update(lat=round(loc["latitude"], 2), lon=round(loc["longitude"], 2))
        city = ((r.get("city") or {}).get("names") or {})
        if city:
            out["city"] = city.get("de") or city.get("en") or next(iter(city.values()), "")
    ra = _reader("asn")
    if ra:
        try:
            r = ra.get(ip) or {}
        except (ValueError, IndexError, struct.error):
            r = {}
        if r.get("autonomous_system_number"):
            out.update(asn=int(r["autonomous_system_number"]), org=str(r.get("autonomous_system_organization") or ""))
    out = place(out) if out else None
    if len(_cache) > 5000:
        _cache.clear()
    _cache[ip] = (time.time() + 3600, out)
    return out


def place(d):
    """Ergänzt Koordinaten aus der Landesmitte, wenn nur das Land bekannt ist."""
    if d is None:
        return None
    if "lat" not in d and d.get("cc") in CENTROIDS:
        la, lo = CENTROIDS[d["cc"]]
        d = dict(d, lat=la, lon=lo, approx=True)
    return d


# ------------------------------------------------------------ Laden von DB-IP (nur auf Knopfdruck eines Administrators)
def download(kind="country", fetch=None, now=None):
    """Lädt dbip-<kind>-lite (country, city, asn) des aktuellen bzw. Vormonats nach DATA/geoip. fetch(url) -> bytes (Test)."""
    if kind not in ("country", "city", "asn"):
        raise GeoError("Unbekannte Datenbank")
    import httpx
    t = time.localtime(now or time.time())
    months = [(t.tm_year, t.tm_mon), (t.tm_year - (t.tm_mon == 1), 12 if t.tm_mon == 1 else t.tm_mon - 1)]
    GEO_DIR.mkdir(parents=True, exist_ok=True)
    tmp = GEO_DIR / f".dbip-{kind}.tmp"
    last = ""
    for y, m in months:
        url = DBIP_URL.format(kind=kind, ym=f"{y}-{m:02d}")
        try:
            if fetch:
                raw = gzip.decompress(fetch(url))
                tmp.write_bytes(raw[:MAX_BYTES + 1])
            else:
                with httpx.stream("GET", url, timeout=60, follow_redirects=True) as r:
                    if r.status_code != 200:
                        last = f"HTTP {r.status_code}"
                        continue
                    d = __import__("zlib").decompressobj(16 + 15)
                    n = 0
                    with open(tmp, "wb") as f:
                        for chunk in r.iter_bytes():
                            part = d.decompress(chunk)
                            n += len(part)
                            if n > MAX_BYTES:
                                raise TooBig("Datei ist zu groß")
                            f.write(part)
            if tmp.stat().st_size > MAX_BYTES:
                raise TooBig("Datei ist zu groß")
            Reader(tmp).close()
        except TooBig:
            tmp.unlink(missing_ok=True)
            raise
        except Exception as ex:  # Netz, gzip, kaputte Datei: nächsten Monat versuchen
            last = str(ex)[:200]
            tmp.unlink(missing_ok=True)
            continue
        dest = GEO_DIR / f"dbip-{kind}-lite.mmdb"
        os.replace(tmp, dest)
        _cache.clear()
        return dict(file=dest.name, month=f"{y}-{m:02d}", size=dest.stat().st_size)
    raise GeoError(f"DB-IP-Datei nicht ladbar ({last or 'unbekannter Fehler'})")


# ------------------------------------------------------------ Landesmitten (für Datenbanken nur mit Ländern)
_C = """AD 42.5 1.5|AE 24 54|AF 33 65|AG 17.1 -61.8|AL 41 20|AM 40 45|AO -12.5 18.5|AR -34 -64|AT 47.5 14.5|AU -25 134|AZ 40.5 47.5|
BA 44 18|BB 13.2 -59.5|BD 24 90|BE 50.8 4.5|BF 12.5 -1.5|BG 42.7 25.5|BH 26 50.5|BI -3.5 30|BJ 9.5 2.3|BN 4.5 114.7|BO -17 -65|BR -12 -50|
BS 24 -76|BT 27.5 90.5|BW -22 24|BY 53.5 28|BZ 17.2 -88.7|CA 50 -95|CD -3 23|CF 7 21|CG -1 15|CH 46.8 8.2|CI 7.5 -5.5|CL -33 -71|CM 6 12.5|
CN 33 110|CO 4 -73|CR 10 -84|CU 21.5 -79|CV 15 -23.6|CY 35 33|CZ 49.8 15.5|DE 51 10|DJ 11.6 43|DK 56 10|DM 15.4 -61.4|DO 19 -70.7|DZ 32 3|
EC -1.5 -78|EE 59 25.5|EG 28 30.5|ER 15 39|ES 40 -4|ET 9 39.5|EU 50 10|FI 62 26|FJ -18 178|FO 62 -7|FR 46.5 2.5|GA -0.6 11.6|GB 53 -1.5|
GD 12.1 -61.7|GE 42 43.5|GH 7.9 -1|GI 36.1 -5.35|GL 64 -51|GM 13.4 -15.4|GN 10.5 -10.5|GQ 1.6 10.3|GR 39 22|GT 15.5 -90.3|GW 12 -15|
GY 5 -59|HK 22.3 114.2|HN 15 -86.5|HR 45.2 15.5|HT 19 -72.4|HU 47.2 19.5|ID -2 118|IE 53.2 -8|IL 31.5 34.9|IM 54.2 -4.5|IN 22 79|
IQ 33 43.7|IR 32.5 54|IS 64.9 -18.5|IT 42.8 12.5|JE 49.2 -2.1|JM 18.1 -77.3|JO 31 36.3|JP 36 138|KE 0.5 38|KG 41.5 74.5|KH 12.5 105|
KM -11.8 43.3|KN 17.3 -62.7|KP 40 127|KR 36.3 127.8|KW 29.3 47.6|KZ 48 67|LA 18.5 103.5|LB 33.9 35.8|LC 13.9 -61|LI 47.15 9.55|
LK 7.8 80.7|LR 6.5 -9.5|LS -29.5 28.3|LT 55.3 24|LU 49.8 6.1|LV 56.9 24.8|LY 27 17|MA 32 -6|MC 43.73 7.42|MD 47.2 28.5|ME 42.7 19.3|
MG -19 46.7|MK 41.6 21.7|ML 17 -4|MM 21 96|MN 46.8 103|MO 22.2 113.55|MR 20 -10.5|MT 35.9 14.4|MU -20.3 57.6|MV 3.2 73.2|MW -13.3 34|
MX 23.5 -102|MY 3.5 102|MZ -18 35.5|NA -22 17|NE 17 9|NG 9.5 8|NI 12.9 -85|NL 52.2 5.5|NO 61 9|NP 28.2 84|NZ -41 174|OM 21 57|
PA 8.5 -80|PE -9.5 -75|PG -6.5 146|PH 12.5 122|PK 30 70|PL 52 19.5|PR 18.2 -66.5|PS 31.9 35.2|PT 39.6 -8|PY -23.4 -58.4|QA 25.3 51.2|
RO 45.9 25|RS 44 20.9|RU 55.75 37.6|RW -2 30|SA 24 45|SB -9.5 160|SC -4.6 55.5|SD 15.5 30|SE 60 15|SG 1.35 103.8|SI 46.1 14.8|SK 48.7 19.5|
SL 8.5 -11.8|SM 43.94 12.46|SN 14.5 -14.5|SO 5 46|SR 4 -56|SS 7 30|SV 13.7 -88.9|SY 35 38.5|SZ -26.5 31.5|TD 15 19|TG 8.5 1|TH 15 101|
TJ 38.8 71|TL -8.8 125.8|TM 39 59.5|TN 34 9.5|TO -21.2 -175.2|TR 39 35|TT 10.5 -61.3|TW 23.7 121|TZ -6.3 35|UA 49 32|UG 1.3 32.5|
US 39 -97|UY -32.8 -56|UZ 41.5 64|VA 41.9 12.45|VC 13.2 -61.2|VE 7 -66|VN 16 107|VU -16 167|WS -13.8 -172|XK 42.6 21|YE 15.5 47.5|
ZA -29 25|ZM -14 27.8|ZW -19 29.8"""
CENTROIDS = {p.split()[0]: (float(p.split()[1]), float(p.split()[2])) for p in _C.replace("\n", "").split("|")}

# Tailscale-Relays (DERP): Kürzel bzw. Name -> Ort (ungefähre Lage, wenn keine öffentliche Adresse bekannt ist)
_D = """nyc 40.7 -74 US New York|sfo 37.8 -122.4 US San Francisco|sin 1.35 103.8 SG Singapore|fra 50.1 8.7 DE Frankfurt|syd -33.9 151.2 AU Sydney|
blr 12.97 77.6 IN Bangalore|tok 35.7 139.7 JP Tokyo|sao -23.5 -46.6 BR São Paulo|lhr 51.5 -0.1 GB London|ams 52.4 4.9 NL Amsterdam|
mad 40.4 -3.7 ES Madrid|par 48.86 2.35 FR Paris|sea 47.6 -122.3 US Seattle|dfw 32.8 -96.8 US Dallas|ord 41.9 -87.6 US Chicago|
den 39.7 -105 US Denver|hkg 22.3 114.2 HK Hong Kong|jnb -26.2 28 ZA Johannesburg|nai -1.3 36.8 KE Nairobi|waw 52.2 21 PL Warsaw|
tor 43.65 -79.4 CA Toronto|mia 25.8 -80.2 US Miami|lax 34.05 -118.25 US Los Angeles|hnl 21.3 -157.9 US Honolulu|dbi 25.2 55.3 AE Dubai|
nue 49.45 11.08 DE Nuremberg|hel 60.17 24.94 FI Helsinki|ash 39.04 -77.49 US Ashburn"""
DERP = {}
for _p in _D.replace("\n", "").split("|"):
    _code, _la, _lo, _cc, _name = _p.split(" ", 4)
    DERP[_code] = DERP[_name.lower()] = dict(lat=float(_la), lon=float(_lo), cc=_cc, city=_name, approx=True)


def derp(region):
    r = str(region or "").strip().lower()
    return DERP.get(r) or DERP.get(r.split("-")[0])
