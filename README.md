# PLZ – Postleitzahlen Deutschland aus offen lizenzierten Quellen

Dieses Repository stellt deutsche Postleitzahlen auf drei Ebenen bereit:

1. PLZ-Liste mit Ortsnamen (`data/odbl/plz.csv|json`)
2. Zuordnung PLZ ↔ Gemeinde (AGS/ARS), Kreis und Bundesland mit Flächenanteilen (`data/odbl/plz_gemeinde.csv|json`)
3. PLZ-Gebiete als Polygone (`data/odbl/plz_gebiete_vereinfacht.geojson`; volle Geometrie nur als Release-Asset)

Zusätzlich enthält es die Gemeindeebene der VG250 des BKG ohne Geometrie (`data/dl-de-by-2-0/gemeinden_vg250.csv|json`).

## Umfang

Enthalten sind Zustell-PLZ mit Fläche. Postfach-, Großempfänger- und Aktions-PLZ fehlen, weil keine frei lizenzierte Quelle sie vollständig enthält.

## Quellen und Lizenzen

Das Repository ist eine Sammlung unabhängiger Datenbanken mit getrennten Lizenzen. Jede Datei enthält Daten aus genau einer Schicht; Einzelheiten stehen in [LICENSE.md](LICENSE.md).

| Schicht | Verzeichnis | Lizenz | Quelle |
|---|---|---|---|
| `odbl` | `data/odbl/` | ODbL 1.0 | © OpenStreetMap-Mitwirkende, ODbL 1.0, https://www.openstreetmap.org/copyright |
| `dl-de-by-2-0` | `data/dl-de-by-2-0/` | Datenlizenz Deutschland – Namensnennung 2.0 | © [BKG](https://www.bkg.bund.de) (2026) [dl-de/by-2-0](https://www.govdata.de/dl-de/by-2-0), Datenquellen: https://sgx.geodatenzentrum.de/web_public/gdz/datenquellen/datenquellen_vg_nuts.pdf |
| Code | übrige Dateien | MIT | – |

Beide Schichten lassen sich über AGS/ARS verknüpfen; das Repository erzeugt diese Verknüpfung nicht. Wer sie verknüpft, trägt die Pflichten beider Lizenzen. Ob dl-de/by-2-0 mit der ODbL vereinbar ist, ist außerhalb des OpenStreetMap-Projekts nicht geklärt. Die Einordnung als Sammlung unabhängiger Datenbanken ist eine Einschätzung und keine Rechtsberatung.

Welche Quellen genutzt oder ausgeschlossen werden und warum, steht in [`sources/quellen_lizenzmatrix.tsv`](sources/quellen_lizenzmatrix.tsv). Daten der Deutschen Post bzw. Deutsche Post Direkt werden nicht verwendet.

## Methode (Kurzfassung)

- PLZ-Gebiete: OSM-Relationen `boundary=postal_code` und `boundary=administrative` mit `postal_code`, dazu Relationen mit `postal_code:DE` aus dem Österreich-Extrakt. Gibt es eine PLZ als beide Typen, gilt `boundary=postal_code`.
- Gemeinden, Kreise, Länder: OSM-Verwaltungsgrenzen (Ebene 4, 6, 8) mit `de:amtlicher_gemeindeschluessel` und `de:regionalschluessel`. Fehlt ein Schlüssel in OSM, bleibt das Feld leer; es wird nicht aus VG250 ergänzt.
- Flächenanteile werden in EPSG:25832 berechnet, Adressen (`addr:postcode`) per Punkt-in-Polygon gezählt.
- `ort`: häufigster `addr:city`-Wert der Adressen in der PLZ-Fläche (bei Gleichstand alphabetisch erster), sonst Name der Gemeinde mit dem größten Flächenanteil.
- `unter_schwelle = true`, wenn `anteil_an_plz < 1 %` und `anteil_an_gemeinde < 1 %` und `flaeche_schnitt_m2 < 10 000`. Solche Paare bleiben enthalten.
- Vereinfachte Polygone: `shapely.coverage_simplify`; die Toleranz wird so gewählt, dass die Datei unter 45 MiB bleibt (siehe `reports/kennzahlen_odbl_*.json`).

Fehler in den Daten werden nicht im Repository korrigiert, sondern als Kandidaten für Korrekturen in OpenStreetMap gezählt (`reports/`).

## Releases und Metadaten

- Releases heißen `daten-<snapshot>`. Die Asset-Namen tragen das Schicht-Präfix (`odbl_…`, `dl_de_by_2_0_…`); die Release-Notes nennen Lizenz, Attribution und SHA-256 je Asset. Die vollen PLZ-Geometrien gibt es nur dort.
- Jede Datei liegt im Release zusätzlich unter festem Namen ohne Datum, dauerhaft erreichbar unter `https://github.com/daimpad/PLZ/releases/latest/download/<name>` (z. B. `odbl_plz.csv`).
- `datapackage.json` (Frictionless Data Package v2) beschreibt jede Datei mit ihrer eigenen Lizenz.
- Die DCAT-AP.de-Metadaten veröffentlicht ausschließlich das WordPress-Plugin [Open Data Wizard](https://github.com/daimpad/OpenDataWizard). `metadata/opendatawizard_import.json` ist dessen Batch-Import-Datei: ein Datensatz je Datei, mit Lizenz-URI und Namensnennung der jeweiligen Schicht und Link auf den festen Release-Namen.
- Aktualisierung: monatlich per GitHub Actions (`update.yml`) als Pull Request.
