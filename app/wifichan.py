"""WLAN-Kanäle und Nachbarnetze: eigene Funknetze (FRITZ!Box, ASUS …) und die Nachbarnetze, die die Router sehen,
gegeneinander auswerten – Überlappung, gegenseitige Störung der eigenen Geräte, besserer Kanal.

Regeln (vereinfacht, wie in den üblichen Kanalplanern):
- 2,4 GHz: Kanäle mit Abstand < 5 überlappen (20 MHz breit). Gleicher Kanal teilt sich die Sendezeit (weniger schlimm),
  ein teilweise überlappender Kanal stört (schlimmer). Überlappungsfrei sind 1, 6, 11 (in Europa auch 13).
- 5 GHz: maßgeblich ist der 80-MHz-Block (36–48, 52–64, 100–112, 116–128, 132–144, 149–161, 165–177).
- Gewicht eines Nachbarn nach Signal: stark (≥ −60 dBm) 3, mittel (≥ −75) 2, schwach 1; ohne Angabe 1.
Warnungen: eigene Funknetze auf gleichen/überlappenden Kanälen (z. B. FRITZ!Box und ASUS-Mesh), starke Nachbarn auf
einem teilweise überlappenden 2,4-GHz-Kanal, viele Nachbarn im selben 5-GHz-Block; dazu ein Vorschlag.
"""
import json
import re

CH24 = (1, 6, 11, 13)
BLOCKS5 = [(36, 48), (52, 64), (100, 112), (116, 128), (132, 144), (149, 161), (165, 177)]
DFS = range(52, 145)


def band_of(ch, band=""):
    b = str(band or "").lower()
    if "6" in b and "ghz" in b or b in ("6g", "6ghz"):
        return "6"
    try:
        ch = int(ch)
    except (TypeError, ValueError):
        return None
    if 1 <= ch <= 14:
        return "2.4"
    if 32 <= ch <= 177:
        return "5"
    return None


def block5(ch):
    for a, b in BLOCKS5:
        if a <= ch <= b:
            return (a, b)
    return None


def dbm(v):
    """Signal als dBm: negative Werte sind dBm, 0–100 gelten als Prozent."""
    try:
        v = float(v)
    except (TypeError, ValueError):
        return None
    if v <= 0:
        return v
    if v <= 100:
        return round(v / 2 - 100)
    return None


def weight(sig):
    if sig is None:
        return 1
    return 3 if sig >= -60 else 2 if sig >= -75 else 1


def _hw(bssid):
    """Mittlere vier Bytes einer BSSID (gleiche Funkhardware) oder None."""
    p = re.split(r"[:-]", str(bssid or "").upper())
    return ":".join(p[1:5]) if len(p) == 6 and all(len(x) == 2 for x in p) else None


def _same_hw(a, b):
    """Gleiche Funkhardware: mittlere vier Bytes gleich, letztes Byte höchstens 15 auseinander (z. B. E8:9C:…:B6:60 und
    92:9C:…:B6:63 – Haupt- und Gast-SSID eines Access Points)."""
    ha, hb = _hw(a), _hw(b)
    if not ha or ha != hb or ha == "00:00:00:00":
        return False
    return abs(int(str(a)[-2:], 16) - int(str(b)[-2:], 16)) <= 15


def relation(band, a, b):
    """same | overlap | none"""
    if a == b:
        return "same"
    if band == "2.4":
        return "overlap" if abs(a - b) < 5 else "none"
    if band == "5":
        return "overlap" if block5(a) and block5(a) == block5(b) else "none"
    return "none"


