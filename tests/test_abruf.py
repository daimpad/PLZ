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


class _Antwort:
    def __init__(self, daten: bytes, laenge: int):
        self._daten, self.headers = daten, {"Content-Length": str(laenge)}

    def read(self, n):
        block, self._daten = self._daten[:n], self._daten[n:]
        return block

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def test_abgebrochener_abruf_wird_wiederholt(tmp_path, monkeypatch):
    antworten = [_Antwort(b"abc", 10), _Antwort(b"0123456789", 10)]
    monkeypatch.setattr(abruf.urllib.request, "urlopen", lambda url, timeout: antworten.pop(0))
    monkeypatch.setattr(abruf.time, "sleep", lambda s: None)
    sha, n = abruf.lade("https://beispiel.invalid/x", tmp_path / "x")
    assert n == 10 and (tmp_path / "x").read_bytes() == b"0123456789"


def test_dauerhaft_abgebrochener_abruf_bricht_ab(tmp_path, monkeypatch):
    monkeypatch.setattr(abruf.urllib.request, "urlopen", lambda url, timeout: _Antwort(b"abc", 10))
    monkeypatch.setattr(abruf.time, "sleep", lambda s: None)
    with pytest.raises(abruf.UnvollstaendigerAbruf):
        abruf.lade("https://beispiel.invalid/x", tmp_path / "x")
    assert not (tmp_path / "x").exists()
