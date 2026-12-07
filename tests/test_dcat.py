from pathlib import Path

import pytest

from plz_de import dcat

ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.skipif(not (ROOT / "data/odbl/plz.json").exists(), reason="Daten noch nicht erzeugt")
def test_dcat_lizenz_je_distribution(tmp_path, monkeypatch):
    import shutil
    for d in ("data",):
        shutil.copytree(ROOT / d, tmp_path / d)
    shutil.copy(ROOT / "datapackage.json", tmp_path / "datapackage.json")
    dcat.erzeuge(tmp_path, release_tag="daten-test")
    rdflib = pytest.importorskip("rdflib")
    g = rdflib.Graph().parse(tmp_path / "metadata/dcat.ttl", format="turtle")
    DCAT = rdflib.Namespace("http://www.w3.org/ns/dcat#")
    DCT = rdflib.Namespace("http://purl.org/dc/terms/")
    verteilungen = list(g.subjects(rdflib.RDF.type, DCAT.Distribution))
    assert len(verteilungen) == 8
    for v in verteilungen:
        lizenzen = list(g.objects(v, DCT.license))
        assert len(lizenzen) == 1
        if "/odbl/" in str(v) or "odbl_" in str(v):
            assert str(lizenzen[0]).endswith("/odbl")
        else:
            assert str(lizenzen[0]).endswith("/dl-by-de/2.0")