# ------------------------------------------------------------ Auswertung
def analyze(radios, neighbors):
    """radios: [{source, device, ssid, channel, band, width}]; neighbors: [{ssid, bssid, channel, band, signal(dBm), seen_by}]."""
    own_bssids = {str(r.get("bssid") or "").upper() for r in radios if r.get("bssid")}
    own_ssids = {r["ssid"] for r in radios if r.get("ssid")}
    nb = []
    for n in neighbors:
        b = band_of(n.get("channel"), n.get("band"))
        if not b or not n.get("channel"):
            continue
        own = str(n.get("bssid") or "").upper() in own_bssids or (n.get("ssid") and n["ssid"] in own_ssids) or bool(n.get("own"))
        nb.append(dict(n, band=b, channel=int(n["channel"]), own=bool(own)))
    # Zusatz-Netze derselben Hardware (Gast-, IoT-SSIDs): BSSIDs unterscheiden sich nur im ersten und letzten Byte
    # (lokal verwaltete Varianten der Geräte-MAC) – sie gehören zu den eigenen Netzen, nicht zu den Nachbarn
    ref = [str(x) for x in own_bssids] + [str(n.get("bssid") or "") for n in nb if n["own"]]
    for n in nb:
        if not n["own"] and any(_same_hw(n.get("bssid"), x) for x in ref):
            n["own"] = True
    # dieselbe BSSID von mehreren Routern gesehen: nur einmal zählen (stärkstes Signal)
    best = {}
    for n in nb:
        k = (n.get("bssid") or f"{n.get('ssid')}|{n['channel']}").upper()
        if k not in best or (n.get("signal") or -999) > (best[k].get("signal") or -999):
            best[k] = n
    nb = list(best.values())
    rad = []
    for r in radios:
        b = band_of(r.get("channel"), r.get("band"))
        if not b or not r.get("channel"):
            continue
        rad.append(dict(r, band=b, channel=int(r["channel"])))
    warnings, per_radio = [], []
    nb_bands = {}
    for n in nb:  # je Band: gibt es überhaupt Nachbardaten? Ohne sie ist „passt“ keine Aussage
        nb_bands[n["band"]] = nb_bands.get(n["band"], 0) + 1
    # eigene Funknetze gegeneinander (verschiedene Geräte)
    for i, a in enumerate(rad):
        for b in rad[i + 1:]:
            if a["band"] != b["band"] or a.get("device_id") == b.get("device_id"):
                continue
            rel = relation(a["band"], a["channel"], b["channel"])
            if rel != "none":
                warnings.append(dict(level="warn" if rel == "same" else "bad", band=a["band"], kind="own_" + rel,
                                     a=a.get("device") or a.get("source"), b=b.get("device") or b.get("source"),
                                     channel_a=a["channel"], channel_b=b["channel"]))
    planned = {}  # Vorschläge nacheinander: jedes eigene Gerät berücksichtigt die schon geplanten Kanäle der anderen
    for idx, r in enumerate(rad):
        others = [n for n in nb if n["band"] == r["band"] and not n["own"]]
        same = [n for n in others if relation(r["band"], r["channel"], n["channel"]) == "same"]
        over = [n for n in others if relation(r["band"], r["channel"], n["channel"]) == "overlap"]
        score = sum(weight(n.get("signal")) for n in same) + 2 * sum(weight(n.get("signal")) for n in over)
        own_other = [dict(channel=planned.get(j, o["channel"]), own_dev=True) for j, o in enumerate(rad)
                     if j != idx and o["band"] == r["band"] and o.get("device_id") != r.get("device_id")]
        sug = suggest(r["band"], others + own_other)
        cur_score = _cost(r["band"], r["channel"], others + own_other)
        sug = sug if sug and sug["channel"] != r["channel"] and sug["cost"] < cur_score - 1 else None
        if sug:
            planned[idx] = sug["channel"]
        sigs = [n.get("signal") for n in same + over if n.get("signal") is not None]
        known = bool(nb_bands.get(r["band"]))
        verdict = "unknown" if not known else "good" if score == 0 else "ok" if score <= 3 else "busy" if score <= 8 else "bad"
        per_radio.append(dict(r, same=len(same), overlap=len(over), score=score, suggest=sug if known else None,
                              strongest=max(sigs) if sigs else None, verdict=verdict))
        strong_over = [n for n in over if weight(n.get("signal")) >= 2]
        if r["band"] == "2.4" and r["channel"] not in CH24:
            warnings.append(dict(level="warn", band="2.4", kind="odd_channel", a=r.get("device"), channel_a=r["channel"]))
        if r["band"] == "2.4" and strong_over:
            warnings.append(dict(level="bad", band="2.4", kind="neighbor_overlap", a=r.get("device"), channel_a=r["channel"], count=len(strong_over),
                                 ssids=sorted({n.get("ssid") or "?" for n in strong_over})[:5]))
        if r["band"] == "5" and len(same) + len(over) >= 4:
            warnings.append(dict(level="warn", band="5", kind="crowded", a=r.get("device"), channel_a=r["channel"], count=len(same) + len(over)))
    return dict(radios=per_radio, neighbors=sorted(nb, key=lambda n: (n["band"], n["channel"], -(n.get("signal") or -999))),
                warnings=warnings, usage=usage(nb, rad), neighbor_bands=nb_bands)


