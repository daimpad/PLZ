import shutil
from pathlib import Path

import pytest

from plz_de import release_entwurf

ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.skipif(not (ROOT / "data/odbl/plz.json").exists(), reason="Daten noch nicht erzeugt")
def test_release_entwurf(tmp_path, monkeypatch):
    voll = tmp_path / "voll.geojson"
    voll.write_text('{"type":"FeatureCollection","license":"ODbL-1.0","features":[]}', encoding="utf-8")
    kopie = tmp_path / "repo"
    for d in ("data", "reports"):
        shutil.copytree(ROOT / d, kopie / d)
    monkeypatch.setattr(release_entwurf, "ROOT", kopie)
    release_entwurf.main(["--voll", str(voll), "--ziel", str(tmp_path / "assets")])
    namen = sorted(p.name for p in (tmp_path / "assets").iterdir())
    assert all(n.startswith(("odbl_", "dl_de_by_2_0_")) for n in namen)
    assert any(n.startswith("odbl_plz_gebiete_voll_") for n in namen)
    assert "odbl_plz_gebiete_voll.geojson" in namen and "dl_de_by_2_0_gemeinden_vg250.csv" in namen
    assert len(namen) == 16  # 8 Dateien, je mit Datum und mit festem Namen
    text = next((kopie / "release").glob("entwurf_*.md")).read_text(encoding="utf-8")
    for n in namen:
        assert n in text
    assert "ODbL-1.0" in text and "DL-DE-BY-2.0" in text
