"""Sicherheits-Check: Ergebnis mit Verlauf, Befunde quittieren, PDF."""
import datetime as dt
import re

from fastapi import APIRouter, Body, Depends, HTTPException, Request, Response

from . import seccheck
from .auth import lang_of, profile_access, require_user
from .db import audit, db

router = APIRouter(prefix="/api/profiles/{pid}/security")


def _state(c, pid):
    res = seccheck.evaluate(c, pid)
    seccheck.record(c, pid, res)
    res["history"] = seccheck.history(c, pid)
    return res


@router.get("")
def security_get(pid: int, user=Depends(require_user)):
    with db() as c:
        profile_access(c, user, pid)
        return _state(c, pid)


@router.post("/ack")
def security_ack(pid: int, body: dict = Body(...), user=Depends(require_user)):
    key = str(body.get("key") or "")
    with db() as c:
        profile_access(c, user, pid, "edit")
        res = seccheck.evaluate(c, pid)
        if key not in {f["key"] for f in res["findings"]}:
            raise HTTPException(400, "Diesen Befund gibt es nicht (mehr)")
        seccheck.acknowledge(c, pid, key, body.get("note"), user["id"])
        audit(c, "security.ack", user["id"], pid, dict(key=key, note=str(body.get("note") or "")[:300]))
        return _state(c, pid)


@router.post("/unack")
def security_unack(pid: int, body: dict = Body(...), user=Depends(require_user)):
    key = str(body.get("key") or "")
    with db() as c:
        profile_access(c, user, pid, "edit")
        seccheck.unacknowledge(c, pid, key)
        audit(c, "security.unack", user["id"], pid, dict(key=key))
        return _state(c, pid)


@router.get(".pdf")
def security_pdf(pid: int, request: Request, user=Depends(require_user)):
    lang = lang_of(request)
    with db() as c:
        p, _ = profile_access(c, user, pid)
        res = _state(c, pid)
    data = pdf_report(p["name"], res, lang)
    name = re.sub(r"[^A-Za-z0-9._-]+", "_", p["name"]).strip("_") or "profil"
    return Response(data, media_type="application/pdf",
                    headers={"Content-Disposition": f'attachment; filename="diktyo-{"security" if lang == "en" else "sicherheit"}-{name}.pdf"'})


def _chart(hist, en):
    """Verlauf der Punktzahl als kleine SVG-Linie (Einheiten 0..180 x 0..50)."""
    if len(hist) < 2:
        return None
    w, h = 180, 46
    n = len(hist)
    pts = " ".join(f"{8 + (w - 10) * i / (n - 1):.2f},{4 + (h - 10) * (1 - x['score'] / 100):.2f}" for i, x in enumerate(hist))
    grid = "".join(f'<line x1="8" x2="{w - 2}" y1="{4 + (h - 10) * (1 - v / 100):.2f}" y2="{4 + (h - 10) * (1 - v / 100):.2f}" stroke="#C9D6E3" stroke-width="0.2"/>'
                   f'<text x="6" y="{5 + (h - 10) * (1 - v / 100):.2f}" font-size="2.4" fill="#56708A" text-anchor="end">{v}</text>' for v in (0, 50, 100))
    lab = (f'<text x="8" y="{h - 1}" font-size="2.4" fill="#56708A">{hist[0]["day"]}</text>'
           f'<text x="{w - 2}" y="{h - 1}" font-size="2.4" fill="#56708A" text-anchor="end">{hist[-1]["day"]}</text>')
    return f'{grid}<polyline points="{pts}" fill="none" stroke="#0091A8" stroke-width="0.7"/>{lab}', w, h


def pdf_report(profile_name, res, lang="de"):
    from . import pdf
    en = lang == "en"
    # Pfeile u. Ä. fehlen in manchen Druckschriften – im PDF durch einfache Zeichen ersetzen
    plain = lambda t: str(t).replace("→", "->").replace("↓", "v").replace("↑", "^")  # noqa: E731
    L = (lambda d: plain(d["en"])) if en else (lambda d: plain(d["de"]))
    sev = {"high": "high" if en else "hoch", "medium": "medium" if en else "mittel", "low": "low" if en else "niedrig"}
    today = dt.date.today().strftime("%Y-%m-%d" if en else "%d.%m.%Y")
    doc = pdf.Doc("Security check" if en else "Sicherheits-Check", f"{profile_name} · {today}", "díktyo",
                  page_word="Page" if en else "Seite")
    doc.heading(f"{'Score' if en else 'Punktzahl'}: {res['score']} / 100 ({L(res['grade'])})")
    k = res["counts"]
    doc.kv([("high" if en else "hoch", k["high"]), ("medium" if en else "mittel", k["medium"]), ("low" if en else "niedrig", k["low"]),
            ("acknowledged" if en else "quittiert", len(res["accepted"]))])
    doc.gap(2)
    ch = _chart(res.get("history") or [], en)
    if ch:
        doc.heading("Score history" if en else "Verlauf der Punktzahl", size=4)
        doc.figure(ch[0], ch[1], ch[2], max_scale=1)
    doc.heading("Checks" if en else "Prüfungen", size=4)
    st = {"ok": "ok", "findings": "findings" if en else "Befunde", "skipped": "not checkable" if en else "nicht prüfbar"}
    doc.table([("Check" if en else "Prüfung", 3, False), ("Result" if en else "Ergebnis", 2, False), ("Deduction" if en else "Abzug", 1.5, False),
               ("Note" if en else "Hinweis", 5, False)],
              [[L(x["name"]), st[x["status"]] + (f" ({x['findings']})" if x["findings"] else ""), f"−{x['deduction']}" if x["deduction"] else "–",
                L(x["reason"]) if x["reason"] else ""] for x in res["checks"]])
    doc.heading("Findings" if en else "Befunde", size=4)
    if not res["findings"]:
        doc.para("No open findings." if en else "Keine offenen Befunde.")
    for f in res["findings"]:
        doc.para(f"[{sev[f['sev']]}] {L(f['title'])}", 3.3, pdf.INK)
        more = f["devices"] and len(f["devices"]) > 1 and f["check"] not in ("vlan",)  # bei der Netztrennung stehen die Namen schon im Text
        doc.para(L(f["text"]) + (f" – {', '.join(d['name'] for d in f['devices'][:12])}" if more else ""), 2.9)
    if res["accepted"]:
        doc.heading("Acknowledged (intentional)" if en else "Quittiert (bewusst so)", size=4)
        doc.table([("Finding" if en else "Befund", 6, False), ("Note" if en else "Notiz", 4, False), ("Since" if en else "Seit", 2, False)],
                  [[L(f["title"]), f["ack"].get("note") or "", dt.date.fromtimestamp(f["ack"]["ts"]).strftime("%Y-%m-%d" if en else "%d.%m.%Y")]
                   for f in res["accepted"]])
    return doc.render()
