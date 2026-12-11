import json
import re

from plz_de import opendatawizard as odw

PFLICHT = ("title", "publisher", "description", "access_url", "license")


def test_ein_eintrag_je_datei_mit_lizenz_der_schicht():
    e = odw.eintraege()
    dp = json.loads((odw.ROOT / "datapackage.json").read_text(encoding="utf-8"))
    assert len(e) == len(dp["resources"]) + 1  # plus volle Geometrie (nur Release)
    for x in e:
        assert all(x[k] for k in PFLICHT)
        assert x["download_url"].startswith("https://github.com/daimpad/PLZ/releases/latest/download/")
        name = x["download_url"].rsplit("/", 1)[1]
        if name.startswith("odbl_"):
            assert x["license"] == "http://dcat-ap.de/def/licenses/odbl"
            assert "OpenStreetMap" in x["attribution"]
        else:
            assert name.startswith("dl_de_by_2_0_")
            assert x["license"] == "http://dcat-ap.de/def/licenses/dl-by-de/2.0"
            assert "BKG" in x["attribution"]
        assert not re.search(r"\d{4}-\d{2}-\d{2}", name), "kein Datum im festen Namen"
