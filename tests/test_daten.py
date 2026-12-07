"""Prüfungen der veröffentlichten Daten im Repository (laufen, sobald Daten vorhanden sind)."""

import csv
import json
import re
from pathlib import Path

import pytest

from plz_de import markierung

ROOT = Path(__file__).resolve().parents[1]
ODBL = ROOT / "data" / "odbl"
DLDE = ROOT / "data" / "dl-de-by-2-0"
MUSTER = {"plz": r"[0-9]{5}", "ags": r"[0-9]{8}", "ars": r"[0-9]{12}",
          "kreis_schluessel": r"[0-9]{5}", "land_schluessel": r"[0-9]{2}"}

daten_vorhanden = pytest.mark.skipif(not (ODBL / "plz.csv").exists(), reason="Daten noch nicht erzeugt")


@daten_vorhanden
@pytest.mark.parametrize("datei", ["odbl/plz.csv", "odbl/plz_gemeinde.csv", "dl-de-by-2-0/gemeinden_vg250.csv"])
def test_csv_format_und_schluessel(datei):
    p = ROOT / "data" / datei
    assert not p.read_bytes().startswith(b"\xef\xbb\xbf")
    with p.open(encoding="utf-8", newline="") as f:
        for z in csv.DictReader(f):
            for k, m in MUSTER.items():
                if k in z and z[k] != "":
                    assert re.fullmatch(m, z[k]), (datei, k, z[k])


@daten_vorhanden
def test_dateigroessen():
    for p in (ROOT / "data").rglob("*"):
        if p.is_file():
            assert p.stat().st_size < 50 * 1024 * 1024, p


@daten_vorhanden
def test_keine_schichtvermischung():
    # ODbL-Dateien enthalten keine VG250-Felder, dl-de-Dateien keine OSM-Felder (R4)
    for p in ODBL.glob("*.csv"):
        kopf = next(csv.reader(p.open(encoding="utf-8")))
        assert not {"gen", "bez", "stichtag"} & set(kopf), p
    for p in DLDE.glob("*.csv"):
        kopf = next(csv.reader(p.open(encoding="utf-8")))
        assert not {"osm_relation_id", "adressen_anzahl"} & set(kopf), p


@daten_vorhanden
def test_geojson_markierung():
    g = json.loads((ODBL / "plz_gebiete_vereinfacht.geojson").read_text(encoding="utf-8"))
    assert g["license"] == "ODbL-1.0" and g["snapshot_date"]
    assert all(re.fullmatch(r"[0-9]{5}", f["properties"]["plz"]) for f in g["features"])


@daten_vorhanden
def test_lizenzzuordnung():
    assert markierung.pruefe() == []
