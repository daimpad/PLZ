# Lizenzen

Dieses Repository enthält unabhängige Datenbanken mit getrennten Lizenzen sowie Code. Es gibt keine Lizenz, die für alle Dateien gilt.

| Bereich | Pfad | Lizenz (SPDX) | Lizenztext | Namensnennung |
|---|---|---|---|---|
| ODbL-Schicht | `data/odbl/` | `ODbL-1.0` | [LICENSES/ODbL-1.0.txt](LICENSES/ODbL-1.0.txt) | [data/odbl/ATTRIBUTION.md](data/odbl/ATTRIBUTION.md) |
| dl-de-Schicht | `data/dl-de-by-2-0/` | `DL-DE-BY-2.0` | [LICENSES/DL-DE-BY-2.0.txt](LICENSES/DL-DE-BY-2.0.txt) | [data/dl-de-by-2-0/ATTRIBUTION.md](data/dl-de-by-2-0/ATTRIBUTION.md) |
| Code, Konfiguration, Dokumentation, Protokolle | alle übrigen Dateien | `MIT` | [LICENSES/MIT.txt](LICENSES/MIT.txt) | – |

Die Zuordnung je Datei ist maschinenlesbar in [`REUSE.toml`](REUSE.toml) (REUSE-Spezifikation), in [`datapackage.json`](datapackage.json) (je Ressource) und in [`audit/lizenzzuordnung.tsv`](audit/lizenzzuordnung.tsv) festgehalten.

Jede Datendatei enthält Daten aus genau einer Schicht. Das Repository verknüpft die Schichten nicht. Wer sie über AGS/ARS verknüpft, trägt die Pflichten beider Lizenzen. Ob die Datenlizenz Deutschland – Namensnennung 2.0 mit der ODbL 1.0 vereinbar ist, ist außerhalb des OpenStreetMap-Projekts nicht geklärt. Die Einordnung als Sammlung unabhängiger Datenbanken ist eine Einschätzung und keine Rechtsberatung.
