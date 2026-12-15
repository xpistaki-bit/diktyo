"""Jede Integration muss sich in der Oberfläche anlegen lassen (Button „+ …“ mit data-add)."""
import re
from pathlib import Path

from app.drivers import DRIVERS


def test_every_driver_has_add_button():
    js = (Path(__file__).parent.parent / "app/static/integrations.js").read_text()
    assert sorted(set(DRIVERS) - set(re.findall(r'data-add="([a-z0-9]+)"', js))) == []