def _cost(band, ch, others):
    c = 0
    for n in others:
        rel = relation(band, ch, n["channel"])
        if n.get("own_dev"):  # eigenes anderes Gerät: gleicher wie überlappender Kanal möglichst meiden
            c += 6 if rel != "none" else 0
            continue
        c += weight(n.get("signal")) * (1 if rel == "same" else 2 if rel == "overlap" else 0)
    return c


def suggest(band, others):
    """Kanal mit der geringsten Belastung. 2,4 GHz: 1/6/11/13; 5 GHz: erster Kanal je 80-MHz-Block (ohne DFS bevorzugt)."""
    if band == "2.4":
        cands = list(CH24)
    elif band == "5":
        cands = [a for a, _ in BLOCKS5 if a != 165]  # 165–177 in Europa nicht freigegeben
    else:
        return None
    scored = sorted((_cost(band, ch, others) + (0.5 if band == "5" and ch in DFS else 0), ch) for ch in cands)
    cost, ch = scored[0]
    return dict(channel=ch, cost=cost, dfs=band == "5" and ch in DFS)


def usage(nb, rad):
    """Belegung je Kanal für das Diagramm: {band: {kanal: {n, strong, own}}}"""
    out = {}
    for n in nb:
        u = out.setdefault(n["band"], {}).setdefault(n["channel"], dict(n=0, strong=0, own=0))
        if n["own"]:
            u["own"] += 1
        else:
            u["n"] += 1
            u["strong"] += 1 if weight(n.get("signal")) == 3 else 0
    for r in rad:
        out.setdefault(r["band"], {}).setdefault(r["channel"], dict(n=0, strong=0, own=0))["own"] += 1
    return {b: {str(k): v for k, v in sorted(d.items())} for b, d in out.items()}


def collect(c, pid):
    """Eigene Funknetze und Nachbarnetze aus den Integrationen des Profils (Felder wifi_radios / wifi_neighbors)."""
    radios, neighbors, sources = [], [], []
    for r in c.execute("SELECT id, name, driver, device_id, state, options FROM integrations WHERE profile_id=? AND enabled=1", (pid,)):
        res = (json.loads(r["state"] or "{}").get("result") or {})
        opts = json.loads(r["options"] or "{}")
        if not (res.get("wifi_radios") or res.get("wifi_neighbors")):
            continue
        dev = c.execute("SELECT name FROM devices WHERE id=?", (r["device_id"],)).fetchone() if r["device_id"] else None
        name = dev["name"] if dev else r["name"]
        sources.append(dict(id=r["id"], name=r["name"], driver=r["driver"], radios=len(res.get("wifi_radios") or []),
                            neighbors=len(res.get("wifi_neighbors") or []), scan_ts=res.get("wifi_scan_ts"), hint=res.get("wifi_scan_hint"),
                            scan_off=r["driver"] == "asuswrt" and opts.get("wifi_scan") != "yes"))
        for x in res.get("wifi_radios") or []:
            radios.append(dict(x, source=r["name"], device=x.get("device") or name, device_id=r["device_id"]))
        for x in res.get("wifi_neighbors") or []:
            neighbors.append(dict(x, seen_by=name))
    return radios, neighbors, sources


def report(c, pid):
    radios, neighbors, sources = collect(c, pid)
    out = analyze(radios, neighbors)
    out["sources"] = sources
    return out


