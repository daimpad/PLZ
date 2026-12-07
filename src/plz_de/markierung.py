"""Phase 4: Lizenzmarkierung auf Verzeichnis-, Metadaten- und Protokollebene.

    python -m plz_de.markierung erzeuge   # datapackage.json, audit/lizenzzuordnung.tsv, data/<schicht>/LICENSE
    python -m plz_de.markierung pruefe    # Abgleich lizenzzuordnung.tsv <-> REUSE.toml <-> datapackage.json <-> Dateiinhalt
"""

from __future__ import annotations

import csv
import fnmatch
import hashlib
import json
import sys
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

SCHICHTEN = {
    "odbl": {
        "lizenz": "ODbL-1.0",
        "lizenz_titel": "Open Data Commons Open Database License 1.0",
        "lizenz_url": "https://opendatacommons.org/licenses/odbl/1-0/",
        "quellen_ids": ["osm_de", "osm_at"],
        "quellen": [
            {"title": "OpenStreetMap-Mitwirkende, Extrakt Deutschland (Geofabrik)",
             "path": "https://download.geofabrik.de/europe/germany.html"},
            {"title": "OpenStreetMap-Mitwirkende, Extrakt Österreich, nur postal_code:DE (Geofabrik)",
             "path": "https://download.geofabrik.de/europe/austria.html"},
        ],
    },
    "dl-de-by-2-0": {
        "lizenz": "DL-DE-BY-2.0",
        "lizenz_titel": "Datenlizenz Deutschland – Namensnennung – Version 2.0",
        "lizenz_url": "https://www.govdata.de/dl-de/by-2-0",
        "quellen_ids": ["bkg_vg250"],
        "quellen": [
            {"title": "BKG, Verwaltungsgebiete 1:250 000 (VG250), Gemeindeebene",
             "path": "https://gdz.bkg.bund.de/index.php/default/open-data/verwaltungsgebiete-1-250-000-ebenen-stand-01-01-vg250-ebenen-01-01.html"},
        ],
    },
}

S = {"type": "string"}
FELDER = {
    "plz": {"type": "string", "constraints": {"required": True, "pattern": "^[0-9]{5}$"}},
    "ags": {"type": "string", "constraints": {"pattern": "^[0-9]{8}$"}},
    "ars": {"type": "string", "constraints": {"pattern": "^[0-9]{12}$"}},
    "kreis_schluessel": {"type": "string", "constraints": {"pattern": "^[0-9]{5}$"}},
    "land_schluessel": {"type": "string", "constraints": {"pattern": "^[0-9]{2}$"}},
    "osm_relation_id": {"type": "integer"},
    "flaeche_schnitt_m2": {"type": "number"},
    "anteil_an_plz": {"type": "number", "constraints": {"minimum": 0, "maximum": 1}},
    "anteil_an_gemeinde": {"type": "number", "constraints": {"minimum": 0, "maximum": 1}},
    "adressen_anzahl": {"type": "integer", "constraints": {"minimum": 0}},
    "ist_hauptgemeinde": {"type": "boolean"},
    "unter_schwelle": {"type": "boolean"},
    "stichtag": {"type": "date"},
}


