"""Patchfeld: Anordnung der Ports (0 automatisch, 1 eine Reihe, 2 zwei Reihen) speichern, prüfen, in der Übersicht liefern."""
from app import actions
from tests.test_m6 import H, login
from tests.test_p2_actions import _setup


def test_panel_rows(monkeypatch):
    monkeypatch.setattr(actions, "_own_addresses", lambda: (set(), set()))
    cl = login()
    pid, P, d = _setup(cl, "Patchfeld-Reihen")
    pp = cl.post(f"{P}/cabling/panels", json={"name": "PP1", "ports": 24}, headers=H).json()["panels"][0]
    assert pp["rows"] == 0
    r = cl.put(f"{P}/cabling/panels/{pp['id']}", json={"name": "PP1", "ports": 24, "rows": "1"}, headers=H).json()
    assert next(x for x in r["panels"] if x["id"] == pp["id"])["rows"] == 1
    assert cl.put(f"{P}/cabling/panels/{pp['id']}", json={"name": "PP1", "ports": 24, "rows": 5}, headers=H).status_code == 400
    o = cl.get(f"{P}/cabling").json()
    assert next(x for x in o["panels"] if x["id"] == pp["id"])["rows"] == 1
