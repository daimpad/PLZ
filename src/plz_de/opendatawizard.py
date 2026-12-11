"""Import-Datei für das WordPress-Plugin Open Data Wizard erzeugen.

Schreibt metadata/opendatawizard_import.json (Batch-Import-Format des Plugins:
ein Objekt je Datensatz mit genau einer Distribution). Je veröffentlichter
Datei entsteht ein Datensatz; Lizenz und Namensnennung stammen aus
datapackage.json bzw. dem meta-Block der jeweiligen Schicht.

Download-Links zeigen auf die datumsfreien Release-Assets des jeweils neuesten
Releases (…/releases/latest/download/<name>). Die Einträge im Plugin bleiben
damit über monatliche Releases hinweg gleich; byte_size wird deshalb nicht
gesetzt.

Lizenz-URIs aus dem Vokabular http://dcat-ap.de/def/licenses/ (Version
20210721); beide stehen in der Lizenzliste des Plugins.

    python -m plz_de.opendatawizard
"""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
REPO = "https://github.com/daimpad/PLZ"
LATEST = f"{REPO}/releases/latest"
HERAUSGEBER = "Mitwirkende von daimpad/PLZ"

LIZENZ_URI = {
    "ODbL-1.0": "http://dcat-ap.de/def/licenses/odbl",
    "DL-DE-BY-2.0": "http://dcat-ap.de/def/licenses/dl-by-de/2.0",
}
STANDARD = {
    "csv": "https://www.rfc-editor.org/rfc/rfc4180",
    "geojson": "https://www.rfc-editor.org/rfc/rfc7946",
    "json": "",
}
SCHLAGWORTE = ["Postleitzahl", "PLZ", "Gemeinde", "AGS", "ARS"]

INHALT = {  # Dateistamm -> (Titel, Beschreibung)
    "plz": ("Postleitzahlen Deutschland (OpenStreetMap)",
            "Liste der Zustell-PLZ mit Fläche und häufigstem Ortsnamen, abgeleitet aus OpenStreetMap."),
    "plz_gemeinde": ("Zuordnung Postleitzahl zu Gemeinde (OpenStreetMap)",
                     "Zuordnung PLZ zu Gemeinde (AGS/ARS), Kreis und Land mit Flächenanteilen in beide "
                     "Richtungen, abgeleitet aus OpenStreetMap."),
    "plz_gebiete_vereinfacht": ("PLZ-Gebiete Deutschland, vereinfacht (OpenStreetMap)",
                                "Polygone der PLZ-Gebiete in WGS84, topologieerhaltend vereinfacht, "
                                "abgeleitet aus OpenStreetMap."),
    "plz_gebiete_voll": ("PLZ-Gebiete Deutschland, volle Geometrie (OpenStreetMap)",
                         "Polygone der PLZ-Gebiete in WGS84 in voller Auflösung, abgeleitet aus OpenStreetMap."),
    "gemeinden_vg250": ("Gemeinden Deutschlands aus VG250 (ohne Geometrie)",
                        "Gemeindeebene der Verwaltungsgebiete 1:250 000 (VG250) des BKG mit AGS, ARS, Name, "
                        "Bezeichnung, Kreis- und Landesschlüssel."),
}
HINWEIS = (" Die Datei enthält Daten aus genau einer Lizenzschicht. Methode, Schwellenwerte und "
           "Prüfbericht: " + REPO)


def asset_name(schicht: str, stamm: str, endung: str, snapshot: str | None = None) -> str:
    """Name des Release-Assets; ohne snapshot der datumsfreie, feste Name."""
    datum = f"_{snapshot}" if snapshot else ""
    return f"{schicht.replace('-', '_')}_{stamm}{datum}{endung}"


def eintraege(root: Path = ROOT) -> list[dict]:
    dp = json.loads((root / "datapackage.json").read_text(encoding="utf-8"))
    meta = {
        "odbl": json.loads((root / "data/odbl/plz.json").read_text(encoding="utf-8"))["meta"],
        "dl-de-by-2-0": json.loads((root / "data/dl-de-by-2-0/gemeinden_vg250.json").read_text(encoding="utf-8"))["meta"],
    }
    dateien = [(r["schicht"], Path(r["path"]), r["format"], r["mediatype"], r["licenses"][0]["name"])
               for r in dp["resources"]]
    dateien.append(("odbl", Path("plz_gebiete_voll.geojson"), "geojson", "application/geo+json", "ODbL-1.0"))
    aus = []
    for schicht, pfad, fmt, mediatype, spdx in dateien:
        titel, beschreibung = INHALT[pfad.stem]
        url = f"{LATEST}/download/{asset_name(schicht, pfad.stem, pfad.suffix)}"
        aus.append({
            "title": f"{titel}, {fmt.upper() if fmt != 'geojson' else 'GeoJSON'}",
            "publisher": HERAUSGEBER,
            "description": beschreibung + HINWEIS,
            "access_url": LATEST,
            "download_url": url,
            "license": LIZENZ_URI[spdx],
            "attribution": meta[schicht]["attribution"],
            "theme": "REGI",
            "keywords": "\n".join(SCHLAGWORTE),
            "language": "de",
            "format": fmt.upper() if fmt != "geojson" else "GeoJSON",
            "media_type": mediatype,
            "accrual_periodicity": "MONTHLY" if schicht == "odbl" else "ANNUAL",
            "spatial": "Deutschland",
            "political_geocoding_level": "federal",
            "landing_page": REPO,
            "access_rights": "PUBLIC",
            "availability": "STABLE",
            "conforms_to": STANDARD[fmt],
        })
    return aus


def erzeuge(root: Path = ROOT) -> Path:
    ziel = root / "metadata" / "opendatawizard_import.json"
    ziel.parent.mkdir(exist_ok=True)
    ziel.write_text(json.dumps(eintraege(root), ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return ziel


if __name__ == "__main__":
    print(erzeuge())