# ------------------------------------------------------------ Hilfen für die Treiber
SSID_KEYS = ("ssid", "SSID", "name", "Name", "networkName", "ssidName")
CH_KEYS = ("channel", "Channel", "chan", "kanal", "Kanal", "ch", "channelNumber", "chanNr")
SIG_KEYS = ("rssi", "RSSI", "signal", "Signal", "quality", "strength", "level", "signalStrength")
MAC_KEYS = ("bssid", "BSSID", "mac", "MAC", "macaddr", "macAddress")
WIDTH_KEYS = ("bandwidth", "width", "channelWidth", "chanWidth")


def structure(obj, path="", depth=0, out=None):
    """Aufbau einer JSON-Antwort ohne Werte – für Hinweise, wenn eine Liste nicht gefunden wird:
    „data.24ghz{channel,mode} · data.list[23]{ssid,channel}“."""
    out = [] if out is None else out
    if depth > 4 or len(out) > 40:
        return out
    if isinstance(obj, dict):
        scal = [k for k, v in obj.items() if not isinstance(v, (dict, list))]
        if path:
            out.append(f"{path}{{{','.join(scal[:8])}{',…' if len(scal) > 8 else ''}}}")
        for k, v in obj.items():
            if isinstance(v, (dict, list)):
                structure(v, f"{path}.{k}" if path else str(k), depth + 1, out)
    elif isinstance(obj, list):
        first = next((x for x in obj if isinstance(x, dict)), None)
        keys = ",".join(list(first.keys())[:8]) if first else ""
        out.append(f"{path}[{len(obj)}]{{{keys}}}" if first else f"{path}[{len(obj)}]")
        if first:
            for k, v in first.items():
                if isinstance(v, (dict, list)):
                    structure(v, f"{path}[].{k}", depth + 1, out)
    return out


def _pick(d, keys):
    for k in keys:
        if k in d and d[k] not in (None, ""):
            return d[k]
    return None


def find_networks(obj, depth=0):
    """Sucht in einer verschachtelten JSON-Antwort Listen von Funknetzen (Einträge mit Kanal und SSID oder MAC) – für
    Weboberflächen, deren Feldnamen je Firmware leicht abweichen. -> [dict(ssid, bssid, channel, band, signal, own)]"""
    out = []
    if depth > 6:
        return out
    if isinstance(obj, list):
        rows = [x for x in obj if isinstance(x, dict)]
        hits = []
        for x in rows:
            ch = _pick(x, CH_KEYS)
            try:
                ch = int(str(ch).split("/")[0].strip())
            except (TypeError, ValueError):
                ch = None
            if ch and (_pick(x, SSID_KEYS) is not None or _pick(x, MAC_KEYS)):
                try:
                    width = int(re.sub(r"\D", "", str(_pick(x, WIDTH_KEYS) or "")) or 0) or None
                except ValueError:
                    width = None
                hits.append(dict(ssid=str(_pick(x, SSID_KEYS) or ""), bssid=str(_pick(x, MAC_KEYS) or "").upper(), channel=ch,
                                 band=str(x.get("band") or x.get("frequency") or ""), signal=dbm(_pick(x, SIG_KEYS)),
                                 own=bool(x.get("isOwn") or x.get("own") or x.get("is_own")), width=width if width in (20, 40, 80, 160, 320) else None))
        if hits and len(hits) >= max(1, len(rows) // 2):
            return hits
        for x in obj:
            out += find_networks(x, depth + 1)
    elif isinstance(obj, dict):
        for v in obj.values():
            if isinstance(v, (list, dict)):
                out += find_networks(v, depth + 1)
    return out


def parse_chanspec(spec):
    """ASUS/Broadcom-Kanalangabe: „6“, „6l“, „36/80“, „149/160“, „6g37/160“ -> (kanal, breite_mhz, band)"""
    s = str(spec or "").strip().lower()
    band = "6" if s.startswith("6g") else ""
    s = re.sub(r"^[256]g", "", s)
    m = re.match(r"(\d+)(?:([lu])|/(\d+))?", s)
    if not m:
        return None, None, band
    ch = int(m.group(1))
    width = 40 if m.group(2) else int(m.group(3)) if m.group(3) else 20
    return ch, width, band
