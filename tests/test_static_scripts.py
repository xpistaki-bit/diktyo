"""Alle Skripte der Oberfläche zusammen in Ladereihenfolge prüfen: doppelt deklarierte Namen über Dateigrenzen hinweg
(z. B. zweimal „const ipNum“) lassen sonst eine ganze Datei im Browser nicht laden – „node --check“ je Datei sieht das nicht."""
import pathlib
import re
import shutil
import subprocess

import pytest

STATIC = pathlib.Path(__file__).resolve().parent.parent / "app" / "static"


@pytest.mark.skipif(not shutil.which("node"), reason="Node.js nicht installiert")
def test_scripts_parse_together(tmp_path):
    order = re.findall(r'src="/?(?:static/)?([\w-]+\.js)', (STATIC / "index.html").read_text(encoding="utf-8"))
    assert "app.js" in order and len(order) >= 10
    combined = tmp_path / "all.js"
    combined.write_text("\n;\n".join((STATIC / f).read_text(encoding="utf-8") for f in order), encoding="utf-8")
    p = subprocess.run(["node", "--check", str(combined)], capture_output=True, text=True)
    assert p.returncode == 0, p.stderr[-800:]
