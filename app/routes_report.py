"""Verfügbarkeitsbericht je Monat: Monate, Inhalt als JSON, PDF."""
import re

from fastapi import APIRouter, Depends, HTTPException, Request, Response

from . import report
from .auth import lang_of, profile_access, require_user
from .db import db

router = APIRouter(prefix="/api/profiles/{pid}/report")


def _month(c, pid, month):
    if not month:
        return None
    if not re.fullmatch(r"\d{4}-\d{2}", month) or month not in report.months(c, pid):
        raise HTTPException(400, "Für diesen Monat gibt es keinen Bericht")
    return month


@router.get("/months")
def report_months(pid: int, request: Request, user=Depends(require_user)):
    lang = lang_of(request)
    with db() as c:
        profile_access(c, user, pid)
        return dict(months=[dict(key=k, label=report.month_label(k, lang)) for k in report.months(c, pid)])


@router.get("/availability")
def report_json(pid: int, request: Request, month: str = "", user=Depends(require_user)):
    with db() as c:
        profile_access(c, user, pid)
        return report.build(c, pid, _month(c, pid, month), lang_of(request))


@router.get("/availability.pdf")
def report_pdf(pid: int, request: Request, month: str = "", user=Depends(require_user)):
    lang = lang_of(request)
    with db() as c:
        p, _ = profile_access(c, user, pid)
        rep = report.build(c, pid, _month(c, pid, month), lang)
    data = report.pdf_report(p["name"], rep, lang)
    name = re.sub(r"[^A-Za-z0-9._-]+", "_", p["name"]).strip("_") or "profil"
    return Response(data, media_type="application/pdf", headers={
        "Content-Disposition": f'attachment; filename="diktyo-{"availability" if lang == "en" else "verfuegbarkeit"}-{name}-{rep["month"]}.pdf"'})