def _sha256(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        while b := f.read(1 << 20):
            h.update(b)
    return h.hexdigest()


def veroeffentlichte_dateien(root: Path = ROOT) -> list[tuple[Path, str]]:
    """Alle Datendateien (ohne LICENSE/ATTRIBUTION.md) mit ihrer Schicht."""
    out = []
    for schicht in SCHICHTEN:
        d = root / "data" / schicht
        if d.exists():
            out += [(p, schicht) for p in sorted(d.iterdir())
                    if p.is_file() and p.name not in ("LICENSE", "ATTRIBUTION.md")]
    return out


def _schema(csv_pfad: Path) -> dict:
    with csv_pfad.open(encoding="utf-8", newline="") as f:
        kopf = next(csv.reader(f))
    return {"fields": [{"name": n, **FELDER.get(n, S)} for n in kopf]}


def _ressource(p: Path, schicht: str, root: Path) -> dict:
    s = SCHICHTEN[schicht]
    rel = p.relative_to(root).as_posix()
    endung = p.suffix.lstrip(".")
    r = {
        "name": f"{schicht.replace('-', '_')}_{p.stem}_{endung}".lower(),
        "path": rel,
        "format": endung,
        "mediatype": {"csv": "text/csv", "json": "application/json",
                      "geojson": "application/geo+json"}[endung],
        "encoding": "utf-8",
        "bytes": p.stat().st_size,
        "hash": "sha256:" + _sha256(p),
        "schicht": schicht,
        "licenses": [{"name": s["lizenz"], "title": s["lizenz_titel"], "path": s["lizenz_url"]}],
        "sources": s["quellen"],
    }
    if endung == "csv":
        r["type"] = "table"
        r["dialect"] = {"delimiter": ",", "header": True}
        r["schema"] = _schema(p)
    else:
        r["type"] = "json"  # nicht tabellarisch; verhindert, dass der Inhalt als Deskriptor gelesen wird
    return r


def erzeuge(root: Path = ROOT) -> None:
    dateien = veroeffentlichte_dateien(root)
    dp = {
        "$schema": "https://datapackage.org/profiles/2.0/datapackage.json",
        "name": "plz-deutschland",
        "title": "Postleitzahlen Deutschland aus offen lizenzierten Quellen",
        "description": "Sammlung unabhängiger Datenbanken mit getrennten Lizenzen; jede Ressource trägt ihre eigene Lizenz.",
        "resources": [_ressource(p, sch, root) for p, sch in dateien],
    }
    (root / "datapackage.json").write_text(json.dumps(dp, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    (root / "audit").mkdir(exist_ok=True)
    with (root / "audit" / "lizenzzuordnung.tsv").open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, delimiter="\t", lineterminator="\n")
        w.writerow(["datei", "schicht", "lizenz_spdx", "quellen_ids"])
        for p, sch in dateien:
            w.writerow([p.relative_to(root).as_posix(), sch, SCHICHTEN[sch]["lizenz"],
                        ";".join(SCHICHTEN[sch]["quellen_ids"])])

    for sch, s in SCHICHTEN.items():
        d = root / "data" / sch
        if d.exists():
            # REUSE-IgnoreStart
            (d / "LICENSE").write_text(
                f"SPDX-License-Identifier: {s['lizenz']}\n\n"
                f"Alle Dateien in diesem Verzeichnis stehen unter der {s['lizenz_titel']}.\n"
                f"Lizenztext: ../../LICENSES/{s['lizenz']}.txt ({s['lizenz_url']})\n"
                f"Namensnennung: siehe ATTRIBUTION.md in diesem Verzeichnis.\n",
                encoding="utf-8")
            # REUSE-IgnoreEnd


def _reuse_lizenz(rel: str, reuse: dict) -> str | None:
    """Lizenz laut REUSE.toml (letzte passende override-Annotation gewinnt)."""
    treffer = None
    for a in reuse.get("annotations", []):
        pfade = a["path"] if isinstance(a["path"], list) else [a["path"]]
        if any(fnmatch.fnmatch(rel, m) for m in pfade):
            treffer = a["SPDX-License-Identifier"]
    return treffer


def pruefe(root: Path = ROOT) -> list[str]:
    fehler = []
    reuse = tomllib.loads((root / "REUSE.toml").read_text(encoding="utf-8"))
    dp = json.loads((root / "datapackage.json").read_text(encoding="utf-8"))
    dp_lizenz = {r["path"]: [l["name"] for l in r.get("licenses", [])] for r in dp["resources"]}
    with (root / "audit" / "lizenzzuordnung.tsv").open(encoding="utf-8", newline="") as f:
        zuordnung = {z["datei"]: z for z in csv.DictReader(f, delimiter="\t")}

    dateien = {p.relative_to(root).as_posix(): sch for p, sch in veroeffentlichte_dateien(root)}
    for rel in sorted(set(dateien) | set(zuordnung) | set(dp_lizenz)):
        erwartet = SCHICHTEN[dateien[rel]]["lizenz"] if rel in dateien else None
        if rel not in dateien:
            fehler.append(f"{rel}: in Metadaten, aber Datei fehlt")
            continue
        if rel not in zuordnung or zuordnung[rel]["lizenz_spdx"] != erwartet:
            fehler.append(f"{rel}: lizenzzuordnung.tsv fehlt oder weicht ab")
        if _reuse_lizenz(rel, reuse) != erwartet:
            fehler.append(f"{rel}: REUSE.toml ergibt {_reuse_lizenz(rel, reuse)}, erwartet {erwartet}")
        if dp_lizenz.get(rel) != [erwartet]:
            fehler.append(f"{rel}: datapackage.json ergibt {dp_lizenz.get(rel)}, erwartet {erwartet}")
        p = root / rel
        if p.suffix in (".json", ".geojson"):
            inhalt = json.loads(p.read_text(encoding="utf-8"))
            lic = inhalt.get("meta", {}).get("license") if p.suffix == ".json" else inhalt.get("license")
            if lic != erwartet:
                fehler.append(f"{rel}: Lizenz im Inhalt {lic}, erwartet {erwartet}")
    return fehler


def main(argv=None) -> int:
    argv = argv if argv is not None else sys.argv[1:]
    if argv == ["erzeuge"]:
        erzeuge()
        return 0
    if argv == ["pruefe"]:
        fehler = pruefe()
        for f in fehler:
            print(f, file=sys.stderr)
        print(f"{len(fehler)} Abweichungen")
        return 1 if fehler else 0
    print(__doc__, file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
