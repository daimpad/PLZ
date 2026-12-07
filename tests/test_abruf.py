import pytest

from plz_de import abruf


def test_allowlist_und_lizenzpruefung():
    matrix, ab = abruf.lies_tsv(abruf.MATRIX), abruf.lies_tsv(abruf.ABRUF)
    for q in ab:
        abruf.pruefe(q, matrix, ab)
    for q in ("geonames_de", "post_datafactory", "bkg_plz_post", "suche_plz", "destatis_gv100ad", "yetzt_plz"):
        with pytest.raises(SystemExit):
            abruf.pruefe(q, matrix, ab)


def test_abweichende_lizenz_bricht_ab():
    matrix, ab = abruf.lies_tsv(abruf.MATRIX), abruf.lies_tsv(abruf.ABRUF)
    ab["osm_de"] = {**ab["osm_de"], "lizenz_spdx": "CC-BY-4.0"}
    with pytest.raises(SystemExit):
        abruf.pruefe("osm_de", matrix, ab)
