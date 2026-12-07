import json
import shutil
from pathlib import Path

import pandas as pd
import pytest

from plz_de import export, markierung

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture()
def repo(tmp_path):
    shutil.copy(ROOT / "REUSE.toml", tmp_path / "REUSE.toml")
    plz = pd.DataFrame({"plz": ["01067"], "ort": ["Dresden"], "ort_quelle": ["addr_city"], "osm_relation_id": [1]})
    export.schreibe_csv(plz, tmp_path / "data/odbl/plz.csv")
    export.schreibe_json(plz, tmp_path / "data/odbl/plz.json", export.meta("2026-12-06"))
    vg = pd.DataFrame({"ags": ["14612000"], "ars": ["146120000000"], "gen": ["Dresden"], "bez": ["Stadt"],
                       "kreis_schluessel": ["14612"], "land_schluessel": ["14"], "stichtag": ["2026-01-01"]})
    export.schreibe_csv(vg, tmp_path / "data/dl-de-by-2-0/gemeinden_vg250.csv")
    export.schreibe_json(vg, tmp_path / "data/dl-de-by-2-0/gemeinden_vg250.json",
                         {"license": "DL-DE-BY-2.0", "attribution": "x", "source": "x", "snapshot_date": "2026-01-01"})
    markierung.erzeuge(tmp_path)
    return tmp_path


def test_markierung_konsistent(repo):
    assert markierung.pruefe(repo) == []
    dp = json.loads((repo / "datapackage.json").read_text(encoding="utf-8"))
    for r in dp["resources"]:
        assert len(r["licenses"]) == 1 and r["sources"]
    assert (repo / "data/odbl/LICENSE").read_text(encoding="utf-8").startswith("SPDX-License-Identifier: ODbL-1.0")
    tsv = (repo / "audit/lizenzzuordnung.tsv").read_text(encoding="utf-8").splitlines()
    assert tsv[0] == "datei\tschicht\tlizenz_spdx\tquellen_ids" and len(tsv) == 5


def test_abweichung_wird_erkannt(repo):
    p = repo / "data/odbl/plz.json"
    j = json.loads(p.read_text(encoding="utf-8"))
    j["meta"]["license"] = "DL-DE-BY-2.0"
    p.write_text(json.dumps(j), encoding="utf-8")
    assert any("Lizenz im Inhalt" in f for f in markierung.pruefe(repo))


def test_neue_datei_ohne_metadaten_wird_erkannt(repo):
    (repo / "data/odbl/extra.csv").write_text("plz\r\n01067\r\n", encoding="utf-8")
    assert any("extra.csv" in f for f in markierung.pruefe(repo))


def test_frictionless(repo):
    frictionless = pytest.importorskip("frictionless")
    report = frictionless.validate(str(repo / "datapackage.json"))
    assert report.valid, report.flatten(["rowNumber", "fieldName", "type", "note"])
