# PLZ – Postleitzahlen Deutschland aus offen lizenzierten Quellen

Dieses Repository stellt deutsche Postleitzahlen auf drei Ebenen bereit:

1. PLZ-Liste mit Ortsnamen
2. Zuordnung PLZ ↔ Gemeinde (AGS/ARS), Kreis und Bundesland, jeweils mit Flächenanteilen
3. PLZ-Gebiete als Polygone

Formate: CSV, JSON, GeoJSON.

**Status:** im Aufbau. Es sind noch keine Daten veröffentlicht.

## Umfang

Enthalten sind Zustell-PLZ mit Fläche. Postfach-, Großempfänger- und Aktions-PLZ fehlen, weil keine frei lizenzierte Quelle sie vollständig enthält.

## Quellen und Lizenzen

Das Repository ist eine Sammlung unabhängiger Datenbanken mit getrennten Lizenzen:

| Schicht | Verzeichnis | Lizenz (SPDX) |
|---|---|---|
| `odbl` | `data/odbl/` | `ODbL-1.0` (Daten aus OpenStreetMap) |
| `dl-de-by-2-0` | `data/dl-de-by-2-0/` | `DL-DE-BY-2.0` (VG250 des BKG) |
| Code | `src/`, `tests/` | `MIT` |

Welche Quellen genutzt werden und warum, steht in [`sources/quellen_lizenzmatrix.tsv`](sources/quellen_lizenzmatrix.tsv). Die Matrix enthält Einschätzungen und ist keine Rechtsberatung. Daten der Deutschen Post bzw. Deutsche Post Direkt werden nicht verwendet.
