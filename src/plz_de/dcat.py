"""DCAT-AP.de-Metadaten (metadata/dcat.ttl) aus datapackage.json erzeugen.

Je Schicht ein dcat:Dataset, je Datei eine dcat:Distribution mit eigener
dct:license und dcatde:licenseAttributionByText. Lizenz-URIs aus dem
Vokabular http://dcat-ap.de/def/licenses/ (Version 20210721, geprüft 2026-12-07):
ODbL -> .../odbl, dl-de/by-2-0 -> .../dl-by-de/2.0.

    python -m plz_de.dcat [--release-tag daten-<snapshot>]
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
REPO = "https://github.com/daimpad/PLZ"
RAW = "https://raw.githubusercontent.com/daimpad/PLZ/main/"

LIZENZ_URI = {
    "ODbL-1.0": "http://dcat-ap.de/def/licenses/odbl",
    "DL-DE-BY-2.0": "http://dcat-ap.de/def/licenses/dl-by-de/2.0",
}
FORMAT_URI = {  # EU-Vokabular Dateitypen
    "csv": "http://publications.europa.eu/resource/authority/file-type/CSV",
    "json": "http://publications.europa.eu/resource/authority/file-type/JSON",
    "geojson": "http://publications.europa.eu/resource/authority/file-type/GEOJSON",
}
TITEL = {
    "odbl": ("Postleitzahlen Deutschland aus OpenStreetMap",
             "PLZ-Liste mit Ortsnamen, Zuordnung PLZ zu Gemeinde (AGS/ARS), Kreis und Land mit Flächenanteilen "
             "sowie PLZ-Gebiete als Polygone, abgeleitet aus OpenStreetMap. Enthalten sind Zustell-PLZ mit Fläche."),
    "dl-de-by-2-0": ("Gemeinden Deutschlands aus VG250 (ohne Geometrie)",
                     "Gemeindeebene der Verwaltungsgebiete 1:250 000 (VG250) des BKG mit AGS, ARS, Name, "
                     "Bezeichnung, Kreis- und Landesschlüssel."),
}


def lit(s: str) -> str:
    return '"' + s.replace("\\", "\\\\").replace('"', '\\"').replace("\n", " ") + '"'


def erzeuge(root: Path = ROOT, release_tag: str | None = None) -> str:
    dp = json.loads((root / "datapackage.json").read_text(encoding="utf-8"))
    meta = {
        "odbl": json.loads((root / "data/odbl/plz.json").read_text(encoding="utf-8"))["meta"],
        "dl-de-by-2-0": json.loads((root / "data/dl-de-by-2-0/gemeinden_vg250.json").read_text(encoding="utf-8"))["meta"],
    }
    snapshot = meta["odbl"]["snapshot_date"]
    z = [
        "@prefix dcat: <http://www.w3.org/ns/dcat#> .",
        "@prefix dct: <http://purl.org/dc/terms/> .",
        "@prefix dcatde: <http://dcat-ap.de/def/dcatde/> .",
        "@prefix foaf: <http://xmlns.com/foaf/0.1/> .",
        "@prefix xsd: <http://www.w3.org/2001/XMLSchema#> .",
        "",
        f"<{REPO}#katalog> a dcat:Catalog ;",
        f"  dct:title {lit('PLZ – Postleitzahlen Deutschland aus offen lizenzierten Quellen')}@de ;",
        f"  dct:description {lit('Sammlung unabhängiger Datenbanken mit getrennten Lizenzen; jede Distribution trägt ihre eigene Lizenz.')}@de ;",
        f"  dct:publisher <{REPO}#herausgeber> ;",
        f"  foaf:homepage <{REPO}> ;",
        "  dcat:dataset " + ", ".join(f"<{REPO}#{s}>" for s in TITEL) + " .",
        "",
        f"<{REPO}#herausgeber> a foaf:Agent ;",
        f"  foaf:name {lit('Mitwirkende von daimpad/PLZ')} ;",
        f"  foaf:homepage <{REPO}> .",
        "",
    ]
    verteilungen: dict[str, list[tuple[str, dict]]] = {s: [] for s in TITEL}
    for r in dp["resources"]:
        verteilungen[r["schicht"]].append((RAW + r["path"], r))
    if release_tag:
        name = f"odbl_plz_gebiete_voll_{snapshot}.geojson"
        verteilungen["odbl"].append((f"{REPO}/releases/download/{release_tag}/{name}",
                                     {"format": "geojson", "mediatype": "application/geo+json",
                                      "licenses": [{"name": "ODbL-1.0"}], "path": name,
                                      "title": "PLZ-Gebiete, volle Geometrie (Release-Asset)"}))
    for schicht, (titel, beschreibung) in TITEL.items():
        stand = meta[schicht]["snapshot_date"]
        z += [
            f"<{REPO}#{schicht}> a dcat:Dataset ;",
            f"  dct:title {lit(titel)}@de ;",
            f"  dct:description {lit(beschreibung)}@de ;",
            f"  dct:publisher <{REPO}#herausgeber> ;",
            f"  dcat:landingPage <{REPO}> ;",
            f"  dct:modified {lit(stand)}^^xsd:date ;",
            "  dct:spatial <http://publications.europa.eu/resource/authority/country/DEU> ;",
            "  dcat:keyword " + ", ".join(lit(k) + "@de" for k in ("Postleitzahl", "PLZ", "Gemeinde", "AGS", "ARS")) + " ;",
            "  dcat:distribution " + ", ".join(f"<{u}>" for u, _ in verteilungen[schicht]) + " .",
            "",
        ]
        for url, r in verteilungen[schicht]:
            spdx = r["licenses"][0]["name"]
            z += [
                f"<{url}> a dcat:Distribution ;",
                f"  dct:title {lit(r.get('title') or Path(r['path']).name)} ;",
                f"  dcat:accessURL <{url}> ;",
                f"  dcat:downloadURL <{url}> ;",
                f"  dct:format <{FORMAT_URI[r['format']]}> ;",
                f"  dcat:mediaType <https://www.iana.org/assignments/media-types/{r['mediatype']}> ;",
                f"  dct:license <{LIZENZ_URI[spdx]}> ;",
                f"  dcatde:licenseAttributionByText {lit(meta[schicht]['attribution'])}@de"
                + (f" ;\n  dcat:byteSize {lit(str(r['bytes']))}^^xsd:nonNegativeInteger ." if "bytes" in r else " ."),
                "",
            ]
    text = "\n".join(z)
    (root / "metadata").mkdir(exist_ok=True)
    (root / "metadata" / "dcat.ttl").write_text(text, encoding="utf-8")
    return text


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--release-tag")
    a = p.parse_args(argv)
    erzeuge(release_tag=a.release_tag)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
