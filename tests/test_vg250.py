import csv
import json
import zipfile

import geopandas as gpd
import pytest
from shapely.geometry import box

from plz_de import pipeline_vg250


@pytest.fixture()
def vg_zip(tmp_path):
    gdf = gpd.GeoDataFrame({
        "AGS": ["09184001", "09184001", "02000000"],
        "ARS": ["091840001001", "091840001001", "020000000000"],
        "GEN": ["Erstgemeinde", "Erstgemeinde", "Hamburg"],
        "BEZ": ["Gemeinde", "Gemeinde", "Freie und Hansestadt"],
        "GF": [4, 2, 4],
        "SN_L": ["09", "09", "02"],
        "WSK": ["2024-01-01", "2024-01-01", "2010-01-01"],
    }, geometry=[box(0, 0, 1, 1)] * 3, crs="EPSG:25832")
    gpkg = tmp_path / "DE_VG250.gpkg"
    gdf.to_file(gpkg, layer="vg250_gem", driver="GPKG")
    z = tmp_path / "vg.zip"
    with zipfile.ZipFile(z, "w") as f:
        f.write(gpkg, "vg250/DE_VG250.gpkg")
    return z


def test_vg250(vg_zip, tmp_path):
    aus = tmp_path / "aus"
    pipeline_vg250.main(["--zip", str(vg_zip), "--stichtag", "2026-01-01", "--bezugsjahr", "2026", "--aus", str(aus)])
    with open(aus / "gemeinden_vg250.csv", encoding="utf-8", newline="") as f:
        zeilen = list(csv.DictReader(f))
    assert [z["ags"] for z in zeilen] == ["02000000", "09184001"]  # GF 2 entfällt
    assert list(zeilen[0]) == ["ags", "ars", "gen", "bez", "kreis_schluessel", "land_schluessel", "stichtag"]
    assert zeilen[1]["kreis_schluessel"] == "09184" and zeilen[1]["land_schluessel"] == "09"
    j = json.loads((aus / "gemeinden_vg250.json").read_text(encoding="utf-8"))
    assert j["meta"]["license"] == "DL-DE-BY-2.0" and "© BKG (2026) dl-de/by-2-0" in j["meta"]["attribution"]
    assert "Veränderungen" in (aus / "ATTRIBUTION.md").read_text(encoding="utf-8")


def test_stichtag_vor_wsk_bricht_ab(vg_zip, tmp_path):
    with pytest.raises(SystemExit):
        pipeline_vg250.main(["--zip", str(vg_zip), "--stichtag", "2020-01-01", "--aus", str(tmp_path / "x")])
