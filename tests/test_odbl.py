import csv
import json
import re

import pytest

from plz_de import pipeline_odbl
from osm_fixture import baue_at, baue_de


@pytest.fixture(scope="module")
def lauf(tmp_path_factory):
    d = tmp_path_factory.mktemp("lauf")
    de, at = baue_de(d / "de.osm.pbf"), baue_at(d / "at.osm.pbf")
    aus = d / "odbl"
    pipeline_odbl.main(["--de", str(de), "--at", str(at), "--arbeit", str(d / "arbeit"), "--aus", str(aus),
                        "--voll", str(d / "voll.geojson"), "--reports", str(d / "reports"),
                        "--audit", str(d / "audit"), "--ohne-vorfilter", "--toleranz", "1"])
    return d


def lies(pfad):
    with open(pfad, encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def test_plz_liste(lauf):
    plz = {z["plz"]: z for z in lies(lauf / "odbl" / "plz.csv")}
    assert set(plz) == {"85001", "85002", "80331", "86150", "20095", "87567"}
    assert plz["85001"]["ort"] == "Aort" and plz["85001"]["ort_quelle"] == "addr_city"
    assert plz["85002"]["ort"] == "Zweitgemeinde" and plz["85002"]["ort_quelle"] == "gemeinde_name"
    assert plz["80331"]["osm_relation_id"] == "1003"  # boundary=postal_code verdrängt administrative
    assert plz["87567"]["ort"] == ""  # AT-Gebiet ohne Gemeinde und ohne Adressen


def test_schluesselformate(lauf):
    for z in lies(lauf / "odbl" / "plz_gemeinde.csv"):
        assert re.fullmatch(r"[0-9]{5}", z["plz"])
        assert re.fullmatch(r"[0-9]{8}", z["ags"])
        assert z["ars"] == "" or re.fullmatch(r"[0-9]{12}", z["ars"])
        assert re.fullmatch(r"[0-9]{5}", z["kreis_schluessel"])
        assert re.fullmatch(r"[0-9]{2}", z["land_schluessel"])


def test_zuordnung_und_sonderfaelle(lauf):
    pg = {(z["plz"], z["ags"]): z for z in lies(lauf / "odbl" / "plz_gemeinde.csv")}
    assert set(pg) == {("85001", "09184001"), ("85001", "09184002"), ("85002", "09184002"),
                       ("80331", "09162000"), ("86150", "09761000"), ("20095", "02000000")}
    z = pg[("85001", "09184001")]
    assert abs(float(z["anteil_an_plz"]) - 2 / 3) < 0.01 and z["ist_hauptgemeinde"] == "true"
    assert z["adressen_anzahl"] == "3" and z["kreis_name"] == "Landkreis Beispiel" and z["land_name"] == "Bayern"
    assert pg[("85001", "09184002")]["ist_hauptgemeinde"] == "false"
    assert pg[("85001", "09184002")]["ars"] == ""  # fehlender Tag bleibt leer
    # kreisfreie Stadt (Ebene 6 ohne Ebene 8)
    assert pg[("80331", "09162000")]["kreis_name"] == "München"
    assert pg[("80331", "09162000")]["adressen_anzahl"] == "2"
    # kreisfreie Stadt mit Ebene 6 und 8: Ebene 8 gilt
    assert pg[("86150", "09761000")]["ars"] == "097610000000"
    # Stadtstaat (Ebene 4)
    hh = pg[("20095", "02000000")]
    assert hh["gemeinde_name"] == "Hamburg" and hh["kreis_name"] == "Hamburg" and hh["land_name"] == "Hamburg"


def test_json_und_geojson_markierung(lauf):
    j = json.loads((lauf / "odbl" / "plz.json").read_text(encoding="utf-8"))
    assert j["meta"]["license"] == "ODbL-1.0" and j["meta"]["snapshot_date"] == "2026-12-01"
    assert set(j["meta"]) == {"license", "attribution", "source", "snapshot_date"}
    g = json.loads((lauf / "odbl" / "plz_gebiete_vereinfacht.geojson").read_text(encoding="utf-8"))
    for k in ("license", "attribution", "source", "snapshot_date"):
        assert k in g
    assert len(g["features"]) == 6
    assert set(g["features"][0]["properties"]) == {"plz", "ort", "osm_relation_id", "flaeche_km2"}
    koord = g["features"][0]["geometry"]["coordinates"][0][0][0]
    assert all(len(str(c).split(".")[-1]) <= 6 for c in koord)


def test_kennzahlen_und_protokoll(lauf):
    kz = json.loads(next((lauf / "reports").glob("kennzahlen_odbl_*.json")).read_text())
    assert kz["plz_gebiete"] == 6 and kz["plz_eindeutig"] == 6
    assert kz["befunde_plz"]["plz_ungueltiges_format"] == 1
    assert kz["befunde_plz"]["verdraengt_durch_postal_code"] == 1
    assert kz["plz_ohne_gemeinde"] == 1
    assert kz["befunde_plz"]["ausserhalb_deutschlands"] == 1  # französische Gemeinde 68490
    assert kz["adressen_postcode_abweichend"] == 1  # 80333 liegt in 80331
    assert (lauf / "audit" / "lauf_2026-12-01.tsv").exists()
    assert kz["flaeche_ohne_plz_km2"] < 0.01 and kz["luecken_ab_1ha"] == 0
    assert kz["leitregionen_nicht_zusammenhaengend"] == []
    assert (lauf / "odbl" / "ATTRIBUTION.md").read_text(encoding="utf-8").count("ODbL") >= 1
